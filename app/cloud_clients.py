"""Cloud API clients for Aliyun DashScope (ASR, Audio-LLM, TTS) + offline demo fallback."""
import base64
import hashlib
import json
import re
import time
from pathlib import Path

import requests

from config import RESULTS_DIR, TTS_CACHE_DIR, get_api_key, get_model_names


def _encode_wav_b64(wav_path: Path) -> str:
    return base64.b64encode(wav_path.read_bytes()).decode("ascii")


def _extract_json_block(text: str) -> dict:
    cleaned = text.strip()
    m = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if m:
        cleaned = m.group(1).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        # Fallback: find outermost braces
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            return json.loads(cleaned[start : end + 1])
        raise


def _save_api_log(tag: str, model: str, summary: dict, response_obj: dict) -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    log_path = RESULTS_DIR / f"{ts}_{tag}.json"
    payload = {
        "timestamp": ts,
        "tag": tag,
        "model": model,
        "input_summary": summary,
        "response": response_obj,
    }
    log_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def step1_transcribe_and_check(
    wav_path: Path,
    acoustics: dict,
    topic: str,
    target_minutes: float,
    keywords: str,
    ppt_outline: str = "",
) -> dict:
    """
    Step 1: Transcribe practice audio and identify 0-3 low-confidence / ambiguous
    sentences for human-in-the-loop confirmation before full analysis.
    """
    api_key = get_api_key()
    models = get_model_names()

    if not api_key:
        # Local demo fallback when no API key is configured yet.
        dur = acoustics.get("duration_s", 0.0)
        return {
            "mode": "local_demo_no_key",
            "model_used": "offline-demo (configure .env DASHSCOPE_API_KEY for live cloud ASR)",
            "raw_transcript": (
                "Hello everyone, today I want to talk about our smart speech project. "
                "Uh, first we build a local server and use a very big mold to check the audio. "
                "Then we compare different results and show why our design works."
            ),
            "segments": [
                {
                    "id": 0,
                    "start_s": 0.0,
                    "end_s": round(min(dur, max(1.5, dur * 0.35)), 2),
                    "text": "Hello everyone, today I want to talk about our smart speech project.",
                    "uncertain": False,
                    "candidates": [],
                    "reason": "",
                },
                {
                    "id": 1,
                    "start_s": round(min(dur, max(1.5, dur * 0.35)), 2),
                    "end_s": round(min(dur, max(3.0, dur * 0.72)), 2),
                    "text": "Uh, first we build a local server and use a very big mold to check the audio.",
                    "uncertain": True,
                    "candidates": [
                        "First, we build a local server and use a large model to analyze the audio.",
                        "First, we build a local server and use a large mode to check the audio.",
                    ],
                    "reason": "“mold”疑似因尾音/连读导致识别偏差（结合语境推测为 model）。",
                },
                {
                    "id": 2,
                    "start_s": round(min(dur, max(3.0, dur * 0.72)), 2),
                    "end_s": round(dur, 2),
                    "text": "Then we compare different results and show why our design works.",
                    "uncertain": False,
                    "candidates": [],
                    "reason": "",
                },
            ],
        }

    # Live DashScope Step 1A: dedicated ASR call (audio-only user message required by qwen3-asr-flash)
    audio_b64 = _encode_wav_b64(wav_path)
    asr_model = models["asr"]
    omni_model = models["audio_llm"]
    url = models["base_url"].rstrip("/") + "/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    t0 = time.time()
    asr_body = {
        "model": asr_model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_audio",
                        "input_audio": {
                            "data": f"data:audio/wav;base64,{audio_b64}",
                            "format": "wav",
                        },
                    }
                ],
            }
        ],
    }
    resp_asr = requests.post(url, headers=headers, json=asr_body, timeout=60)
    if not resp_asr.ok:
        raise RuntimeError(f"ASR API error {resp_asr.status_code}: {resp_asr.text[:400]}")

    asr_msg = resp_asr.json()["choices"][0]["message"]
    verbatim_text = asr_msg.get("content", "")
    if isinstance(verbatim_text, list):
        verbatim_text = "".join(part.get("text", "") for part in verbatim_text if isinstance(part, dict))
    audio_annotations = asr_msg.get("annotations", [])

    # Live DashScope Step 1B: use Audio-LLM to align sentences & flag 0-3 uncertain parts
    check_prompt = (
        "You are assisting a presentation rehearsal coach.\n"
        f"Presentation topic: {topic or 'Auto-detect from speech'}\n"
        f"Expected duration: {target_minutes} min | Optional keywords: {keywords or 'None'}\n"
        f"Extracted PPT slide outline:\n{ppt_outline or 'None'}\n\n"
        f"Measured audio duration: {acoustics.get('duration_s')} s\n"
        f"Verbatim ASR transcript: {verbatim_text}\n\n"
        "Tasks:\n"
        "1. Split the verbatim transcript into 1 to 8 natural sentence segments with approximate start_s and end_s timestamps within [0, duration].\n"
        "2. Listen to the audio and check against the transcript and keywords. Flag at most 1 to 3 segments (uncertain: true) ONLY if a word sounds unclear, ambiguous, or possibly misheard; if everything is crystal clear, keep all segments uncertain: false.\n"
        "3. For any uncertain segment, provide 2 plausible intended English interpretations in `candidates` and a short Chinese `reason`.\n\n"
        "Return ONLY valid JSON:\n"
        "{\n"
        '  "segments": [\n'
        '    {"id": 0, "start_s": 0.0, "end_s": 3.5, "text": "...", "uncertain": false, "candidates": [], "reason": ""}\n'
        "  ]\n"
        "}"
    )
    omni_body = {
        "model": omni_model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_audio",
                        "input_audio": {
                            "data": f"data:audio/wav;base64,{audio_b64}",
                            "format": "wav",
                        },
                    },
                    {"type": "text", "text": check_prompt},
                ],
            }
        ],
        "temperature": 0.1,
    }
    resp_check = requests.post(url, headers=headers, json=omni_body, timeout=90)
    elapsed_ms = int((time.time() - t0) * 1000)
    if not resp_check.ok:
        raise RuntimeError(f"Step1 check API error {resp_check.status_code}: {resp_check.text[:400]}")

    check_content = resp_check.json()["choices"][0]["message"]["content"]
    if isinstance(check_content, list):
        check_content = "".join(part.get("text", "") for part in check_content if isinstance(part, dict))
    parsed = _extract_json_block(check_content)
    result = {
        "mode": "live_cloud_api",
        "model_used": f"{asr_model} + {omni_model}",
        "elapsed_ms": elapsed_ms,
        "raw_transcript": verbatim_text.strip(),
        "audio_info": audio_annotations,
        "segments": parsed.get("segments", []),
    }
    _save_api_log(
        "step1_asr",
        f"{asr_model}+{omni_model}",
        {"wav": wav_path.name, "duration_s": acoustics.get("duration_s"), "topic": topic},
        result,
    )
    return result


def step2_analyze_with_audio_llm(
    wav_path: Path,
    acoustics: dict,
    raw_transcript: str,
    confirmed_transcript: str,
    user_corrections: list[dict],
    topic: str,
    audience: str,
    target_minutes: float,
    style_goal: str,
    keywords: str,
    target_speed: str = "自然适中 (130-160 词/分)",
    ppt_outline: str = "",
) -> dict:
    """
    Step 2: Send original audio + confirmed transcript + local VAD/F0 metrics to
    Audio-LLM (Qwen3-Omni-Flash) for joint delivery, pronunciation, grammar, and logic coaching.
    """
    api_key = get_api_key()
    models = get_model_names()

    if not api_key:
        dur = acoustics.get("duration_s", 0.0)
        return {
            "mode": "local_demo_no_key",
            "model_used": "offline-demo (configure .env DASHSCOPE_API_KEY for Qwen3-Omni-Flash)",
            "scores": {
                "clarity_score": 78,
                "grammar_score": 82,
                "fluency_score": 75,
                "structure_score": 74,
            },
            "summary": {
                "top_two_priorities": [
                    "修正核心技术词汇发音清晰度（如演示中的模型/专业名词尾音吞音）。",
                    "压缩开场背景铺垫篇幅，把更多时间留给核心方法与实测结果对比。",
                ],
                "overall_note": "当前运行在本地离线演示模式：停顿、语速与 F0 音高均为真实声学测量值；填入 DASHSCOPE_API_KEY 后将由 Qwen3-Omni-Flash 直接听音返回真实批注。",
            },
            "polished_script": (
                "Hello everyone, today I'd like to present our speech coaching system. "
                "First, we run a lightweight local server and use a large audio-language model to analyze your rehearsal recording. "
                "Then, we compare text-only feedback with audio-aware coaching to demonstrate why acoustic cues matter."
            ),
            "pronunciation_flags": [
                {
                    "word": "model",
                    "start_s": round(min(dur, max(0.4, dur * 0.48)), 2),
                    "end_s": round(min(dur, max(1.0, dur * 0.62)), 2),
                    "issue": "元音开口偏小且尾音模糊，容易被听成 mold / mode。",
                    "tip": "重音放在第一音节 /ˈmɒd.əl/，结尾 /l/ 舌尖轻抵上齿龈。",
                },
                {
                    "word": "demonstrate",
                    "start_s": round(min(dur, max(0.8, dur * 0.72)), 2),
                    "end_s": round(min(dur, max(1.4, dur * 0.86)), 2),
                    "issue": "连读较快导致第二音节吞音。",
                    "tip": "放慢半拍读清 /ˈdem.ən.streɪt/，重音在开头。",
                },
            ],
            "delivery_flags": [
                {
                    "phrase": "First we build a local server / and use a large model / to analyze the audio.",
                    "start_s": 0.0,
                    "end_s": round(min(dur, max(1.2, dur * 0.65)), 2),
                    "issue": "长句中间缺少意群停顿，后半句语速偏快。",
                    "suggested_break": "First, / we build a local server / and use a large model / to analyze the audio.",
                }
            ],
            "grammar_notes": [
                {
                    "original": "first we build a local server and use...",
                    "revised": "First, we built a local server and integrated...",
                    "reason": "汇报已完成的系统实现时，建议统一使用一般过去时或更干练的动词搭配。",
                }
            ],
            "structure_feedback": [
                f"本次录音实测 {dur:.1f} 秒（目标 {target_minutes} 分钟）。当前开场引入占比较高，建议在 20% 时长内切入痛点与方案。",
                "从‘搭建服务’跳到‘对比结果’缺少一句话过渡，建议补一句‘To verify this improvement...’。",
            ],
            "structure_flags": [
                {
                    "phrase": "Then we compare different results",
                    "note": "蓝色结构建议：此处缺少过渡句，建议先说明对比基准（如纯文本 LLM vs Audio-LLM）。",
                }
            ],
            "strength_flags": [
                {
                    "phrase": "Hello everyone, today I want to talk about",
                    "note": "绿色亮点：开场直接点题，语速平稳自然。",
                }
            ],
            "critique_content": "内容主线清晰，但引入部分铺垫偏长，缺少一句承上启下的实验动机过渡；如果能直接点出对比基准，说服力会更强。",
            "critique_delivery": f"声学实测有效语音占比 {int(acoustics.get('speech_ratio', 0)*100)}%，长卡顿 {acoustics.get('long_pause_count', 0)} 处。{acoustics.get('tone_note', '')}",
        }

    audio_b64 = _encode_wav_b64(wav_path)
    omni_model = models["audio_llm"]
    url = models["base_url"].rstrip("/") + "/chat/completions"

    prompt = (
        "You are PresentaCoach, an expert bilingual presentation coach powered by an Audio-LLM.\n"
        "Listen directly to the attached presentation rehearsal audio AND use the verified transcript & local acoustic measurements below.\n\n"
        f"Topic: {topic or 'Auto-detect from speech (user left blank)'}\n"
        f"Audience: {audience or 'Professor & classmates'}\n"
        f"Target duration: {target_minutes} min | Target speaking speed: {target_speed}\n"
        f"Style goal: {style_goal or 'Natural, clear, engaging'}\n"
        f"Optional keywords: {keywords or 'None'}\n"
        f"Extracted PPT slide outline (use slide numbers when commenting on pacing/logic if provided):\n{ppt_outline or 'None'}\n\n"
        f"Local acoustic metrics (measured by librosa/VAD + actual WPM): {json.dumps(acoustics, ensure_ascii=False)}\n"
        f"Original ASR transcript: {raw_transcript}\n"
        f"User-confirmed transcript: {confirmed_transcript}\n"
        f"User manual corrections (strongest hints of mispronounced words): {json.dumps(user_corrections, ensure_ascii=False)}\n\n"
        "Please diagnose BOTH content/logic AND actual spoken audio delivery (tone, stress, pauses, clarity).\n"
        "IMPORTANT: For `word` in pronunciation_flags, `phrase` in delivery_flags/structure_flags/strength_flags, copy an EXACT substring from `User-confirmed transcript` so the frontend can highlight it inline.\n"
        "Return ONLY valid JSON with this exact schema (use Simplified Chinese for explanations & critiques, keep English terms/words in English):\n"
        "{\n"
        '  "scores": {"clarity_score": 0-100, "grammar_score": 0-100, "fluency_score": 0-100, "structure_score": 0-100},\n'
        '  "summary": {"top_two_priorities": ["...", "..."], "overall_note": "..."},\n'
        '  "polished_script": "improved natural English script preserving user intent",\n'
        '  "pronunciation_flags": [\n'
        '    {"word": "exact word from transcript", "start_s": 1.2, "end_s": 1.8, "issue": "Chinese explanation", "tip": "Chinese pronunciation tip"}\n'
        '  ],\n'
        '  "delivery_flags": [\n'
        '    {"phrase": "exact phrase from transcript", "start_s": 0.0, "end_s": 3.0, "issue": "Chinese note on tone/pause", "suggested_break": "use / to mark pauses"}\n'
        '  ],\n'
        '  "structure_flags": [\n'
        '    {"phrase": "exact phrase from transcript", "note": "Chinese content/logic suggestion"}\n'
        '  ],\n'
        '  "strength_flags": [\n'
        '    {"phrase": "exact phrase from transcript", "note": "Chinese praise on strong expression/delivery"}\n'
        '  ],\n'
        '  "grammar_notes": [\n'
        '    {"original": "...", "revised": "...", "reason": "Chinese explanation"}\n'
        '  ],\n'
        '  "structure_feedback": ["Chinese bullet 1", "Chinese bullet 2"],\n'
        '  "critique_content": "一段话锐评：内容与逻辑方面",\n'
        '  "critique_delivery": "一段话锐评：演讲语气、停顿、节奏与发音方面"\n'
        "}"
    )

    body = {
        "model": omni_model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_audio",
                        "input_audio": {
                            "data": f"data:audio/wav;base64,{audio_b64}",
                            "format": "wav",
                        },
                    },
                    {"type": "text", "text": prompt},
                ],
            }
        ],
        "temperature": 0.2,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    t0 = time.time()
    resp = requests.post(url, headers=headers, json=body, timeout=120)
    elapsed_ms = int((time.time() - t0) * 1000)
    if not resp.ok:
        raise RuntimeError(f"Audio-LLM API error {resp.status_code}: {resp.text[:400]}")

    data = resp.json()
    content = data["choices"][0]["message"]["content"]
    if isinstance(content, list):
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    parsed = _extract_json_block(content)
    parsed["mode"] = "live_cloud_api"
    parsed["model_used"] = omni_model
    parsed["elapsed_ms"] = elapsed_ms

    _save_api_log(
        "step2_omni",
        omni_model,
        {"wav": wav_path.name, "topic": topic, "corrections": len(user_corrections)},
        parsed,
    )
    return parsed


def synthesize_tts_clip(text: str, prefix: str = "word") -> dict:
    """
    Generate a standard pronunciation audio clip via DashScope TTS API.
    Caches by text hash so repeated words do not cost extra API credits.
    """
    clean_text = " ".join((text or "").replace("/", " ").split())
    if not clean_text:
        return {"ok": False, "url": "", "note": "empty text"}

    TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.md5(clean_text.encode("utf-8")).hexdigest()[:12]
    out_wav = TTS_CACHE_DIR / f"{prefix}_{digest}.wav"
    out_mp3 = TTS_CACHE_DIR / f"{prefix}_{digest}.mp3"
    if out_wav.is_file():
        return {"ok": True, "url": f"/tts-audio/{out_wav.name}", "cached": True}
    if out_mp3.is_file():
        return {"ok": True, "url": f"/tts-audio/{out_mp3.name}", "cached": True}

    api_key = get_api_key()
    models = get_model_names()
    if not api_key:
        return {
            "ok": False,
            "url": "",
            "note": "未配置 DASHSCOPE_API_KEY，暂使用浏览器英文朗读或配置 Key 后生成云端 TTS",
        }

    # DashScope MultiModalConversation TTS endpoint
    tts_url = "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": models["tts"],
        "input": {"text": clean_text, "voice": "Cherry", "language_type": "English"},
    }
    try:
        resp = requests.post(tts_url, headers=headers, json=payload, timeout=45)
        if not resp.ok:
            return {"ok": False, "url": "", "note": f"TTS HTTP {resp.status_code}: {resp.text[:160]}"}
        j = resp.json()
        audio_url = j.get("output", {}).get("audio", {}).get("url")
        if not audio_url:
            return {"ok": False, "url": "", "note": "TTS response missing audio.url"}
        audio_bytes = requests.get(audio_url, timeout=45).content
        out_wav.write_bytes(audio_bytes)
        return {"ok": True, "url": f"/tts-audio/{out_wav.name}", "cached": False}
    except Exception as exc:
        return {"ok": False, "url": "", "note": str(exc)}
