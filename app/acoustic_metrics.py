"""Local acoustic analysis (VAD pauses, F0 pitch expressiveness, audio slicing)."""
import io
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf

from config import MAX_SECONDS, TARGET_SR
from scoring import FLAT_SEMITONE_RANGE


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


def _refine_speech_mask(
    active_mask: np.ndarray,
    hop_s: float,
    *,
    min_speech_s: float = 0.10,
    min_gap_s: float = 0.10,
) -> np.ndarray:
    """Refine an energy-based VAD mask with the boundary rules taught in class.

    Merge short gaps between speech runs, then reject isolated detections.
    """
    mask = np.asarray(active_mask, dtype=bool).copy()
    n = len(mask)
    if not n:
        return mask
    min_speech = max(1, int(round(min_speech_s / hop_s)))
    min_gap = max(1, int(round(min_gap_s / hop_s)))
    gap_edges = np.flatnonzero(np.diff(np.r_[False, ~mask, False]))
    for start, end in zip(gap_edges[::2], gap_edges[1::2]):
        if start > 0 and end < n and end - start < min_gap:
            mask[start:end] = True
    speech_edges = np.flatnonzero(np.diff(np.r_[False, mask, False]))
    for start, end in zip(speech_edges[::2], speech_edges[1::2]):
        if end - start < min_speech:
            mask[start:end] = False
    return mask


def _describe_speech_spectrum(x: np.ndarray, sr: int, hop_len: int, active_mask: np.ndarray) -> dict | None:
    # Sample one in four VAD frames and share one transform across all features.
    n_fft = 512
    hop = hop_len * 4
    selected = active_mask[::4]
    if not np.any(selected):
        return None
    try:
        magnitude = np.abs(librosa.stft(x, n_fft=n_fft, hop_length=hop))[:, selected]
        centroid = librosa.feature.spectral_centroid(S=magnitude, sr=sr)
        bandwidth = librosa.feature.spectral_bandwidth(S=magnitude, sr=sr, centroid=centroid)
        rolloff = librosa.feature.spectral_rolloff(S=magnitude, sr=sr)
        flatness = librosa.feature.spectral_flatness(S=magnitude)
        zcr = librosa.feature.zero_crossing_rate(y=x, frame_length=n_fft, hop_length=hop)[:, selected]
        mel = librosa.feature.melspectrogram(S=magnitude**2, sr=sr, n_fft=n_fft, n_mels=40)
        mfcc = librosa.feature.mfcc(S=librosa.power_to_db(mel), n_mfcc=13)
    except (ValueError, FloatingPointError):
        return None
    return {
        "centroid_hz": round(float(centroid.mean()), 1),
        "bandwidth_hz": round(float(bandwidth.mean()), 1),
        "rolloff_hz": round(float(rolloff.mean()), 1),
        "flatness": round(float(flatness.mean()), 4),
        "zcr": round(float(zcr.mean()), 4),
        "mfcc_mean": [round(float(value), 2) for value in mfcc.mean(axis=1)],
    }


def analyze_acoustics(wav_path: Path | bytes) -> dict:
    """Compute objective timing, pause (VAD) and pitch (F0) metrics locally."""
    x, sr = load_mono_16k(wav_path)
    duration_s = float(len(x) / sr)
    clipped_ratio = float(np.mean(np.abs(x) >= 0.999)) if len(x) else 0.0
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
            "clipped_ratio": round(clipped_ratio, 5),
            "snr_db": None,
            "quality_note": "",
            "spectral": None,
            "spectral_note": "",
        }

    # Frame RMS energy (25 ms frame, 10 ms hop) — same principle as Assignment 2 VAD
    frame_len = int(0.025 * sr)
    hop_len = int(0.010 * sr)
    rms = librosa.feature.rms(y=x, frame_length=frame_len, hop_length=hop_len)[0]
    # Robust reference level: a high percentile of frame energy. A single loud
    # transient (door slam, click, cough) no longer sets the silence floor and
    # makes quiet speech fall below the threshold.
    audible = rms[rms > 1e-6]
    reference = float(np.percentile(audible, 95)) if len(audible) else 0.0
    hop_s = hop_len / sr
    active_mask = _refine_speech_mask(rms > max(1e-6, reference * 10 ** (-30 / 20)), hop_s)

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
            "clipped_ratio": round(clipped_ratio, 5),
            "snr_db": None,
            "quality_note": "",
            "spectral": None,
            "spectral_note": "",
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

    speech_s = min(duration_s, float(np.sum(active_mask) * hop_len / sr))
    pause_s = max(0.0, duration_s - speech_s)
    speech_ratio = speech_s / duration_s if duration_s > 0 else 0.0

    # Recording quality: clipping fraction and a speech-vs-silence power ratio.
    if np.any(active_mask) and np.any(~active_mask):
        speech_rms = float(np.sqrt(np.mean(rms[active_mask] ** 2)))
        quiet_rms = rms[~active_mask]
        # Isolated peaks need not represent the background noise.
        quiet_ceiling = np.percentile(quiet_rms, 95)
        noise_rms = float(np.sqrt(np.mean(np.minimum(quiet_rms, quiet_ceiling) ** 2)))
        snr_db = round(float(20.0 * np.log10(speech_rms / max(noise_rms, 1 / 32768))), 1)
    else:
        snr_db = None

    if clipped_ratio >= 0.001:
        quality_note = f"检测到削波（约 {clipped_ratio * 100:.1f}% 样本接近满幅），建议录音时把音量调低一点。"
    elif snr_db is not None and snr_db < 15.0:
        quality_note = f"背景噪声相对明显（语音/静音功率比约 {snr_db} dB），建议换安静环境或靠近麦克风。"
    elif snr_db is not None:
        quality_note = f"录音质量尚可（语音/静音功率比约 {snr_db} dB）。"
    else:
        quality_note = ""

    # F0 pitch contour (YIN, inspired by Assignment 3 Q2)
    try:
        f0 = librosa.yin(x, fmin=65, fmax=400, sr=sr, frame_length=2048, hop_length=hop_len)
        # Filter unvoiced / out-of-range frames by energy + plausible pitch bounds
        min_len = min(len(f0), len(active_mask))
        valid_f0 = f0[:min_len][active_mask[:min_len]]
        valid_f0 = valid_f0[(valid_f0 > 70) & (valid_f0 < 380)]
        voiced_ratio = float(len(valid_f0) / max(1, min_len))
        if len(valid_f0) >= 8:
            f0_mean = float(np.mean(valid_f0))
            f0_std = float(np.std(valid_f0))
            median = float(np.median(valid_f0))
            semitones = 12.0 * np.log2(valid_f0 / median) if median > 0 else None
            f0_semitone_std = float(np.std(semitones)) if semitones is not None else None
            if semitones is not None:
                low_st, high_st = np.percentile(semitones, [10, 90])
                f0_semitone_range = float(high_st - low_st)
            else:
                f0_semitone_range = None
        else:
            f0_mean, f0_std, f0_semitone_std, f0_semitone_range = None, None, None, None
    except Exception:
        f0_mean, f0_std, f0_semitone_std, f0_semitone_range, voiced_ratio = None, None, None, None, 0.0

    if f0_semitone_range is None and f0_semitone_std is not None:
        f0_semitone_range = 2.563 * f0_semitone_std
    if f0_semitone_range is None:
        tone_note = "Insufficient voiced frames for a relative pitch estimate."
    elif f0_semitone_range < FLAT_SEMITONE_RANGE:
        tone_note = (
            f"The middle 80% of pitch spans {f0_semitone_range:.1f} semitones, "
            f"narrower than half an octave ({FLAT_SEMITONE_RANGE:.0f}). "
            "That does not show whether stress landed on the right words. "
            "Do not call the delivery natural conversation or say the stress stands out."
        )
    elif f0_semitone_range > 12.0:
        tone_note = (
            f"Pitch span is wide ({f0_semitone_range:.1f} semitones across the middle 80%). "
            "Width alone does not prove the stress is on the right words."
        )
    else:
        tone_note = (
            f"The middle 80% of pitch spans {f0_semitone_range:.1f} semitones. "
            "This is not a stress-placement score."
        )

    # Spectral descriptors (MFCC + timbre) over speech frames. These are
    # descriptive evidence for the Audio-LLM prompt, not a quality verdict.
    spectral = _describe_speech_spectrum(x, sr, hop_len, active_mask)

    if spectral and spectral.get("centroid_hz") is not None:
        spectral_note = (
            f"客观谱形：频谱重心 {spectral['centroid_hz']:.0f} Hz、带宽 {spectral['bandwidth_hz']:.0f} Hz、"
            f"平坦度 {spectral['flatness']:.3f}、过零率 {spectral['zcr']:.3f}（描述频谱形状，不直接代表好坏）。"
        )
    else:
        spectral_note = ""

    long_pauses = [p for p in pauses if p["duration_s"] >= 1.2]
    return {
        "duration_s": round(duration_s, 2),
        "speech_s": round(speech_s, 2),
        "pause_s": round(pause_s, 2),
        "speech_ratio": round(speech_ratio, 3),
        "speech_start_s": round(max(0.0, first_sp * hop_s - 0.05), 2),
        "speech_end_s": round(min(duration_s, last_sp * hop_s + 0.05), 2),
        "pauses": pauses,
        "long_pause_count": len(long_pauses),
        "f0_mean_hz": round(f0_mean, 1) if f0_mean is not None else None,
        "f0_std_hz": round(f0_std, 1) if f0_std is not None else None,
        "f0_semitone_std": round(f0_semitone_std, 2) if f0_semitone_std is not None else None,
        "f0_semitone_range": round(f0_semitone_range, 2) if f0_semitone_range is not None else None,
        "voiced_ratio": round(voiced_ratio, 3),
        "tone_note": tone_note,
        "clipped_ratio": round(clipped_ratio, 5),
        "snr_db": snr_db,
        "quality_note": quality_note,
        "spectral": spectral,
        "spectral_note": spectral_note,
    }
