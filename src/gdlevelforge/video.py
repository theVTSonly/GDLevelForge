"""Extraction bornée de frames GIF/vidéo pour l’animation en blocs."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess

import numpy as np


def extract_frames(path: str | Path, width: int, height: int,
                   fps: float, duration: float) -> tuple[np.ndarray, ...]:
    """Extrait une séquence RGB à taille fixe, sans audio ni fichiers temporaires."""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise RuntimeError("FFmpeg est requis. Installe-le avec : sudo apt install ffmpeg")
    source = Path(path)
    filters = (f"fps={fps},scale={width}:{height}:force_original_aspect_ratio=decrease,"
               f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black")
    command = [ffmpeg, "-v", "error", "-i", str(source), "-an", "-vf", filters,
               "-t", str(duration), "-frames:v", str(int(fps * duration) + 1),
               "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
    try:
        output = subprocess.run(command, check=True, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=max(60, duration * 8))
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("L’extraction des images a pris trop longtemps.") from exc
    except subprocess.CalledProcessError as exc:
        details = exc.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"FFmpeg ne peut pas lire cette vidéo/GIF : {details or source.name}") from exc

    pixels_per_frame = width * height * 3
    frame_count = len(output.stdout) // pixels_per_frame
    if frame_count == 0:
        raise ValueError("Aucune image n’a pu être extraite du fichier.")
    raw = np.frombuffer(output.stdout[:frame_count * pixels_per_frame], dtype=np.uint8)
    frames = raw.reshape(frame_count, height, width, 3)
    return tuple(frame.copy() for frame in frames)
