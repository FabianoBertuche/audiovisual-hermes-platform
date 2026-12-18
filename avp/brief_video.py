"""Roteiro em texto -> vídeo (narração PT-BR + cenas geradas + QA).

O agente escreve o roteiro; este módulo executa a produção:
- narração via pyttsx3 (SAPI, voz pt-BR quando disponível);
- cenas geradas no FFmpeg (cor de fundo + título + texto na tela), sem imagem fornecida;
- concatenação e QA automático.

Não substitui imagem/vídeo gerado por IA: para fotorrealismo ou B-roll, é preciso
um provider de mídia (opcional). Aqui o vídeo nasce 100% do texto.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import AVPError, RenderError
from .ffmpeg_adapter import FFmpegAdapter, ensure_tools
from .qa import run_qa

FONT_CANDIDATES = (
    Path("C:/Windows/Fonts/arial.ttf"),
    Path("C:/Windows/Fonts/segoeui.ttf"),
    Path("C:/Windows/Fonts/calibri.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
)

_HEX = re.compile(r"^#?[0-9a-fA-F]{6}$")


@dataclass
class Scene:
    headline: str
    text: str
    seconds: float
    color: str


def _load_script(path: str | Path) -> dict[str, Any]:
    script_path = Path(path).expanduser()
    if not script_path.is_file():
        raise AVPError(f"Script não encontrado: {script_path}")
    try:
        data = json.loads(script_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise AVPError(f"Script inválido (JSON): {exc}") from exc
    if not isinstance(data, dict):
        raise AVPError("Script deve ser um objeto JSON")
    scenes = data.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise AVPError("Script precisa de pelo menos um item em 'scenes'")
    parsed: list[Scene] = []
    for index, item in enumerate(scenes, start=1):
        if not isinstance(item, dict):
            raise AVPError(f"Scene {index} deve ser um objeto")
        headline = str(item.get("headline") or "").strip()
        text = str(item.get("text") or "").strip()
        if not headline or not text:
            raise AVPError(f"Scene {index} exige 'headline' e 'text'")
        try:
            seconds = float(item.get("seconds", 6))
        except (TypeError, ValueError) as exc:
            raise AVPError(f"Scene {index}: 'seconds' inválido") from exc
        if seconds <= 0:
            raise AVPError(f"Scene {index}: 'seconds' deve ser > 0")
        color = str(item.get("color") or "#1b263b").strip()
        if not _HEX.match(color):
            raise AVPError(f"Scene {index}: 'color' deve ser hexadecimal (#RRGGBB)")
        parsed.append(Scene(headline=headline, text=text, seconds=seconds, color=color))
    data["scenes"] = [scene.__dict__ for scene in parsed]
    data.setdefault("title", "Vídeo")
    data.setdefault("width", 1080)
    data.setdefault("height", 1920)
    data.setdefault("fps", 30)
    return data


def _find_font() -> Path:
    for candidate in FONT_CANDIDATES:
        if candidate.is_file():
            return candidate
    raise RenderError(
        "Nenhuma fonte TTF encontrada para drawtext. Ajuste FONT_CANDIDATES em avp/brief_video.py."
    )


def _color_hex(value: str) -> str:
    return f"0x{value.lstrip('#')}"


def _probe_duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True,
        text=True,
        check=False,
    )
    try:
        return float((result.stdout or "0").strip() or 0)
    except ValueError:
        return 0.0


def _speak(text: str, destination: Path, *, rate: int = 175) -> bool:
    """Gera WAV pt-BR com pyttsx3/SAPI. Retorna False se não houver voz utilizável."""
    try:
        import pyttsx3  # type: ignore
    except Exception:
        return False
    try:
        engine = pyttsx3.init()
        engine.setProperty("rate", rate)
        voices = engine.getProperty("voices") or []
        preference = [
            voice for voice in voices
            if any("pt-BR" in str(lang) for lang in (getattr(voice, "languages", []) or []))
        ]
        if preference:
            engine.setProperty("voice", preference[0].id)
        elif voices:
            engine.setProperty("voice", voices[0].id)
        else:
            return False
        destination.parent.mkdir(parents=True, exist_ok=True)
        engine.save_to_file(text, str(destination))
        engine.runAndWait()
        return destination.is_file() and destination.stat().st_size > 1000
    except Exception:
        return False


def _trim_voice(path: Path) -> bool:
    """Remove silêncio das bordas da locução (evita silêncio longo entre cenas)."""
    trimmed = path.with_suffix(".trim.wav")
    filter_chain = (
        "silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.05,"
        "areverse,silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.05,areverse"
    )
    result = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(path),
         "-af", filter_chain, "-ar", "48000", str(trimmed)],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0 or not trimmed.is_file():
        return False
    trimmed.replace(path)
    return True


def _render_scene(
    scene: Scene,
    *,
    voice_wav: Path | None,
    out_path: Path,
    width: int,
    height: int,
    fps: int,
    font: Path,
    workdir: Path,
) -> float:
    """Renderiza uma cena (vídeo + narração, ou só vídeo) e devolve a duração."""
    voice = voice_wav is not None
    voice_duration = _probe_duration(voice_wav) if voice else 0.0
    duration = max(scene.seconds, voice_duration + 0.35) if voice else scene.seconds

    head_txt = workdir / f"head_{uuid.uuid4().hex[:8]}.txt"
    body_txt = workdir / f"body_{uuid.uuid4().hex[:8]}.txt"
    head_txt.write_text(scene.headline, encoding="utf-8")
    body_txt.write_text(scene.text, encoding="utf-8")

    local_font = workdir / "font.ttf"
    if not local_font.exists():
        shutil.copyfile(font, local_font)

    headline_size = max(28, int(height * 0.062))
    body_size = max(20, int(height * 0.042))
    headline_y = int(height * 0.20)
    body_y = int(height * 0.52)

    source = f"color=c={_color_hex(scene.color)}:s={width}x{height}:r={fps}:d={duration:.3f}"
    command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    command += ["-f", "lavfi", "-i", source]
    if voice:
        command += ["-i", str(voice_wav)]

    graph = (
        f"[0:v]trim=0:{duration:.3f},setpts=PTS-STARTPTS,"
        f"fade=t=in:st=0:d=0.4,fade=t=out:st={max(0, duration - 0.4):.3f}:d=0.4,"
        f"drawtext=fontfile=font.ttf:textfile={head_txt.name}:fontcolor=white:fontsize={headline_size}:"
        f"x=(w-text_w)/2:y={headline_y}:line_spacing=12,"
        f"drawtext=fontfile=font.ttf:textfile={body_txt.name}:fontcolor=white:fontsize={body_size}:"
        f"x=(w-text_w)/2:y={body_y}:line_spacing=8:box=1:boxcolor=black@0.35:boxborderw=24[vout]"
    )
    if voice:
        # remove silêncio nas bordas da locução e completa até a duração da cena
        graph += (
            ";[1:a]silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.05,"
            "areverse,silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.05,"
            "areverse,apad[aout]"
        )

    command += ["-filter_complex", graph, "-map", "[vout]"]
    command += ["-map", "[aout]"] if voice else ["-an"]
    command += [
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
        "-pix_fmt", "yuv420p", "-r", str(fps), "-t", f"{duration:.3f}",
    ]
    if voice:
        command += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    command += [str(out_path)]

    result = subprocess.run(
        command, capture_output=True, text=True, check=False, cwd=str(workdir)
    )
    if result.returncode != 0:
        raise RenderError(f"Falha ao renderizar cena '{scene.headline}': {result.stderr.strip()[:500]}")
    return _probe_duration(out_path) or duration


def render_brief_video(
    script: str | Path,
    output: str | Path,
    *,
    voice: str = "auto",
    rate: int = 175,
    workdir: str | Path | None = None,
) -> dict[str, Any]:
    """Produz o vídeo a partir do script. `voice`: auto|on|off."""
    ensure_tools()
    data = _load_script(script)
    width, height, fps = int(data["width"]), int(data["height"]), int(data["fps"])
    output_path = Path(output).expanduser()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    font = _find_font()

    use_voice = voice in ("auto", "on")
    if voice == "auto":
        probe = Path(tempfile.gettempdir()) / f"avp_voice_probe_{uuid.uuid4().hex[:8]}.wav"
        use_voice = _speak("Teste de locução.", probe, rate=rate)
        if probe.exists():
            probe.unlink(missing_ok=True)

    work = Path(workdir) if workdir else output_path.parent / f".brief_{uuid.uuid4().hex[:8]}"
    work.mkdir(parents=True, exist_ok=True)
    scenes_dir = work / "scenes"
    scenes_dir.mkdir(exist_ok=True)

    warnings: list[str] = []
    voices: dict[int, Path | None] = {}
    if use_voice:
        for index, scene_data in enumerate(data["scenes"], start=1):
            scene = Scene(**scene_data)
            voice_path = work / f"voice_{index:02d}.wav"
            if not _speak(scene.text, voice_path, rate=rate):
                voices[index] = None
            else:
                voices[index] = voice_path if _trim_voice(voice_path) else None
        if any(path is None for path in voices.values()):
            use_voice = False
            voices = {}
            warnings.append("Narração indisponível para todas as cenas; vídeo sem áudio.")

    rendered: list[dict[str, Any]] = []
    for index, scene_data in enumerate(data["scenes"], start=1):
        scene = Scene(**scene_data)
        voice_wav = voices.get(index) if use_voice else None
        scene_path = scenes_dir / f"scene_{index:02d}.mp4"
        duration = _render_scene(
            scene,
            voice_wav=voice_wav,
            out_path=scene_path,
            width=width,
            height=height,
            fps=fps,
            font=font,
            workdir=work,
        )
        rendered.append(
            {"scene": index, "headline": scene.headline, "file": str(scene_path), "duration": round(duration, 3)}
        )

    list_path = work / "list.txt"
    list_path.write_text(
        "".join(f"file '{Path(item['file']).as_posix()}'\n" for item in rendered),
        encoding="utf-8",
    )
    concat_cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "concat", "-safe", "0", "-i", str(list_path),
        "-c", "copy", str(output_path),
    ]
    result = subprocess.run(concat_cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        concat_cmd = [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "concat", "-safe", "0", "-i", str(list_path),
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", str(output_path),
        ]
        result = subprocess.run(concat_cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RenderError(f"Falha ao concatenar cenas: {result.stderr.strip()[:500]}")

    adapter = FFmpegAdapter()
    probe = adapter.probe(output_path)
    expected = {
        "width": width,
        "height": height,
        "fps": fps,
        "duration": round(sum(item["duration"] for item in rendered), 3),
    }
    qa = run_qa(output_path, expected=expected, require_audio=use_voice)
    qa["script"] = str(Path(script))
    qa["voice"] = "on" if use_voice else "off"

    shutil.rmtree(work, ignore_errors=True)
    return {
        "output": str(output_path),
        "sha256": _sha256(output_path),
        "width": width,
        "height": height,
        "fps": fps,
        "duration": probe.get("duration"),
        "scenes": len(rendered),
        "voice": "on" if use_voice else "off",
        "warnings": warnings,
        "qa_status": qa["status"],
        "qa_report": qa,
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()