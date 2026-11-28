"""Local acoustic analysis (VAD pauses, F0 pitch expressiveness, audio slicing)."""
import io
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf

from config import MAX_SECONDS, TARGET_SR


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


def slice_wav_bytes(wav_path: Path, start_s: float, end_s: float) -> bytes:
    """Return a short WAV slice [start_s, end_s] for playback comparison."""
    x, sr = load_mono_16k(wav_path)
    total_s = len(x) / sr
    s = max(0.0, min(total_s, float(start_s)))
    e = max(s + 0.2, min(total_s, float(end_s)))
    seg = x[int(s * sr) : int(e * sr)]
    buf = io.BytesIO()
    sf.write(buf, seg, sr, format="WAV")
    return buf.getvalue()


def analyze_acoustics(wav_path: Path) -> dict:
    """Compute objective timing, pause (VAD) and pitch (F0) metrics locally."""
    x, sr = load_mono_16k(wav_path)
    duration_s = float(len(x) / sr)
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
    }
