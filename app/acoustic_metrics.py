"""Local acoustic analysis (VAD pauses, F0 pitch expressiveness, audio slicing)."""
import io
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf

from config import MAX_SECONDS, TARGET_SR


def assess_audio_quality(x: np.ndarray, sr: int) -> dict:
    """Return objective recording-quality indicators before model analysis."""
    duration_s = float(len(x) / sr) if sr else 0.0
    if len(x) == 0:
        return {
            "duration_s": 0.0,
            "peak": 0.0,
            "clipping_ratio": 0.0,
            "rms_dbfs": None,
            "noise_floor_dbfs": None,
            "snr_db": None,
            "silence_ratio": 1.0,
            "score": 0.0,
            "status": "error",
            "issues": ["empty_audio"],
        }

    samples = np.asarray(x, dtype=np.float32)
    peak = float(np.max(np.abs(samples)))
    clipping_ratio = float(np.mean(np.abs(samples) >= 0.995))
    rms = float(np.sqrt(np.mean(samples**2) + 1e-12))
    rms_dbfs = float(20.0 * np.log10(max(rms, 1e-9)))

    frame_len = max(1, int(0.025 * sr))
    hop_len = max(1, int(0.010 * sr))
    frame_rms = librosa.feature.rms(
        y=samples,
        frame_length=frame_len,
        hop_length=hop_len,
        center=False,
    )[0] if len(samples) >= frame_len else np.array([rms], dtype=np.float32)
    frame_db = 20.0 * np.log10(np.maximum(frame_rms, 1e-9))
    noise_floor = float(np.percentile(frame_db, 15))
    speech_level = float(np.percentile(frame_db, 90))
    snr_db = max(0.0, speech_level - noise_floor)
    silence_threshold = max(noise_floor + 6.0, speech_level - 30.0)
    silence_ratio = float(np.mean(frame_db < silence_threshold))

    issues: list[str] = []
    penalty = 0
    if duration_s < 10:
        issues.append("too_short")
        penalty += 25
    if duration_s >= MAX_SECONDS - 0.2:
        issues.append("duration_capped")
        penalty += 10
    if rms_dbfs < -38:
        issues.append("low_volume")
        penalty += 25
    if clipping_ratio > 0.001:
        issues.append("clipping")
        penalty += 20
    if snr_db < 10:
        issues.append("noisy")
        penalty += 20
    if silence_ratio > 0.92:
        issues.append("mostly_silent")
        penalty += 40

    score = max(0, min(100, 100 - penalty))
    status = "error" if {"empty_audio", "mostly_silent"} & set(issues) else (
        "warning" if issues else "good"
    )
    return {
        "duration_s": round(duration_s, 2),
        "peak": round(peak, 4),
        "clipping_ratio": round(clipping_ratio, 6),
        "rms_dbfs": round(rms_dbfs, 1),
        "noise_floor_dbfs": round(noise_floor, 1),
        "snr_db": round(snr_db, 1),
        "silence_ratio": round(silence_ratio, 3),
        "score": score,
        "status": status,
        "issues": issues,
    }


def load_mono_16k(path_or_bytes: Path | bytes) -> tuple[np.ndarray, int]:
    """Load audio into float32 mono at 16 kHz."""
    if isinstance(path_or_bytes, (str, Path)):
        wav, sr = sf.read(str(path_or_bytes), dtype="float32")
    else:
        wav, sr = sf.read(io.BytesIO(path_or_bytes), dtype="float32")

    x = np.asarray(wav, dtype=np.float32)
    if x.ndim > 1:
        x = np.mean(x, axis=1)
    if int(sr) != TARGET_SR:
        x = np.asarray(
            librosa.resample(y=x, orig_sr=int(sr), target_sr=TARGET_SR),
            dtype=np.float32,
        )
    max_samples = int(MAX_SECONDS * TARGET_SR)
    if x.shape[0] > max_samples:
        x = x[:max_samples]
    return x, TARGET_SR


def slice_wav_bytes(wav_path: Path, start_s: float, end_s: float, *, delivery: bool = False) -> bytes:
    """Return a short WAV slice [start_s, end_s] for playback comparison."""
    x, sr = load_mono_16k(wav_path)
    total_s = len(x) / sr
    s = max(0.0, min(total_s, float(start_s)))
    e = max(s + 0.2, min(total_s, float(end_s)))
    seg = x[int(s * sr) : int(e * sr)]
    if delivery:
        # Give the listener a moment before and after the utterance, even at file edges.
        seg = np.pad(seg, (round(0.12 * sr), round(0.30 * sr)))
    buf = io.BytesIO()
    sf.write(buf, seg, sr, format="WAV")
    return buf.getvalue()


def delivery_clip_bounds(
    audio: np.ndarray, sample_rate: int, start_s: float, end_s: float
) -> tuple[float, float] | None:
    """Move estimated utterance edges into nearby pauses before cutting audio."""
    duration = len(audio) / sample_rate
    start_s, end_s = max(0.0, start_s), min(duration, end_s)
    if end_s <= start_s:
        return None

    # Work on the candidate and its immediate surroundings. Long silence elsewhere
    # in the recording should not influence the energy threshold.
    frame_size = round(0.02 * sample_rate)
    offset = max(0, int((start_s - 1.5) * sample_rate))
    window = audio[offset : int((end_s + 1.5) * sample_rate)]
    frames = window[:len(window) // frame_size * frame_size].reshape(-1, frame_size)
    if not len(frames):
        return None
    rms = np.sqrt(np.mean(frames**2, axis=1))
    expected = rms[int((start_s - offset / sample_rate) / 0.02) : int((end_s - offset / sample_rate) / 0.02) + 1]
    if not len(expected) or np.max(expected) < 1e-5:
        return None
    quiet = rms < np.percentile(expected, 95) * 0.12
    edges = np.flatnonzero(np.diff(np.r_[False, quiet, False]))
    pause_centers = [
        offset / sample_rate + (left + right) * 0.01
        for left, right in zip(edges[::2], edges[1::2])
        if right - left >= 8
    ]

    def snap(target: float, file_edge: float) -> float | None:
        if abs(target - file_edge) <= 0.2:
            return file_edge
        if not pause_centers:
            return None
        nearest = min(pause_centers, key=lambda pause: abs(pause - target))
        return nearest if abs(nearest - target) <= 1.1 else None

    start = snap(start_s, 0.0)
    end = snap(end_s, duration)
    if start is None or end is None or end - start < 0.2:
        return None
    return round(float(start), 2), round(float(end), 2)


def analyze_acoustics(wav_path: Path) -> dict:
    """Compute objective timing, pause (VAD) and pitch (F0) metrics locally."""
    x, sr = load_mono_16k(wav_path)
    duration_s = float(len(x) / sr)
    audio_quality = assess_audio_quality(x, sr)
    if duration_s < 0.2:
        return {
            "duration_s": round(duration_s, 2),
            "speech_s": 0.0,
            "pause_s": round(duration_s, 2),
            "speech_ratio": 0.0,
            "pauses": [],
            "long_pause_count": 0,
            "f0_mean_hz": None,
            "f0_std_hz": None,
            "voiced_ratio": 0.0,
            "tone_note": "Audio too short to measure.",
            "quality": audio_quality,
        }

    # Frame RMS energy (25 ms frame, 10 ms hop) — same principle as Assignment 2 VAD
    frame_len = int(0.025 * sr)
    hop_len = int(0.010 * sr)
    rms = librosa.feature.rms(y=x, frame_length=frame_len, hop_length=hop_len)[0]
    rms_db = librosa.amplitude_to_db(rms + 1e-9, ref=np.max)
    # Adaptive silence threshold relative to speech peak, bounded to avoid flagging quiet breath as speech
    active_mask = rms_db > -32.0

    # Find contiguous silent segments >= 0.55 s inside speech bounds
    speech_indices = np.where(active_mask)[0]
    if len(speech_indices) == 0:
        return {
            "duration_s": round(duration_s, 2),
            "speech_s": 0.0,
            "pause_s": round(duration_s, 2),
            "speech_ratio": 0.0,
            "pauses": [],
            "long_pause_count": 0,
            "f0_mean_hz": None,
            "f0_std_hz": None,
            "voiced_ratio": 0.0,
            "tone_note": "No clear speech energy detected.",
            "quality": audio_quality,
        }

    first_sp = int(speech_indices[0])
    last_sp = int(speech_indices[-1])
    pauses = []
    in_sil = False
    sil_start = 0
    for idx in range(first_sp, last_sp + 1):
        if not active_mask[idx] and not in_sil:
            in_sil = True
            sil_start = idx
        elif active_mask[idx] and in_sil:
            in_sil = False
            dur = (idx - sil_start) * hop_len / sr
            if dur >= 0.55:
                pauses.append(
                    {
                        "start_s": round(sil_start * hop_len / sr, 2),
                        "end_s": round(idx * hop_len / sr, 2),
                        "duration_s": round(dur, 2),
                        "kind": "long_hesitation" if dur >= 1.2 else "short_pause",
                    }
                )

    speech_s = float(np.sum(active_mask) * hop_len / sr)
    pause_s = max(0.0, duration_s - speech_s)
    speech_ratio = speech_s / duration_s if duration_s > 0 else 0.0

    # F0 pitch contour (YIN, inspired by Assignment 3 Q2)
    try:
        f0 = librosa.yin(x, fmin=65, fmax=400, sr=sr, frame_length=2048, hop_length=hop_len)
        # Filter unvoiced / out-of-range frames by energy + plausible pitch bounds
        min_len = min(len(f0), len(active_mask))
        valid_f0 = f0[:min_len][active_mask[:min_len]]
        valid_f0 = valid_f0[(valid_f0 > 70) & (valid_f0 < 380)]
        voiced_ratio = float(len(valid_f0) / max(1, min_len))
        if len(valid_f0) >= 5:
            f0_mean = float(np.mean(valid_f0))
            f0_std = float(np.std(valid_f0))
        else:
            f0_mean, f0_std = None, None
    except Exception:
        f0_mean, f0_std, voiced_ratio = None, None, 0.0

    if f0_std is None:
        tone_note = "Insufficient voiced frames for pitch estimation."
    elif f0_std < 18.0:
        tone_note = f"Pitch variation is relatively flat (F0 std = {f0_std:.1f} Hz); try adding vocal emphasis on key points."
    elif f0_std > 55.0:
        tone_note = f"Pitch variation is dynamic (F0 std = {f0_std:.1f} Hz); expressive delivery."
    else:
        tone_note = f"Pitch variation is moderate and natural (F0 std = {f0_std:.1f} Hz)."

    long_pauses = [p for p in pauses if p["duration_s"] >= 1.2]
    return {
        "duration_s": round(duration_s, 2),
        "speech_s": round(speech_s, 2),
        "pause_s": round(pause_s, 2),
        "speech_ratio": round(speech_ratio, 3),
        "speech_start_s": round(first_sp * hop_len / sr, 2),
        "speech_end_s": round(last_sp * hop_len / sr, 2),
        "pauses": pauses,
        "long_pause_count": len(long_pauses),
        "f0_mean_hz": round(f0_mean, 1) if f0_mean is not None else None,
        "f0_std_hz": round(f0_std, 1) if f0_std is not None else None,
        "voiced_ratio": round(voiced_ratio, 3),
        "tone_note": tone_note,
        "quality": audio_quality,
    }
