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
    pad_s: float = 0.05,
) -> np.ndarray:
    """Refine an energy-based VAD mask with the boundary rules taught in class.

    Merge short silent gaps, reject isolated detections, and pad speech
    boundaries slightly so a single click or a short pause does not split a word.
    """
    mask = np.asarray(active_mask, dtype=bool).copy()
    n = len(mask)
    if not n:
        return mask
    min_speech = max(1, int(round(min_speech_s / hop_s)))
    min_gap = max(1, int(round(min_gap_s / hop_s)))
    pad = max(0, int(round(pad_s / hop_s)))

    i = 0
    while i < n:
        value = bool(mask[i])
        j = i + 1
        while j < n and bool(mask[j]) == value:
            j += 1
        length = j - i
        if not value and length < min_gap:
            mask[i:j] = True
        elif value and length < min_speech:
            mask[i:j] = False
        i = j

    out = mask.copy()
    i = 0
    while i < n:
        if mask[i]:
            j = i + 1
            while j < n and mask[j]:
                j += 1
            lo = max(0, i - pad)
            hi = min(n, j + pad)
            out[lo:hi] = True
            i = j
        else:
            i += 1
    return out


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
            "clipped_ratio": 0.0,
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
    reference = float(np.percentile(rms, 95.0)) if len(rms) else 1.0
    if reference <= 1e-8:
        reference = float(np.max(rms)) if len(rms) else 1.0
    rms_db = librosa.amplitude_to_db(rms + 1e-9, ref=reference)
    hop_s = hop_len / sr
    active_mask = _refine_speech_mask(rms_db > -30.0, hop_s)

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
            "clipped_ratio": 0.0,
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

    speech_s = float(np.sum(active_mask) * hop_len / sr)
    pause_s = max(0.0, duration_s - speech_s)
    speech_ratio = speech_s / duration_s if duration_s > 0 else 0.0

    # Recording quality: clipping fraction and a speech-vs-silence power ratio.
    clipped_ratio = float(np.mean(np.abs(x) >= 0.999))
    if np.any(active_mask) and np.any(~active_mask):
        speech_rms = float(np.sqrt(np.mean(rms[active_mask] ** 2)))
        noise_rms = float(np.sqrt(np.mean(rms[~active_mask] ** 2)))
        snr_db = round(float(20.0 * np.log10((speech_rms + 1e-9) / (noise_rms + 1e-9))), 1)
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
        f0 = librosa.yin(x, fmin=65, fmax=400, sr=sr, frame_length=1024, hop_length=hop_len)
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

    # Spectral descriptors (MFCC + timbre) over speech frames. These are
    # descriptive evidence for the Audio-LLM prompt, not a quality verdict.
    try:
        centroid = librosa.feature.spectral_centroid(y=x, sr=sr, n_fft=frame_len, hop_length=hop_len)
        bandwidth = librosa.feature.spectral_bandwidth(y=x, sr=sr, n_fft=frame_len, hop_length=hop_len)
        rolloff = librosa.feature.spectral_rolloff(y=x, sr=sr, n_fft=frame_len, hop_length=hop_len)
        flatness = librosa.feature.spectral_flatness(y=x, n_fft=frame_len, hop_length=hop_len)
        zcr = librosa.feature.zero_crossing_rate(y=x, frame_length=frame_len, hop_length=hop_len)
        mfcc = librosa.feature.mfcc(y=x, sr=sr, n_mfcc=13, n_fft=frame_len, hop_length=hop_len)

        def _speech_mean(feat):
            length = min(feat.shape[1], len(active_mask))
            cols = feat[:, :length][:, active_mask[:length]]
            return float(np.mean(cols)) if cols.size else None

        centroid_hz = _speech_mean(centroid)
        bandwidth_hz = _speech_mean(bandwidth)
        rolloff_hz = _speech_mean(rolloff)
        flatness_v = _speech_mean(flatness)
        zcr_v = _speech_mean(zcr)
        mfcc_len = min(mfcc.shape[1], len(active_mask))
        mfcc_mean = [
            round(float(v), 2)
            for v in np.mean(mfcc[:, :mfcc_len][:, active_mask[:mfcc_len]], axis=1)
        ]
        spectral = {
            "centroid_hz": round(centroid_hz, 1) if centroid_hz is not None else None,
            "bandwidth_hz": round(bandwidth_hz, 1) if bandwidth_hz is not None else None,
            "rolloff_hz": round(rolloff_hz, 1) if rolloff_hz is not None else None,
            "flatness": round(flatness_v, 4) if flatness_v is not None else None,
            "zcr": round(zcr_v, 4) if zcr_v is not None else None,
            "mfcc_mean": mfcc_mean,
        }
    except Exception:
        spectral = None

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
        "speech_start_s": round(first_sp * hop_len / sr, 2),
        "speech_end_s": round(last_sp * hop_len / sr, 2),
        "pauses": pauses,
        "long_pause_count": len(long_pauses),
        "f0_mean_hz": round(f0_mean, 1) if f0_mean is not None else None,
        "f0_std_hz": round(f0_std, 1) if f0_std is not None else None,
        "voiced_ratio": round(voiced_ratio, 3),
        "tone_note": tone_note,
        "clipped_ratio": round(clipped_ratio, 5),
        "snr_db": snr_db,
        "quality_note": quality_note,
        "spectral": spectral,
        "spectral_note": spectral_note,
    }
