import subprocess
import shutil
from pathlib import Path


def make_media(
    path: str | Path,
    *,
    seconds: float = 4.0,
    width: int = 320,
    height: int = 240,
    fps: int = 25,
    color: str = "blue",
    audio: bool = True,
    volume: float = 0.5,
) -> Path:
    """Cria mídia sintética para testes (sem depender de câmera/música real)."""
    if shutil.which("ffmpeg") is None:
        raise unittest.SkipTest("ffmpeg não disponível para gerar mídia de teste")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "ffmpeg", "-hide_banner", "-y",
        "-f", "lavfi", "-i", f"color=c={color}:s={width}x{height}:d={seconds}:r={fps}",
    ]
    if audio:
        command += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}"]
    command += [
        "-vf", f"fps={fps}",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast",
    ]
    if audio:
        command += ["-af", f"volume={volume}", "-c:a", "aac", "-shortest"]
    else:
        command += ["-an"]
    command += [str(path)]
    subprocess.run(command, check=True, capture_output=True)
    return path