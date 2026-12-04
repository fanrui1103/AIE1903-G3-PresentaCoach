"""Ablation & API-selection benchmark for PresentaCoach (Issue #5 + Lecture 6 Slide 48/51).

Compares:
1) ASR step: `qwen3-asr-flash` (dedicated ASR) vs `qwen3-omni-flash` (general audio LLM transcription)
2) Coaching step:
   - Text-Only Baseline (`qwen-plus`, transcript only — mimics standard ASR -> Text-LLM -> TTS)
   - Raw Audio-LLM (`qwen3-omni-flash` without local VAD/F0/WPM metrics)
   - Full PresentaCoach (`qwen3-omni-flash` + local VAD/F0/WPM + VAD timestamp alignment + anti-accent-bias)
3) TTS step: `qwen3-tts-flash` synthesis latency & output size

Outputs JSON to `app/cache/results/ablation_report.json` and prints a summary table.
"""
import base64
import json
import sys
import time
from pathlib import Path

import requests

APP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR))

from acoustic_metrics import analyze_acoustics  # noqa: E402
from cloud_clients import (  # noqa: E402
    _extract_json_block,
    step1_transcribe_and_check,
    step2_analyze_with_audio_llm,
    synthesize_tts_clip,
)
from config import RESULTS_DIR, SAMPLES_DIR, get_api_key, get_model_names  # noqa: E402


def _bench_omni_asr(wav_path: Path, api_key: str, models: dict) -> dict:
    url = models["base_url"].rstrip("/") + "/chat/completions"
    b64 = base64.b64encode(wav_path.read_bytes()).decode("ascii")
    body = {
        "model": models["audio_llm"],
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "input_audio", "input_audio": {"data": f"data:audio/wav;base64,{b64}", "format": "wav"}},
                    {"type": "text", "text": "Transcribe the speech verbatim in English. Output only the transcript text."},
                ],
            }
        ],
        "temperature": 0.0,
    }
    t0 = time.time()
    r = requests.post(url, headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}, json=body, timeout=90)
    ms = int((time.time() - t0) * 1000)
    if not r.ok:
        return {"ok": False, "elapsed_ms": ms, "error": r.text[:200]}
    txt = r.json()["choices"][0]["message"]["content"]
    if isinstance(txt, list):
        txt = "".join(p.get("text", "") for p in txt if isinstance(p, dict))
    return {"ok": True, "elapsed_ms": ms, "word_count": len(txt.split()), "text": txt.strip()}


def _bench_dedicated_asr(wav_path: Path, api_key: str, models: dict) -> dict:
    url = models["base_url"].rstrip("/") + "/chat/completions"
    b64 = base64.b64encode(wav_path.read_bytes()).decode("ascii")
    body = {
        "model": models["asr"],
        "messages": [{"role": "user", "content": [{"type": "input_audio", "input_audio": {"data": f"data:audio/wav;base64,{b64}", "format": "wav"}}]}],
    }
    t0 = time.time()
    r = requests.post(url, headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}, json=body, timeout=90)
    ms = int((time.time() - t0) * 1000)
    if not r.ok:
        return {"ok": False, "elapsed_ms": ms, "error": r.text[:200]}
    txt = r.json()["choices"][0]["message"]["content"]
    if isinstance(txt, list):
        txt = "".join(p.get("text", "") for p in txt if isinstance(p, dict))
    return {"ok": True, "elapsed_ms": ms, "word_count": len(txt.split()), "text": txt.strip()}


def _run_text_only_baseline(transcript: str, target_minutes: float, api_key: str, models: dict, text_model: str = "qwen-plus") -> dict:
    url = models["base_url"].rstrip("/") + "/chat/completions"
    prompt = (
        "You are a presentation coach, but you ONLY have the text transcript (no audio, no pause/pitch/WPM metrics).\n"
        f"Target duration: {target_minutes} min.\n"
        f"Transcript: {transcript}\n\n"
        "Return ONLY valid JSON: "
        '{"scores": {"clarity_score": 0-100, "grammar_score": 0-100, "fluency_score": 0-100, "structure_score": 0-100}, '
        '"detected_acoustic_issues": ["list any speaking pace/pause/intonation/pronunciation issues you can verify"], '
        '"critique_delivery": "Chinese critique on spoken delivery"}'
    )
    t0 = time.time()
    r = requests.post(
        url,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"model": text_model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.2, "response_format": {"type": "json_object"}},
        timeout=60,
    )
    ms = int((time.time() - t0) * 1000)
    if not r.ok:
        return {"ok": False, "elapsed_ms": ms, "error": r.text[:200]}
    parsed = _extract_json_block(r.json()["choices"][0]["message"]["content"])
    parsed["elapsed_ms"] = ms
    parsed["model"] = text_model
    return parsed


def _run_omni_no_acoustics(wav_path: Path, transcript: str, target_minutes: float, api_key: str, models: dict) -> dict:
    url = models["base_url"].rstrip("/") + "/chat/completions"
    b64 = base64.b64encode(wav_path.read_bytes()).decode("ascii")
    prompt = (
        "You are a presentation coach. Listen to the audio and read the transcript (you are NOT given local VAD pause timestamps, WPM, or F0 stats).\n"
        f"Target duration: {target_minutes} min.\nTranscript: {transcript}\n\n"
        "Estimate the total duration in seconds, count how many long pauses (>=1.2s) exist, estimate WPM, and give JSON:\n"
        '{"estimated_duration_s": 0.0, "estimated_long_pauses": 0, "estimated_wpm": 0.0, '
        '"scores": {"clarity_score": 0-100, "grammar_score": 0-100, "fluency_score": 0-100, "structure_score": 0-100}, '
        '"critique_delivery": "Chinese critique"}'
    )
    t0 = time.time()
    r = requests.post(
        url,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": models["audio_llm"],
            "messages": [{"role": "user", "content": [{"type": "input_audio", "input_audio": {"data": f"data:audio/wav;base64,{b64}", "format": "wav"}}, {"type": "text", "text": prompt}]}],
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
        },
        timeout=120,
    )
    ms = int((time.time() - t0) * 1000)
    if not r.ok:
        return {"ok": False, "elapsed_ms": ms, "error": r.text[:200]}
    parsed = _extract_json_block(r.json()["choices"][0]["message"]["content"])
    parsed["elapsed_ms"] = ms
    return parsed


def run_benchmark() -> dict:
    api_key = get_api_key()
    if not api_key:
        raise RuntimeError("DASHSCOPE_API_KEY is required in .env to run live ablation benchmark.")
    models = get_model_names()

    clips = [
        p for p in [
            SAMPLES_DIR / "rehearsal_demo_procrastination.wav",
            SAMPLES_DIR / "librispeech_eng_6930-75918-0000.wav",
        ]
        if p.is_file()
    ]
    extra_dir = SAMPLES_DIR / "ablation"
    if extra_dir.is_dir():
        clips.extend(sorted(extra_dir.glob("*.wav")))

    report = {"timestamp": time.strftime("%Y-%m-%d %H:%M:%S"), "models": models, "clips": []}

    for wav_path in clips:
        print(f"\n=== Benchmarking: {wav_path.name} ===", flush=True)
        ac = analyze_acoustics(wav_path)

        # 1. ASR Comparison: dedicated qwen3-asr-flash vs general qwen3-omni-flash
        asr_ded = _bench_dedicated_asr(wav_path, api_key, models)
        asr_omni = _bench_omni_asr(wav_path, api_key, models)
        transcript = asr_ded.get("text") or asr_omni.get("text") or ""
        ac["word_count"] = len(transcript.split())
        ac["actual_wpm"] = round(ac["word_count"] / (ac["duration_s"] / 60.0), 1) if ac["duration_s"] > 0 else 0.0

        # 2. Step 1 timestamp drift check (raw Omni vs VAD-realigned)
        step1 = step1_transcribe_and_check(wav_path, ac, "", 3.0, "")
        seg_end = max((float(s.get("end_s", 0)) for s in step1.get("segments", [])), default=0.0)

        # 3. Coaching ablation: Text-only vs Raw Audio-LLM vs Full PresentaCoach
        text_base = _run_text_only_baseline(transcript, 3.0, api_key, models, text_model="qwen-plus")
        omni_raw = _run_omni_no_acoustics(wav_path, transcript, 3.0, api_key, models)
        full_coach = step2_analyze_with_audio_llm(
            wav_path=wav_path,
            acoustics=ac,
            raw_transcript=transcript,
            confirmed_transcript=transcript,
            user_corrections=[],
            topic="",
            audience="Professor & classmates",
            target_minutes=3.0,
            style_goal="学术汇报：清晰、有逻辑、有重点",
            keywords="",
        )

        # 4. TTS latency check (use a fresh uncached probe phrase per clip)
        t_tts0 = time.time()
        tts_res = synthesize_tts_clip("First, / let us look at the **key** takeaway.", prefix="bench")
        tts_ms = int((time.time() - t_tts0) * 1000)

        entry = {
            "clip": wav_path.name,
            "ground_truth_acoustics": {
                "duration_s": ac["duration_s"],
                "speech_s": ac["speech_s"],
                "speech_ratio": ac["speech_ratio"],
                "actual_wpm": ac["actual_wpm"],
                "long_pause_count": ac["long_pause_count"],
                "f0_mean_hz": ac["f0_mean_hz"],
                "f0_std_hz": ac["f0_std_hz"],
            },
            "asr_comparison": {
                "qwen3_asr_flash": {"ms": asr_ded.get("elapsed_ms"), "words": asr_ded.get("word_count"), "ok": asr_ded.get("ok")},
                "qwen3_omni_flash_asr": {"ms": asr_omni.get("elapsed_ms"), "words": asr_omni.get("word_count"), "ok": asr_omni.get("ok")},
            },
            "step1_aligned_end_s": seg_end,
            "coaching_ablation": {
                "text_only_qwen_plus": text_base,
                "raw_audio_llm_no_vad": omni_raw,
                "full_presentacoach": {
                    "elapsed_ms": full_coach.get("elapsed_ms"),
                    "scores": full_coach.get("scores"),
                    "delivery_flags_count": len(full_coach.get("delivery_flags", [])),
                    "structure_flags_count": len(full_coach.get("structure_flags", [])),
                    "sections_count": len(full_coach.get("script_sections", [])),
                    "critique_delivery": full_coach.get("critique_delivery"),
                },
            },
            "tts_probe": {"ms": tts_ms, "ok": tts_res.get("ok"), "cached": tts_res.get("cached", False)},
        }
        report["clips"].append(entry)
        print(
            f"  ASR: qwen3-asr={asr_ded.get('elapsed_ms')}ms ({asr_ded.get('word_count')}w) vs omni={asr_omni.get('elapsed_ms')}ms ({asr_omni.get('word_count')}w)\n"
            f"  Real dur={ac['duration_s']}s, WPM={ac['actual_wpm']}, LongPauses={ac['long_pause_count']} | RawOmni est dur={omni_raw.get('estimated_duration_s')}s, est WPM={omni_raw.get('estimated_wpm')}, est pauses={omni_raw.get('estimated_long_pauses')}\n"
            f"  Text-only={text_base.get('scores')} ({text_base.get('elapsed_ms')}ms) vs Full={full_coach.get('scores')} ({full_coach.get('elapsed_ms')}ms)",
            flush=True,
        )

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = RESULTS_DIR / "ablation_report.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved full benchmark to: {out_path}")
    return report


if __name__ == "__main__":
    run_benchmark()
