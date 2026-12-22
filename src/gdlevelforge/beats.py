"""Analyse locale du rythme à partir d’un MP3 et de FFmpeg."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess

import numpy as np


@dataclass(frozen=True)
class BeatAnalysis:
    bpm: float
    beat_times: tuple[float, ...]
    duration: float


def detect_beats(path: str | Path) -> BeatAnalysis:
    """Décode l’audio avec FFmpeg puis estime le tempo par flux spectral."""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise RuntimeError("FFmpeg est requis. Installe-le avec : sudo apt install ffmpeg")

    source = Path(path)
    command = [ffmpeg, "-v", "error", "-i", str(source), "-vn", "-ac", "1",
               "-ar", "11025", "-f", "f32le", "-acodec", "pcm_f32le", "pipe:1"]
    try:
        decoded = subprocess.run(command, check=True, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, timeout=180)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Le décodage du MP3 a dépassé trois minutes.") from exc
    except subprocess.CalledProcessError as exc:
        details = exc.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"FFmpeg ne peut pas lire ce fichier : {details or source.name}") from exc

    samples = np.frombuffer(decoded.stdout, dtype="<f4")
    sample_rate = 11025
    if samples.size < sample_rate * 3:
        raise ValueError("Le fichier audio doit durer au moins trois secondes.")
    if not np.all(np.isfinite(samples)):
        raise ValueError("Le fichier audio contient des valeurs invalides.")

    frame_size, hop = 1024, 256
    window = np.hanning(frame_size).astype(np.float32)
    frame_count = 1 + (samples.size - frame_size) // hop
    flux = np.zeros(frame_count, dtype=np.float64)
    previous: np.ndarray | None = None
    batch_size = 1024
    for first in range(0, frame_count, batch_size):
        count = min(batch_size, frame_count - first)
        sample_first = first * hop
        sample_last = sample_first + (count - 1) * hop + frame_size
        frames = np.lib.stride_tricks.sliding_window_view(
            samples[sample_first:sample_last], frame_size)[::hop][:count]
        spectrum = np.abs(np.fft.rfft(frames * window, axis=1))
        if previous is not None:
            flux[first] = np.maximum(0.0, spectrum[0] - previous).sum()
        if count > 1:
            flux[first + 1:first + count] = np.maximum(0.0, spectrum[1:] - spectrum[:-1]).sum(axis=1)
        previous = spectrum[-1]

    flux = np.convolve(flux, np.ones(3, dtype=np.float64) / 3, mode="same")
    flux -= flux.mean()
    deviation = float(flux.std())
    if deviation < 1e-10:
        raise ValueError("Aucun beat net n’a été détecté dans ce fichier.")
    flux /= deviation

    fft_size = 1 << (2 * frame_count - 1).bit_length()
    spectrum = np.fft.rfft(flux, n=fft_size)
    correlation = np.fft.irfft(spectrum * spectrum.conjugate(), n=fft_size)[:frame_count]
    frames_per_second = sample_rate / hop
    min_lag = max(1, round(frames_per_second * 60 / 200))
    max_lag = min(frame_count - 1, round(frames_per_second * 60 / 55))
    if max_lag <= min_lag:
        raise ValueError("Durée insuffisante pour estimer un tempo.")
    lag = max(range(min_lag, max_lag + 1), key=lambda value: correlation[value] / correlation[0])
    period = 60.0 * sample_rate / (lag * hop)

    phase_scores = np.array([flux[phase::lag].sum() for phase in range(lag)])
    phase = int(phase_scores.argmax())
    beat_frames = np.arange(phase, frame_count, lag, dtype=np.float64)
    times = tuple(float(frame * hop / sample_rate) for frame in beat_frames)
    return BeatAnalysis(bpm=float(period), beat_times=times,
                        duration=float(samples.size / sample_rate))
