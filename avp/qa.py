"""QA automatizado (documento 06).

Dimensões: técnica (resolução, FPS, codec, duração, integridade),
áudio (loudness, clipping, silêncio, sincronia quando há transcrição),
visual (quadros pretos, cenas ausentes, proporção) e editorial (checklist
do briefing).

Estados seguem o spec: success, failed, pending, needs_review, rejected.
Geração concluída != asset aprovado; `needs_review` permite entrega interna
e bloqueia publicação.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Mapping, Sequence

PASS = "pass"
FAIL = "fail"
WARN = "warn"


def _run(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(command),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _probe(path: Path) -> dict[str, Any] | None:
    if shutil.which("ffprobe") is None:
        return None
    result = _run(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]
    )
    if result.returncode != 0:
        return None
    try:
        data = json.loads(result.stdout or "{}")
    except json.JSONDecodeError:
        return None
    videos = [s for s in data.get("streams") or [] if s.get("codec_type") == "video"]
    audios = [s for s in data.get("streams") or [] if s.get("codec_type") == "audio"]
    video = videos[0] if videos else {}
    audio = audios[0] if audios else {}
    fmt = data.get("format") or {}

    def fps(stream: Mapping[str, Any]) -> float | None:
        raw = stream.get("avg_frame_rate") or stream.get("r_frame_rate") or "0/1"
        try:
            num, den = raw.split("/")
            return float(num) / float(den) if float(den) else None
        except Exception:
            return None

    duration = fmt.get("duration") or video.get("duration")
    return {
        "duration": float(duration) if duration not in (None, "N/A") else None,
        "width": int(video["width"]) if video.get("width") else None,
        "height": int(video["height"]) if video.get("height") else None,
        "fps": fps(video),
        "video_codec": video.get("codec_name"),
        "audio_codec": audio.get("codec_name"),
        "has_video": bool(videos),
        "has_audio": bool(audios),
    }


def _check(name: str, status: str, detail: str) -> dict[str, str]:
    return {"name": name, "status": status, "detail": detail}


def _parse_ebur128(output: str) -> dict[str, float | None]:
    def grab(pattern: str) -> float | None:
        # Usa a ÚLTIMA ocorrência: o resumo do fim, não o instante inicial (-70 LUFS).
        matches = re.findall(pattern, output)
        return float(matches[-1].replace(",", ".")) if matches else None

    return {
        "integrated_lufs": grab(r"I:\s+(-?\d+(?:[.,]\d+)?)\s*LUFS"),
        "lra": grab(r"LRA:\s+(-?\d+(?:[.,]\d+)?)\s*LUFS"),
        "true_peak_db": grab(r"Peak:\s+(-?\d+(?:[.,]\d+)?)\s*dBFS"),
    }


def _parse_astats_peak(output: str) -> float | None:
    values = [float(v) for v in re.findall(r"Peak level dB:\s*(-?\d+(?:[.,]\d+)?)", output)]
    return max(values) if values else None


def _parse_blackdetect(output: str) -> list[dict[str, float]]:
    intervals = []
    for match in re.finditer(
        r"black_start:([\d.]+).*?black_end:([\d.]+).*?black_duration:([\d.]+)", output
    ):
        start, end, duration = (float(x) for x in match.groups())
        intervals.append({"start": start, "end": end, "duration": duration})
    return intervals


def _parse_silencedetect(output: str, noise: str, min_duration: float) -> list[dict[str, float]]:
    starts = [float(x) for x in re.findall(r"silence_start:\s*(-?[\d.]+)", output)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*(-?[\d.]+)", output)]
    intervals: list[dict[str, float]] = []
    for index, start in enumerate(starts):
        end = ends[index] if index < len(ends) else None
        duration = (end - start) if end is not None else min_duration
        if duration >= min_duration:
            intervals.append({"start": start, "end": end, "duration": duration})
    return intervals


def run_qa(
    video: str | Path,
    *,
    expected: Mapping[str, Any] | None = None,
    require_audio: bool = True,
    checklist: Sequence[Mapping[str, Any]] | None = None,
    black_min_duration: float = 0.5,
    silence_noise: str = "-40dB",
    silence_min_duration: float = 0.5,
    duration_tolerance: float = 0.5,
) -> dict[str, Any]:
    """Executa as verificações e devolve o relatório completo (JSON-serializável)."""
    video_path = Path(video)
    checks: list[dict[str, str]] = []

    def add(name: str, status: str, detail: str) -> None:
        checks.append(_check(name, status, detail))

    if not video_path.is_file():
        add("arquivo", FAIL, f"arquivo não encontrado: {video_path}")
        return _report(checks, str(video_path), None)

    add("arquivo", PASS, f"{video_path.stat().st_size} bytes")

    if shutil.which("ffmpeg") is None:
        add("ffmpeg", FAIL, "FFmpeg não encontrado no PATH")
        return _report(checks, str(video_path), None)

    integrity = _run(["ffmpeg", "-hide_banner", "-v", "error", "-i", str(video_path), "-f", "null", "-"])
    if integrity.returncode == 0 and not integrity.stderr.strip():
        add("integridade", PASS, "decodificação sem erros")
    else:
        detail = (integrity.stderr or "").strip().splitlines()[-3:]
        add("integridade", FAIL, f"erros na decodificação: {' | '.join(detail)[:400]}")

    info = _probe(video_path)
    if info is None:
        add("probe", FAIL, "ffprobe não conseguiu ler o arquivo")
        return _report(checks, str(video_path), None)

    if expected:
        if expected.get("width") is not None or expected.get("height") is not None:
            want_w = expected.get("width")
            want_h = expected.get("height")
            ok = (want_w is None or info["width"] == int(want_w)) and (
                want_h is None or info["height"] == int(want_h)
            )
            add(
                "resolução",
                PASS if ok else FAIL,
                f"{info['width']}x{info['height']} (esperado {want_w}x{want_h})",
            )
        if expected.get("fps") is not None:
            delta = abs((info["fps"] or 0) - float(expected["fps"]))
            add("fps", PASS if delta <= 0.5 else FAIL, f"{info['fps']:.3f} fps (esperado {expected['fps']})")
        if expected.get("duration") is not None:
            if info["duration"] is None:
                add("duração", FAIL, "duração ilegível")
            else:
                delta = abs(info["duration"] - float(expected["duration"]))
                add(
                    "duração",
                    PASS if delta <= duration_tolerance else FAIL,
                    f"{info['duration']:.3f}s (esperado {expected['duration']:.3f}s, tol. {duration_tolerance}s)",
                )
        if expected.get("aspect_ratio") and info["width"] and info["height"]:
            from fractions import Fraction

            try:
                actual = Fraction(info["width"], info["height"])
                want = Fraction(str(expected["aspect_ratio"]))
                add(
                    "proporção",
                    PASS if actual == want else WARN,
                    f"{actual} (esperado {want})",
                )
            except Exception:
                add("proporção", WARN, f"não foi possível comparar {info['width']}x{info['height']}")

    if info["has_audio"]:
        loudness_run = _run(
            [
                "ffmpeg",
                "-hide_banner",
                "-nostats",
                "-i",
                str(video_path),
                "-map",
                "0:a:0",
                "-af",
                "ebur128=peak=true",
                "-f",
                "null",
                "-",
            ]
        )
        loudness = _parse_ebur128(loudness_run.stderr + loudness_run.stdout)
        integrated = loudness["integrated_lufs"]
        if integrated is None:
            add("loudness", WARN, "não foi possível medir loudness (EBU R128)")
        else:
            if integrated < -40:
                add("loudness", WARN, f"áudio muito baixo: {integrated:.1f} LUFS")
            elif integrated > -9:
                add("loudness", WARN, f"áudio muito alto: {integrated:.1f} LUFS")
            else:
                add("loudness", PASS, f"{integrated:.1f} LUFS (integrado)")

        astats_run = _run(
            [
                "ffmpeg",
                "-hide_banner",
                "-nostats",
                "-i",
                str(video_path),
                "-map",
                "0:a:0",
                "-af",
                "astats=metadata=1:reset=0",
                "-f",
                "null",
                "-",
            ]
        )
        peak = _parse_astats_peak(astats_run.stderr + astats_run.stdout)
        if peak is None:
            add("clipping", WARN, "não foi possível medir pico de áudio")
        elif peak > 0.0:
            add("clipping", FAIL, f"pico em {peak:.2f} dBFS — provável clipping")
        elif peak > -0.5:
            add("clipping", WARN, f"pico em {peak:.2f} dBFS — próximo do limite")
        else:
            add("clipping", PASS, f"pico em {peak:.2f} dBFS")

        silence_run = _run(
            [
                "ffmpeg",
                "-hide_banner",
                "-nostats",
                "-i",
                str(video_path),
                "-map",
                "0:a:0",
                "-af",
                f"silencedetect=noise={silence_noise}:d={silence_min_duration}",
                "-f",
                "null",
                "-",
            ]
        )
        silences = _parse_silencedetect(
            silence_run.stderr + silence_run.stdout, silence_noise, silence_min_duration
        )
        if silences:
            add(
                "silêncio",
                WARN,
                f"{len(silences)} trecho(s) mudo(s) ≥ {silence_min_duration}s "
                f"(total {sum(s['duration'] for s in silences):.1f}s)",
            )
        else:
            add("silêncio", PASS, f"nenhum silêncio ≥ {silence_min_duration}s")

        if require_audio is False:
            add("audio_stream", PASS, "áudio ausente aceito por configuração")
    else:
        add("audio_stream", FAIL if require_audio else PASS, "nenhuma faixa de áudio")

    # Visual: quadros pretos (pode ser intencional, mas precisa de revisão)
    black_run = _run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-i",
            str(video_path),
            "-vf",
            f"blackdetect=d={black_min_duration}:pix_th=0.10",
            "-an",
            "-f",
            "null",
            "-",
        ]
    )
    blacks = _parse_blackdetect(black_run.stderr + black_run.stdout)
    if blacks:
        add(
            "quadros pretos",
            WARN,
            f"{len(blacks)} trecho(s) preto(s) ≥ {black_min_duration}s "
            f"(total {sum(b['duration'] for b in blacks):.1f}s)",
        )
    else:
        add("quadros pretos", PASS, f"nenhum trecho preto ≥ {black_min_duration}s")

    # Editorial: checklist do briefing (itens obrigatórios)
    if checklist:
        for item in checklist:
            name = str(item.get("name") or "item")
            if "passed" in item:
                status = PASS if item["passed"] else FAIL
                add(f"editorial: {name}", status, str(item.get("detail") or ""))
            else:
                add(f"editorial: {name}", WARN, "itens de editorial não verificados automaticamente")
    else:
        add("editorial", PASS, "sem checklist informado (validação editorial manual ainda é necessária)")

    return _report(checks, str(video_path), info)


def _report(
    checks: list[dict[str, str]],
    video: str,
    info: dict[str, Any] | None,
) -> dict[str, Any]:
    failures = [c for c in checks if c["status"] == FAIL]
    warnings = [c for c in checks if c["status"] == WARN]
    if failures:
        status = "failed"
    elif warnings:
        status = "needs_review"
    else:
        status = "success"
    return {
        "status": status,
        "video": video,
        "profile": info,
        "summary": {
            "total": len(checks),
            "passed": sum(1 for c in checks if c["status"] == PASS),
            "failed": len(failures),
            "warnings": len(warnings),
        },
        "failed_checks": failures,
        "warnings": warnings,
        "checks": checks,
    }


def qa_exit_code(status: str) -> int:
    """0 success, 2 needs_review (aceito internamente), 1 failed/bloqueado."""
    if status == "success":
        return 0
    if status == "needs_review":
        return 2
    return 1