"""Pipeline de análise de mídia (documento 08).

Inspeção técnica (FFprobe), extração de áudio (FFmpeg), detecção de cenas
(FFmpeg scene detection), amostragem de quadros e índice semântico por
segmentos. Transcrição (Whisper.cpp) é opcional: sem binário/modelo, o
pipeline retorna `transcript: null` com aviso em vez de falhar o resto.

Tecnologias candidatas, não componentes assumidos como instalados.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Mapping, Sequence

from .errors import ExternalDependencyMissing, RenderError


def _run(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(command),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _require_tool(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        raise ExternalDependencyMissing(f"Ferramenta '{name}' não encontrada no PATH.")
    return path


def inspect_media(path: str | Path) -> dict[str, Any]:
    """Retorna duração, resolução, FPS, codecs e tamanho (FFprobe)."""
    file_path = Path(path)
    if not file_path.is_file():
        raise RenderError(f"Arquivo não encontrado: {file_path}")
    ffprobe = _require_tool("ffprobe")
    result = _run(
        [
            ffprobe,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(file_path),
        ]
    )
    if result.returncode != 0:
        raise RenderError(f"FFprobe falhou em {file_path}: {result.stderr.strip()[:400]}")
    data = json.loads(result.stdout or "{}")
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

    duration = fmt.get("duration") or video.get("duration") or audio.get("duration")
    return {
        "file": str(file_path),
        "filename": file_path.name,
        "size_bytes": int(fmt.get("size") or file_path.stat().st_size),
        "duration": float(duration) if duration not in (None, "N/A") else None,
        "width": int(video["width"]) if video.get("width") else None,
        "height": int(video["height"]) if video.get("height") else None,
        "fps": fps(video),
        "video_codec": video.get("codec_name"),
        "audio_codec": audio.get("codec_name"),
        "has_video": bool(videos),
        "has_audio": bool(audios),
        "bit_rate": int(fmt.get("bit_rate")) if fmt.get("bit_rate") else None,
    }


def extract_audio(
    source: str | Path,
    destination: str | Path,
    *,
    sample_rate: int = 48000,
    channels: int = 2,
) -> Path:
    """Extrai áudio para WAV 16-bit (entrada para Whisper/ análise)."""
    src, dst = Path(source), Path(destination)
    if not src.is_file():
        raise RenderError(f"Áudio de origem não encontrado: {src}")
    ffmpeg = _require_tool("ffmpeg")
    dst.parent.mkdir(parents=True, exist_ok=True)
    result = _run(
        [
            ffmpeg,
            "-hide_banner",
            "-y",
            "-i",
            str(src),
            "-vn",
            "-ac",
            str(channels),
            "-ar",
            str(sample_rate),
            "-c:a",
            "pcm_s16le",
            str(dst),
        ]
    )
    if result.returncode != 0:
        raise RenderError(f"Falha ao extrair áudio: {result.stderr.strip()[:400]}")
    return dst


def detect_scenes(source: str | Path, threshold: float = 0.3) -> list[float]:
    """Retorna os timestamps de corte (sons de cena) em segundos."""
    ffmpeg = _require_tool("ffmpeg")
    result = _run(
        [
            ffmpeg,
            "-hide_banner",
            "-i",
            str(source),
            "-vf",
            f"select='gt(scene,{threshold})',showinfo",
            "-an",
            "-f",
            "null",
            "-",
        ]
    )
    if result.returncode != 0:
        raise RenderError(f"Falha na detecção de cenas: {result.stderr.strip()[:400]}")
    import re

    times = [float(x) for x in re.findall(r"pts_time:([0-9.]+)", result.stderr)]
    # showinfo repete o timestamp por frame na saída; mantém ordem e unicidade
    unique: list[float] = []
    for value in times:
        if not unique or abs(value - unique[-1]) > 1e-6:
            unique.append(value)
    return unique


def extract_frames(
    source: str | Path,
    output_dir: str | Path,
    *,
    fps: float = 1.0,
    width: int = 320,
    prefix: str = "frame",
) -> list[Path]:
    """Amostra quadros para inspeção/visual search (não é descrição automática)."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    ffmpeg = _require_tool("ffmpeg")
    pattern = out / f"{prefix}_%04d.jpg"
    result = _run(
        [
            ffmpeg,
            "-hide_banner",
            "-y",
            "-i",
            str(source),
            "-vf",
            f"fps={fps},scale={width}:-2",
            "-q:v",
            "3",
            str(pattern),
        ]
    )
    if result.returncode != 0:
        raise RenderError(f"Falha ao extrair quadros: {result.stderr.strip()[:400]}")
    return sorted(out.glob(f"{prefix}_*.jpg"))


def transcribe(
    audio: str | Path,
    model: str | Path,
    *,
    binary: str = "whisper-cli",
    language: str | None = None,
) -> dict[str, Any] | None:
    """Transcreve com Whisper.cpp quando os binários estão disponíveis.

    Retorna None (com motivo) quando a dependência opcional não existe —
    análise continua sem transcrição. Não instala nada.
    """
    executable = shutil.which(binary)
    if executable is None:
        return {
            "available": False,
            "reason": f"binário '{binary}' não encontrado; instale whisper.cpp para transcrição",
        }
    model_path = Path(model)
    if not model_path.is_file():
        return {"available": False, "reason": f"modelo Whisper não encontrado: {model_path}"}

    command = [executable, "-m", str(model_path), "-f", str(audio)]
    if language:
        command += ["-l", language]
    result = _run(command)
    if result.returncode != 0:
        return {
            "available": False,
            "reason": "whisper falhou: " + (result.stderr or result.stdout).strip()[:400],
        }
    text = (result.stdout or "").strip()
    if not text:
        # Algumas compilações escrevem o texto em arquivo ao lado da entrada
        candidate = Path(audio).with_suffix(".txt")
        if candidate.is_file():
            text = candidate.read_text(encoding="utf-8", errors="replace").strip()
    if not text:
        return {"available": False, "reason": "whisper não retornou texto"}
    return {"available": True, "text": text, "language": language}


def build_index(asset_id: str, segments: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Índice semântico por segmentos (formato do documento 08)."""
    return {
        "asset_id": asset_id,
        "segments": [
            {
                "segment_id": segment.get("segment_id") or f"SEG_{index + 1:03d}",
                "start": float(segment.get("start", 0)),
                "end": float(segment.get("end", 0)),
                "description": segment.get("description", ""),
                "visual_tags": list(segment.get("visual_tags") or []),
                "quality": dict(segment.get("quality") or {}),
            }
            for index, segment in enumerate(segments)
        ],
    }


def analyze_media(
    source: str | Path,
    *,
    workdir: str | Path | None = None,
    scene_threshold: float = 0.3,
    frame_fps: float = 1.0,
    transcript_model: str | Path | None = None,
    transcript_binary: str = "whisper-cli",
    language: str | None = None,
    asset_id: str | None = None,
) -> dict[str, Any]:
    """Orquestra inspeção + áudio + cortes + quadros (+ transcrição opcional)."""
    src = Path(source)
    if not src.is_file():
        raise RenderError(f"Arquivo não encontrado: {src}")
    work = Path(workdir) if workdir else src.parent / f".analysis_{src.stem}"
    work.mkdir(parents=True, exist_ok=True)

    info = inspect_media(src)
    audio_path = extract_audio(src, work / "audio.wav") if info["has_audio"] else None

    cuts = detect_scenes(src, threshold=scene_threshold) if info["has_video"] else []
    frames = extract_frames(src, work / "frames", fps=frame_fps) if info["has_video"] else []

    transcript = None
    if transcript_model is not None and audio_path is not None:
        transcript = transcribe(
            audio_path,
            transcript_model,
            binary=transcript_binary,
            language=language,
        )

    segments: list[dict[str, Any]] = []
    boundaries = [0.0] + [c for c in cuts if c > 0] + [info["duration"] or 0.0]
    for index in range(len(boundaries) - 1):
        start, end = boundaries[index], boundaries[index + 1]
        if end <= start:
            continue
        segments.append(
            {
                "segment_id": f"SEG_{index + 1:03d}",
                "start": round(start, 3),
                "end": round(end, 3),
                "description": "",
                "visual_tags": [],
                "quality": {},
            }
        )

    index_payload = build_index(asset_id or f"ASSET_{src.stem[:8].upper()}", segments)
    return {
        "source": str(src),
        "asset_id": asset_id or f"ASSET_{src.stem[:8].upper()}",
        "inspect": info,
        "workdir": str(work),
        "audio": str(audio_path) if audio_path else None,
        "scene_cuts": [round(c, 3) for c in cuts],
        "frames": [str(f) for f in frames],
        "transcript": transcript,
        "index": index_payload,
    }