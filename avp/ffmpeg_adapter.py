"""Adaptador FFmpeg — executor central do motor audiovisual.

Regras (documento 03):
- FFmpeg executa, mas não decide a edição. A timeline é a fonte de verdade.
- Render é determinístico: mesma timeline + mesma presets + mesmos assets
  produz o mesmo plan_hash, e o resultado é reaproveitado do cache.
- Originais nunca são movidos, renomeados ou sobrescritos por aqui.

O adaptador é substituído: Melvynx ocupa o mesmo contrato
(avp/melvynx_adapter.py) quando disponível.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping

from .contracts import find_missing_assets, validate_timeline_semantics
from .errors import RenderError

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif"}

_PRESETS = {
    # nome: (crf, x264 preset, descrição)
    "preview": ("28", "ultrafast", "preview rápido para conferência"),
    "review": ("23", "veryfast", "prévia de revisão"),
    "final": ("20", "medium", "render de entrega"),
}

_SRT_TIME = re.compile(
    r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})"
)


@dataclass
class FFmpegConfig:
    ffmpeg: str = "ffmpeg"
    ffprobe: str = "ffprobe"
    cache_dir: Path | None = None
    """Onde guardar renders por plan_hash. Padrão: <output_dir>/.render_cache"""


def _f(value: float) -> str:
    return f"{float(value):.3f}".rstrip("0").rstrip(".") or "0"


def _escape_filter_path(path: str | Path) -> str:
    """Escapa caminho para uso dentro de um filtro do FFmpeg (subtitles)."""
    text = str(path).replace("\\", "/")
    for char in (":", "'", ",", "[", "]"):
        text = text.replace(char, f"\\{char}")
    return text


def _srt_timestamp(seconds: float) -> str:
    if seconds < 0:
        seconds = 0.0
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int(round((seconds - int(seconds)) * 1000))
    if millis == 1000:
        millis = 0
        secs += 1
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def _parse_srt(path: Path) -> list[tuple[float, float, str]]:
    """Lê um SRT e devolve (start, end, texto) em segundos."""
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    cues: list[tuple[float, float, str]] = []
    blocks = re.split(r"\r?\n\r?\n", text.strip())
    for block in blocks:
        lines = block.splitlines()
        if len(lines) < 2:
            continue
        timing = next((ln for ln in lines if "-->" in ln), None)
        if timing is None:
            continue
        match = _SRT_TIME.search(timing)
        if not match:
            continue
        g = [int(x) for x in match.groups()]
        start = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        end = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        body = "\n".join(ln for ln in lines if ln is not timing and "-->" not in ln).strip()
        cues.append((start, end, body))
    return cues


def _merge_subtitle_clips(
    clips: list[Mapping[str, Any]],
    resolver: Callable[[str], str | None],
    workdir: Path,
) -> tuple[Path, list[str]]:
    """Funde clips de legenda em um único SRT com tempos relativos à timeline."""
    events: list[tuple[float, float, str]] = []
    warnings: list[str] = []
    for clip in clips:
        asset = str(clip.get("asset") or "")
        path = resolver(asset)
        if not path or not Path(path).is_file():
            warnings.append(f"Legenda '{asset}' não encontrada; clip ignorado.")
            continue
        clip_start = float(clip.get("start", 0))
        clip_end = clip_start + float(clip.get("duration", 0))
        for start, end, body in _parse_srt(Path(path)):
            if end <= clip_start or start >= clip_end:
                continue
            events.append(
                (
                    max(start, clip_start) - clip_start,
                    min(end, clip_end) - clip_start,
                    body,
                )
            )
    if not events:
        raise RenderError("Legenda: nenhum cue dentro dos clips de legenda da timeline")

    events.sort(key=lambda item: (item[0], item[1]))
    merged: list[list[Any]] = []
    for start, end, body in events:
        if merged and start <= merged[-1][1] + 1e-6:
            merged[-1][1] = max(merged[-1][1], end)
            merged[-1][2] = (merged[-1][2] + "\n" + body).strip()
        else:
            merged.append([start, end, body])

    out = workdir / "subtitles_burned.srt"
    blocks = []
    for index, (start, end, body) in enumerate(merged, start=1):
        blocks.append(f"{index}\n{_srt_timestamp(start)} --> {_srt_timestamp(end)}\n{body}\n")
    out.write_text("\n".join(blocks), encoding="utf-8")
    return out, warnings


class FFmpegAdapter:
    """Executa renders a partir de timelines, com probe e validação de saída."""

    def __init__(self, config: FFmpegConfig | None = None) -> None:
        self.config = config or FFmpegConfig()
        self._ffmpeg_version_cache: str | None = None
        self._probe_cache: dict[str, dict[str, Any]] = {}

    # ---------------------------------------------------------------- process
    def _run(self, command: list[str], *, what: str) -> subprocess.CompletedProcess[str]:
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
        except FileNotFoundError as exc:
            raise RenderError(
                f"{what}: executável não encontrado ({command[0]}). Instale FFmpeg e adicione ao PATH."
            ) from exc
        if result.returncode != 0:
            tail = (result.stderr or result.stdout or "").strip().splitlines()[-12:]
            raise RenderError(f"{what} falhou (código {result.returncode}):\n" + "\n".join(tail))
        return result

    def _ffmpeg_version(self) -> str:
        if self._ffmpeg_version_cache is None:
            result = subprocess.run(
                [self.config.ffmpeg, "-version"],
                capture_output=True,
                text=True,
                check=False,
            )
            self._ffmpeg_version_cache = (result.stdout or result.stderr).splitlines()[0][:120]
        return self._ffmpeg_version

    # ------------------------------------------------------------------ probe
    def probe(self, path: str | Path) -> dict[str, Any]:
        file_path = Path(path)
        if not file_path.is_file():
            raise RenderError(f"probe: arquivo não encontrado: {file_path}")
        key = str(file_path.resolve())
        if key in self._probe_cache:
            return self._probe_cache[key]
        result = subprocess.run(
            [
                self.config.ffprobe,
                "-v",
                "error",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(file_path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise RenderError(f"probe: ffprobe falhou em {file_path}: {result.stderr.strip()[:400]}")
        data = json.loads(result.stdout or "{}")
        info = self._summarize(data)
        self._probe_cache[key] = info
        return info

    @staticmethod
    def _summarize(data: Mapping[str, Any]) -> dict[str, Any]:
        videos = [s for s in data.get("streams") or [] if s.get("codec_type") == "video"]
        audios = [s for s in data.get("streams") or [] if s.get("codec_type") == "audio"]
        subs = [s for s in data.get("streams") or [] if s.get("codec_type") == "subtitle"]
        video = videos[0] if videos else {}
        audio = audios[0] if audios else {}
        fmt = data.get("format") or {}

        def _fps(stream: Mapping[str, Any]) -> float | None:
            raw = stream.get("avg_frame_rate") or stream.get("r_frame_rate") or "0/1"
            try:
                num, den = raw.split("/")
                return float(num) / float(den) if float(den) else None
            except Exception:
                return None

        duration = fmt.get("duration") or video.get("duration") or audio.get("duration")
        return {
            "path": str(fmt.get("filename") or ""),
            "duration": float(duration) if duration not in (None, "N/A") else None,
            "size": int(fmt.get("size")) if fmt.get("size") else None,
            "width": int(video["width"]) if video.get("width") else None,
            "height": int(video["height"]) if video.get("height") else None,
            "fps": _fps(video),
            "video_codec": video.get("codec_name"),
            "audio_codec": audio.get("codec_name"),
            "audio_sample_rate": int(audio["sample_rate"]) if audio.get("sample_rate") else None,
            "has_video": bool(videos),
            "has_audio": bool(audios),
            "subtitle_streams": len(subs),
            "streams": data.get("streams") or [],
        }

    # ---------------------------------------------------------------- render
    def render(
        self,
        timeline: Mapping[str, Any],
        output: str | Path,
        *,
        preset: str = "final",
        resolver: Callable[[str], str | None] | None = None,
        overwrite: bool = True,
    ) -> dict[str, Any]:
        """Renderiza uma timeline em `output` e devolve metadados do render.

        Levanta RenderError para asset ausente, tipo de mídia incompatível
        ou falha do FFmpeg. Nunca altera os assets de entrada.
        """
        if preset not in _PRESETS:
            raise RenderError(f"Preset desconhecido: '{preset}' (use preview/review/final)")
        output_path = Path(output)
        if resolver is None:
            resolver = lambda asset: asset  # noqa: E731 — caminho absoluto/relativo esperado

        missing = find_missing_assets(timeline, resolver)
        if missing:
            raise RenderError("Render abortado: assets não encontrados -> " + ", ".join(missing[:10]))

        validate_timeline_semantics(timeline, resolver=resolver)

        crf, x264_preset, description = _PRESETS[preset]
        profile = timeline["profile"]
        width, height = int(profile["width"]), int(profile["height"])
        fps = float(profile["fps"])
        sample_rate = int(profile.get("audio_sample_rate") or 48000)
        total = max(
            (float(c["start"]) + float(c["duration"]) for t in timeline["tracks"] for c in t["clips"]),
            default=0.0,
        )
        if total <= 0:
            raise RenderError("Render abortado: timeline com duração zero")

        # --- inputs únicos (na ordem de primeira aparição)
        assets: list[str] = []
        for track in timeline["tracks"]:
            for clip in track["clips"]:
                asset = str(clip["asset"])
                if asset not in assets:
                    assets.append(asset)

        paths: dict[str, Path] = {}
        for asset in assets:
            resolved = Path(resolver(asset))
            if not resolved.is_file():
                raise RenderError(f"Asset não encontrado: {asset} -> {resolved}")
            paths[asset] = resolved

        # --- verifica compatibilidade de stream por trilha
        kind_cache: dict[str, str] = {}

        def stream_kind(asset: str) -> str:
            if asset not in kind_cache:
                info = self.probe(paths[asset])
                if info["has_video"] and info["has_audio"]:
                    kind_cache[asset] = "av"
                elif info["has_video"]:
                    kind_cache[asset] = "video"
                elif info["has_audio"]:
                    kind_cache[asset] = "audio"
                else:
                    kind_cache[asset] = "unknown"
            return kind_cache[asset]

        for track in timeline["tracks"]:
            wanted = "video" if track["type"] == "video" else "audio"
            for clip in track["clips"]:
                kind = stream_kind(str(clip["asset"]))
                if kind == "unknown":
                    raise RenderError(f"Asset sem vídeo/áudio utilizável: {clip['asset']}")
                if wanted == "video" and kind == "audio":
                    raise RenderError(
                        f"Trilha de vídeo usa asset sem vídeo: {clip['asset']} (cena {clip.get('scene_id')})"
                    )
                if wanted == "audio" and kind == "video":
                    # vídeo tem faixa de áudio: aceito, mas aviso no retorno
                    pass

        # --- monta inputs
        command: list[str] = [self.config.ffmpeg, "-hide_banner", "-nostdin"]
        input_index: dict[str, int] = {}
        for asset in assets:
            path = paths[asset]
            # Imagens precisam de loop para virar clip de vídeo com duração.
            if path.suffix.lower() in IMAGE_EXT:
                command += ["-loop", "1", "-framerate", _f(fps)]
            input_index[asset] = len(input_index)
            command += ["-i", str(path)]

        parts: list[str] = []
        video_tracks = [t for t in timeline["tracks"] if t["type"] == "video"]
        audio_tracks = [t for t in timeline["tracks"] if t["type"] == "audio"]
        subtitle_tracks = [t for t in timeline["tracks"] if t["type"] == "subtitle"]

        workdir = output_path.parent / ".render_tmp"
        workdir.mkdir(parents=True, exist_ok=True)

        # --- vídeo por trilha
        video_labels: list[str] = []
        for ti, track in enumerate(video_tracks):
            labels: list[str] = []
            for ci, clip in enumerate(track["clips"]):
                asset = str(clip["asset"])
                idx = input_index[asset]
                duration = float(clip["duration"])
                source_in = float(clip.get("source_in", 0))
                chain = [
                    f"trim=start={_f(source_in)}:duration={_f(duration)}",
                    "setpts=PTS-STARTPTS",
                ]
                fades = [e for e in (clip.get("effects") or []) if e in ("fade_in", "fade_out")]
                if "fade_in" in fades:
                    fade = min(1.0, duration / 2)
                    chain.append(f"fade=t=in:st=0:d={_f(fade)}")
                if "fade_out" in fades:
                    fade = min(1.0, duration / 2)
                    chain.append(f"fade=t=out:st={_f(max(0, duration - fade))}:d={_f(fade)}")
                chain += [
                    f"scale={width}:{height}:force_original_aspect_ratio=decrease",
                    f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black",
                    "setsar=1",
                    f"fps={_f(fps)}",
                    "format=yuv420p",
                ]
                label = f"[v{ti}_{ci}]"
                parts.append(f"[{idx}:v]" + ",".join(chain) + label)
                labels.append(label)
            if not labels:
                raise RenderError(f"Trilha de vídeo '{track['id']}' sem clips")
            if len(labels) == 1:
                video_labels.append(labels[0])
            else:
                out_label = f"[vt{ti}]"
                parts.append("".join(labels) + f"concat=n={len(labels)}:v=1:a=0{out_label}")
                video_labels.append(out_label)

        if not video_labels:
            raise RenderError("Timeline sem trilha de vídeo")

        if len(video_labels) == 1:
            vout_label = video_labels[0]
        else:
            vout_label = "[vout]"
            parts.append(
                "".join(video_labels) + f"concat=n={len(video_labels)}:v=1:a=0{vout_label}"
            )

        # --- legendas (queima do primeiro track de legenda disponível)
        subtitle_warning: str | None = None
        active_subtitles = [t for t in subtitle_tracks if t.get("clips")]
        if active_subtitles:
            merged, warnings = _merge_subtitle_clips(
                list(active_subtitles[0]["clips"]), resolver, workdir
            )
            subtitle_warning = "; ".join(warnings) if warnings else None
            parts.append(
                f"{vout_label}subtitles=filename={_escape_filter_path(merged)}[vfinal]"
            )
            vout_label = "[vfinal]"

        # --- áudio por trilha
        audio_labels: list[str] = []
        for ti, track in enumerate(audio_tracks):
            labels: list[str] = []
            for ci, clip in enumerate(track["clips"]):
                asset = str(clip["asset"])
                idx = input_index[asset]
                duration = float(clip["duration"])
                source_in = float(clip.get("source_in", 0))
                volume = float(clip.get("volume", 1.0))
                chain = [
                    f"atrim=start={_f(source_in)}:duration={_f(duration)}",
                    "asetpts=PTS-STARTPTS",
                    f"volume={_f(volume)}",
                    f"aresample={sample_rate}",
                ]
                label = f"[a{ti}_{ci}]"
                parts.append(f"[{idx}:a]" + ",".join(chain) + label)
                labels.append(label)
            if not labels:
                raise RenderError(f"Trilha de áudio '{track['id']}' sem clips")
            if len(labels) == 1:
                audio_labels.append(labels[0])
            else:
                out_label = f"[at{ti}]"
                parts.append("".join(labels) + f"concat=n={len(labels)}:v=0:a=1{out_label}")
                audio_labels.append(out_label)

        if audio_labels:
            if len(audio_labels) == 1:
                aout_label = audio_labels[0]
            else:
                aout_label = "[aout]"
                parts.append(
                    "".join(audio_labels)
                    + f"concat=n={len(audio_labels)}:v=0:a=1{aout_label}"
                )
            parts.append(f"{aout_label}apad=whole_dur={_f(total)}[aout_final]")
            map_args: list[str] = ["-map", vout_label, "-map", "[aout_final]"]
        else:
            map_args = ["-map", vout_label, "-an"]

        crf_value, x264_preset, _ = _PRESETS[preset]
        command += [
            "-filter_complex",
            ";".join(parts),
            *map_args,
            "-c:v",
            "libx264",
            "-preset",
            x264_preset,
            "-crf",
            crf_value,
            "-pix_fmt",
            "yuv420p",
            "-r",
            _f(fps),
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            str(sample_rate),
            "-t",
            _f(total),
            "-movflags",
            "+faststart",
            str(output_path),
        ]

        # --- cache determinístico
        plan_hash = self._plan_hash(timeline, preset, paths, total, width, height, fps, sample_rate)
        cache_dir = self.config.cache_dir or (output_path.parent / ".render_cache")
        cache_dir.mkdir(parents=True, exist_ok=True)
        cached_render = cache_dir / f"{plan_hash}.mp4"

        if cached_render.is_file() and not overwrite:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(cached_render, output_path)
            info = self.probe(output_path)
            return {
                "output": str(output_path),
                "preset": preset,
                "preset_description": description,
                "plan_hash": plan_hash,
                "cached": True,
                "duration": info["duration"],
                "size": output_path.stat().st_size,
                "command": command,
            }

        output_path.parent.mkdir(parents=True, exist_ok=True)
        self._run(command, what=f"render '{preset}' -> {output_path.name}")
        shutil.copy2(output_path, cached_render)
        info = self.probe(output_path)
        return {
            "output": str(output_path),
            "preset": preset,
            "preset_description": description,
            "plan_hash": plan_hash,
            "cached": False,
            "duration": info["duration"],
            "size": output_path.stat().st_size,
            "command": command,
            "subtitle_warning": subtitle_warning,
        }

    def _plan_hash(
        self,
        timeline: Mapping[str, Any],
        preset: str,
        paths: Mapping[str, Path],
        total: float,
        width: int,
        height: int,
        fps: float,
        sample_rate: int,
    ) -> str:
        """Hash da edição + assets (size/mtime) + engine + preset.

        size/mtime são usados em vez de sha256 dos vídeos para manter o
        cache rápido em mídias grandes; a lógica de render é determinística.
        """
        fingerprint = {
            "timeline": json.loads(json.dumps(timeline, sort_keys=True)),
            "preset": preset,
            "profile": {"width": width, "height": height, "fps": fps, "audio_sample_rate": sample_rate},
            "total_duration": round(total, 3),
            "ffmpeg": self._ffmpeg_version(),
            "assets": {
                asset: [str(paths[asset]), paths[asset].stat().st_size, int(paths[asset].stat().st_mtime_ns)]
                for asset in sorted(paths)
            },
        }
        return hashlib.sha256(
            json.dumps(fingerprint, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()

    # ------------------------------------------------------------- validation
    def validate_output(
        self,
        path: str | Path,
        *,
        expected: Mapping[str, Any] | None = None,
        require_audio: bool = True,
        duration_tolerance: float = 0.5,
    ) -> dict[str, Any]:
        """Confere o arquivo renderizado contra o perfil esperado (QA técnica básica)."""
        output_path = Path(path)
        checks: list[dict[str, Any]] = []

        def add(name: str, ok: bool, detail: str) -> None:
            checks.append({"name": name, "ok": bool(ok), "detail": detail})

        if not output_path.is_file():
            add("exists", False, "arquivo não encontrado")
            return {"ok": False, "checks": checks, "info": None}
        add("exists", True, f"{output_path.stat().st_size} bytes")

        info = self.probe(output_path)
        add("decodable", True, f"{info['duration']:.3f}s, {info['width']}x{info['height']}")

        if expected:
            if expected.get("width") and info["width"] != int(expected["width"]):
                add("resolution", False, f"{info['width']}x{info['height']} != {expected['width']}x{expected['height']}")
            else:
                add("resolution", True, f"{info['width']}x{info['height']}")
            if expected.get("height") and info["height"] != int(expected["height"]):
                add("frame_height", False, f"altura {info['height']} != {expected['height']}")
            if expected.get("fps") and info["fps"] is not None:
                delta = abs(info["fps"] - float(expected["fps"]))
                add("fps", delta <= 0.5, f"{info['fps']:.3f} fps (tolerância 0.5)")
            if expected.get("duration") is not None:
                if info["duration"] is None:
                    add("duration", False, "duração ilegível")
                else:
                    delta = abs(info["duration"] - float(expected["duration"]))
                    add("duration", delta <= duration_tolerance, f"{info['duration']:.3f}s (tolerância {duration_tolerance}s)")
        if require_audio and not info["has_audio"]:
            add("audio_stream", False, "nenhuma faixa de áudio")
        elif require_audio:
            add("audio_stream", True, f"codec {info['audio_codec']}")

        return {"ok": all(c["ok"] for c in checks), "checks": checks, "info": info}


def ensure_tools(ffmpeg: str = "ffmpeg", ffprobe: str = "ffprobe") -> None:
    """Falha cedo e com mensagem útil se o FFmpeg não estiver no PATH."""
    missing = [name for name in (ffmpeg, ffprobe) if shutil.which(name) is None]
    if missing:
        raise RenderError(
            "FFmpeg/FFprobe não encontrados: " + ", ".join(missing) + ". Instale e adicione ao PATH."
        )