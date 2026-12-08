"""Ablation & Cross-Provider API Benchmark for PresentaCoach (Issue #5 + Lecture 6 Slide 48/51).

Compares on every clip in `samples/` and `samples/ablation/`:
1) ASR step (like-for-like dedicated recognizers):
   - `qwen3-asr-flash` vs `qwen3-omni-flash` transcription
   - Cross-provider dedicated ASR `glm-asr-2512` (NOT the chat model `glm-4-voice`)
2) Coaching step:
   - Text-Only Baseline (`qwen-plus`, transcript only — mimics standard ASR -> Text-LLM -> TTS)
   - Raw Audio-LLM (`qwen3-omni-flash` without local VAD/F0/WPM metrics)
   - Full PresentaCoach (`qwen3-omni-flash` + local VAD/F0/WPM + VAD timestamp alignment + anti-accent-bias)
   - Cross-provider OpenRouter Audio-LLMs (when `OPENROUTER_API_KEY` has credits & non-HK/CN IP)
   - Task-mismatch control: `glm-4-voice` (speech-to-speech chat, not analysis)
3) TTS step: `qwen3-tts-flash` synthesis latency & output cache behavior

Outputs JSON to `app/cache/results/ablation_report.json`.
"""
import base64
import io
import json
import os
import sys
import time
import wave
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
from config import RESULTS_DIR, SAMPLES_DIR, get_api_key, get_model_names, load_env_file  # noqa: E402

OPENROUTER_CANDIDATES = [
    "google/gemini-3.8-flash",
    "openai/gpt-audio-mini",
    "mistralai/voxtral-small-24b-2507",
]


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


def _run_openrouter_audio_coach(
    model_id: str,
    wav_path: Path,
    acoustics: dict,
    transcript: str,
    target_minutes: float,
    or_key: str,
) -> dict:
    """Benchmark an OpenRouter Audio-LLM (Gemini 3.8 Flash / GPT-Audio-Mini / Voxtral Small) on the same clip."""
    b64 = base64.b64encode(wav_path.read_bytes()).decode("ascii")
    prompt = (
        "You are PresentaCoach, an English university presentation coach. "
        "Listen directly to the attached audio AND check the transcript + local VAD/WPM cues below.\n"
        "Do NOT penalize non-native English accents (evaluate strictly on intelligibility, stress, pacing, pauses).\n"
        f"Target duration: {target_minutes} min.\n"
        f"Local acoustics: {json.dumps(acoustics, ensure_ascii=False)}\n"
        f"Transcript: {transcript}\n\n"
        "Return ONLY valid JSON with this schema (Simplified Chinese for explanations/critiques):\n"
        '{"scores": {"clarity_score": 0-100, "grammar_score": 0-100, "fluency_score": 0-100, "structure_score": 0-100}, '
        '"pronunciation_flags": [{"word": "word", "issue": "Chinese issue"}], '
        '"delivery_flags": [{"phrase": "phrase", "issue": "Chinese delivery/pause/stress issue"}], '
        '"critique_delivery": "一段话锐评：上台表现、语速、停顿与重音"}'
    )
    headers = {
        "Authorization": f"Bearer {or_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/fanrui1103/AIE1903-G3-PresentaCoach",
        "X-Title": "PresentaCoach-Ablation",
    }
    body = {
        "model": model_id,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "input_audio", "input_audio": {"data": b64, "format": "wav"}},
                    {"type": "text", "text": prompt},
                ],
            }
        ],
        "temperature": 0.2,
    }
    t0 = time.time()
    try:
        r = requests.post("https://openrouter.ai/api/v1/chat/completions", headers=headers, json=body, timeout=120)
        ms = int((time.time() - t0) * 1000)
        if not r.ok:
            return {"ok": False, "model": model_id, "status": r.status_code, "elapsed_ms": ms, "error": r.text[:240]}
        content = r.json()["choices"][0]["message"]["content"]
        if isinstance(content, list):
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        parsed = _extract_json_block(content)
        return {
            "ok": True,
            "model": model_id,
            "elapsed_ms": ms,
            "scores": parsed.get("scores"),
            "pronunciation_flags_count": len(parsed.get("pronunciation_flags", [])),
            "pronunciation_words": [x.get("word") for x in parsed.get("pronunciation_flags", []) if isinstance(x, dict)],
            "delivery_flags_count": len(parsed.get("delivery_flags", [])),
            "critique_delivery": parsed.get("critique_delivery", ""),
        }
    except Exception as exc:
        return {"ok": False, "model": model_id, "elapsed_ms": int((time.time() - t0) * 1000), "error": str(exc)[:240]}


def _slice_wav_bytes(wav_path: Path, max_s: float | None = 28.0) -> tuple[bytes, float]:
    """Return WAV bytes truncated to max_s (None = full file) plus actual duration."""
    with wave.open(str(wav_path), "rb") as reader:
        sr = reader.getframerate()
        n = reader.getnframes() if max_s is None else min(reader.getnframes(), int(sr * max_s))
        frames = reader.readframes(n)
        nch, sw = reader.getnchannels(), reader.getsampwidth()
        dur = n / float(sr)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as writer:
        writer.setnchannels(nch)
        writer.setsampwidth(sw)
        writer.setframerate(sr)
        writer.writeframes(frames)
    return buf.getvalue(), dur


def _run_zhipu_asr(wav_path: Path, zhipu_key: str, model: str = "glm-asr-2512", max_s: float | None = 28.0) -> dict:
    """Fair dedicated-ASR counterpart: GLM-ASR-2512 via /audio/transcriptions."""
    wav_bytes, dur = _slice_wav_bytes(wav_path, max_s)
    t0 = time.time()
    try:
        r = requests.post(
            "https://open.bigmodel.cn/api/paas/v4/audio/transcriptions",
            headers={"Authorization": f"Bearer {zhipu_key}"},
            files={"file": ("clip.wav", wav_bytes, "audio/wav")},
            data={"model": model, "stream": "false"},
            timeout=90,
        )
        ms = int((time.time() - t0) * 1000)
        text = ""
        if r.ok:
            js = r.json()
            text = js.get("text") or ""
            if not text:
                choices = js.get("choices") or []
                if choices:
                    text = str(choices[0].get("message", {}).get("content") or "")
        else:
            text = r.text[:240]
        return {
            "ok": r.ok,
            "status": r.status_code,
            "model": model,
            "sent_duration_s": round(dur, 2),
            "elapsed_ms": ms,
            "word_count": len(text.split()) if r.ok else 0,
            "text": text[:400],
        }
    except Exception as exc:
        return {
            "ok": False,
            "model": model,
            "sent_duration_s": round(dur, 2),
            "elapsed_ms": int((time.time() - t0) * 1000),
            "error": str(exc)[:240],
        }


def _run_zhipu_glm4_voice(wav_path: Path, zhipu_key: str) -> dict:
    """Task-mismatch control: GLM-4-Voice is speech-to-speech chat, not an analysis Audio-LLM."""
    b64 = base64.b64encode(wav_path.read_bytes()).decode("ascii")
    headers = {"Authorization": f"Bearer {zhipu_key}", "Content-Type": "application/json"}
    body = {
        "model": "glm-4-voice",
        "messages": [
            {
                "role": "system",
                "content": (
                    "你是一个严格的英文演讲教练。用户发来一段试讲录音，绝对不要顺着录音的话题聊天或续写，"
                    "只能用中文输出JSON格式点评语速、停顿、发音问题：{\"clarity_score\": 0-100, \"critique_delivery\": \"...\"}"
                ),
            },
            {
                "role": "user",
                "content": [
                    {"type": "input_audio", "input_audio": {"data": b64, "format": "wav"}},
                    {"type": "text", "text": "请点评这段英文试讲的演讲表现，不要聊天。"},
                ],
            },
        ],
        "stream": False,
    }
    t0 = time.time()
    try:
        r = requests.post("https://open.bigmodel.cn/api/paas/v4/chat/completions", headers=headers, json=body, timeout=60)
        ms = int((time.time() - t0) * 1000)
        if not r.ok:
            return {"ok": False, "model": "glm-4-voice", "status": r.status_code, "elapsed_ms": ms, "error": r.text[:240]}
        raw_content = str(r.json()["choices"][0]["message"].get("content") or "")
        json_ok = False
        parsed_scores = None
        try:
            parsed = _extract_json_block(raw_content)
            json_ok = True
            parsed_scores = parsed.get("clarity_score") or parsed.get("scores")
        except Exception:
            pass
        return {
            "ok": True,
            "model": "glm-4-voice",
            "elapsed_ms": ms,
            "json_compliant": json_ok,
            "parsed_scores": parsed_scores,
            "raw_reply_preview": raw_content[:260],
        }
    except Exception as exc:
        return {"ok": False, "model": "glm-4-voice", "elapsed_ms": int((time.time() - t0) * 1000), "error": str(exc)[:240]}


def run_benchmark(include_openrouter: bool = True, include_zhipu: bool = True) -> dict:
    load_env_file()
    api_key = get_api_key()
    if not api_key:
        raise RuntimeError("DASHSCOPE_API_KEY is required in .env to run live ablation benchmark.")
    or_key = os.environ.get("OPENROUTER_API_KEY", "").strip() if include_openrouter else ""
    zhipu_key = os.environ.get("ZHIPU_API_KEY", "").strip() if include_zhipu else ""
    models = get_model_names()

    clips = []
    extra_dir = SAMPLES_DIR / "ablation"
    if extra_dir.is_dir():
        clips.extend(sorted(extra_dir.glob("*.wav")))
    for p in (SAMPLES_DIR / "rehearsal_demo_procrastination.wav", SAMPLES_DIR / "librispeech_eng_6930-75918-0000.wav"):
        if p.is_file():
            clips.append(p)

    report = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "models": models,
        "openrouter_enabled": bool(or_key),
        "openrouter_candidates": OPENROUTER_CANDIDATES if or_key else [],
        "zhipu_enabled": bool(zhipu_key),
        "clips": [],
    }

    for wav_path in clips:
        print(f"\n=== Benchmarking: {wav_path.name} ===", flush=True)
        ac = analyze_acoustics(wav_path)

        asr_ded = _bench_dedicated_asr(wav_path, api_key, models)
        asr_omni = _bench_omni_asr(wav_path, api_key, models)
        transcript = asr_ded.get("text") or asr_omni.get("text") or ""
        ac["word_count"] = len(transcript.split())
        ac["actual_wpm"] = round(ac["word_count"] / (ac["duration_s"] / 60.0), 1) if ac["duration_s"] > 0 else 0.0

        step1 = step1_transcribe_and_check(wav_path, ac, "", 3.0, "")
        seg_end = max((float(s.get("end_s", 0)) for s in step1.get("segments", [])), default=0.0)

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

        or_results = {}
        if or_key:
            for mid in OPENROUTER_CANDIDATES:
                or_res = _run_openrouter_audio_coach(mid, wav_path, ac, transcript, 3.0, or_key)
                or_results[mid] = or_res
                status_str = f"scores={or_res.get('scores')} pron={or_res.get('pronunciation_words')} ({or_res.get('elapsed_ms')}ms)" if or_res.get("ok") else f"FAILED {or_res.get('status', '')}: {or_res.get('error', '')[:90]}"
                print(f"  OpenRouter [{mid}]: {status_str}", flush=True)

        zhipu_asr_slice = zhipu_asr_full = zhipu_chat = None
        if zhipu_key:
            zhipu_asr_slice = _run_zhipu_asr(wav_path, zhipu_key, "glm-asr-2512", 28.0)
            print(
                f"  Zhipu ASR [glm-asr-2512 28s]: ok={zhipu_asr_slice.get('ok')} ({zhipu_asr_slice.get('elapsed_ms')}ms) {str(zhipu_asr_slice.get('text', ''))[:70]}",
                flush=True,
            )
            if ac["duration_s"] > 30:
                zhipu_asr_full = _run_zhipu_asr(wav_path, zhipu_key, "glm-asr-2512", None)
                print(
                    f"  Zhipu ASR [glm-asr-2512 FULL {ac['duration_s']:.1f}s]: status={zhipu_asr_full.get('status')} {str(zhipu_asr_full.get('text', ''))[:80]}",
                    flush=True,
                )
            zhipu_chat = _run_zhipu_glm4_voice(wav_path, zhipu_key)
            print(
                f"  Zhipu chat-control [glm-4-voice]: json_ok={zhipu_chat.get('json_compliant')} ({zhipu_chat.get('elapsed_ms')}ms)",
                flush=True,
            )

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
                "zhipu_glm_asr_2512_28s": zhipu_asr_slice,
                "zhipu_glm_asr_2512_full": zhipu_asr_full,
            },
            "step1_aligned_end_s": seg_end,
            "coaching_ablation": {
                "text_only_qwen_plus": text_base,
                "raw_audio_llm_no_vad": omni_raw,
                "full_presentacoach": {
                    "elapsed_ms": full_coach.get("elapsed_ms"),
                    "scores": full_coach.get("scores"),
                    "pronunciation_words": [x.get("word") for x in full_coach.get("pronunciation_flags", []) if isinstance(x, dict)],
                    "delivery_flags_count": len(full_coach.get("delivery_flags", [])),
                    "structure_flags_count": len(full_coach.get("structure_flags", [])),
                    "sections_count": len(full_coach.get("script_sections", [])),
                    "critique_delivery": full_coach.get("critique_delivery"),
                },
                "openrouter_models": or_results,
                "zhipu_glm4_voice_task_mismatch_control": zhipu_chat,
            },
            "tts_probe": {"ms": tts_ms, "ok": tts_res.get("ok"), "cached": tts_res.get("cached", False)},
        }
        report["clips"].append(entry)
        print(
            f"  ASR: qwen3-asr={asr_ded.get('elapsed_ms')}ms ({asr_ded.get('word_count')}w) vs omni={asr_omni.get('elapsed_ms')}ms ({asr_omni.get('word_count')}w)\n"
            f"  Real dur={ac['duration_s']}s, WPM={ac['actual_wpm']}, LongPauses={ac['long_pause_count']} | RawOmni est dur={omni_raw.get('estimated_duration_s')}s, est WPM={omni_raw.get('estimated_wpm')}\n"
            f"  Text-only={text_base.get('scores')} ({text_base.get('elapsed_ms')}ms) vs Full={full_coach.get('scores')} ({full_coach.get('elapsed_ms')}ms)",
            flush=True,
        )

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = RESULTS_DIR / "ablation_report.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved full benchmark to: {out_path}")
    return report


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--openrouter", action="store_true", help="Also benchmark OpenRouter models if OPENROUTER_API_KEY has credits.")
    args = ap.parse_args()
    run_benchmark(include_openrouter=args.openrouter)
