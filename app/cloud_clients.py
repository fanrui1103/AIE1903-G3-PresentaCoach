"""Cloud API clients for Aliyun DashScope (ASR, Audio-LLM, TTS) + offline demo fallback."""
import base64
import hashlib
import io
import json
import logging
import re
import time
from difflib import SequenceMatcher
from math import isclose, isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import requests
import soundfile as sf

from config import MIDTERM_ENG_SAMPLE, RESULTS_DIR, STEP_CACHE_DIR, TTS_CACHE_DIR, get_api_key, get_model_names
from pronunciation_watch import pronunciation_watch
from scoring import (
    RUBRIC_INSTRUCTIONS,
    RUBRIC_VERSION,
    apply_scores,
    delivery_facts_note,
    ground_delivery_critique,
)


STEP_PROMPT_VERSION = "10"
STEP2_PROMPT_VERSION = "19"
logger = logging.getLogger(__name__)


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _step_cache_path(prefix: str, parts: list) -> Path:
    key = json.dumps(parts, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]
    return STEP_CACHE_DIR / f"{prefix}_{digest}.json"


def _step_cache_load(path: Path) -> dict | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if isinstance(payload, dict) and isinstance(payload.get("result"), dict):
        return {**payload["result"], "cached": True, "cached_at": payload.get("saved_at")}
    return None


def _step_cache_store(path: Path, result: dict) -> None:
    temporary_path = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            temporary_path = Path(stream.name)
            json.dump(
                {"saved_at": time.strftime("%Y-%m-%d %H:%M:%S"), "result": result},
                stream,
                ensure_ascii=False,
            )
        temporary_path.replace(path)
    except OSError as exc:
        logger.warning("Could not save step cache: %s", exc)
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError as exc:
                logger.warning("Could not remove temporary cache file: %s", exc)


def _explanation_language(locale: str) -> str:
    return {
        "en": "English",
        "zh-Hant": "Traditional Chinese",
    }.get(locale, "Simplified Chinese")


def _encode_wav_b64(wav_path: Path) -> str:
    return base64.b64encode(wav_path.read_bytes()).decode("ascii")


def _transcribe_audio(audio_b64: str, asr_model: str, url: str, headers: dict, timeout: int = 60) -> tuple[str, list]:
    response = requests.post(
        url,
        headers=headers,
        json={"model": asr_model, "messages": [{"role": "user", "content": [
            {"type": "input_audio", "input_audio": {"data": f"data:audio/wav;base64,{audio_b64}", "format": "wav"}},
        ]}]},
        timeout=timeout,
    )
    if not response.ok:
        raise RuntimeError(f"ASR API error {response.status_code}: {response.text[:400]}")
    message = response.json()["choices"][0]["message"]
    transcript = message.get("content", "")
    if isinstance(transcript, list):
        transcript = "".join(part.get("text", "") for part in transcript if isinstance(part, dict))
    return transcript or "", message.get("annotations", [])


MAX_ASR_CHUNK_SECONDS = 60.0


def _transcribe_audio_chunked(
    wav_path: Path,
    asr_model: str,
    url: str,
    headers: dict,
    duration_s: float,
    max_chunk_s: float = MAX_ASR_CHUNK_SECONDS,
    overlap_s: float = 0.5,
    pauses: list[dict] | None = None,
) -> tuple[str, list]:
    """Transcribe a recording in bounded chunks so long audio is not truncated."""
    if 0 < duration_s < max_chunk_s:
        return _transcribe_audio(_encode_wav_b64(wav_path), asr_model, url, headers)

    transcripts: list[str] = []
    annotations: list = []
    with sf.SoundFile(wav_path) as audio:
        sample_rate = audio.samplerate
        chunk_samples = max(1, int(max_chunk_s * sample_rate))
        if audio.frames <= chunk_samples:
            return _transcribe_audio(_encode_wav_b64(wav_path), asr_model, url, headers)
        overlap_samples = min(chunk_samples - 1, max(0, int(overlap_s * sample_rate)))
        pause_search = min(3 * sample_rate, chunk_samples // 4)
        pause_centers = [
            round((pause["start_s"] + pause["end_s"]) * sample_rate / 2)
            for pause in pauses or []
        ]
        start = 0
        overlaps_previous = False
        previous = ""
        while start < audio.frames:
            limit = min(start + chunk_samples, audio.frames)
            end = limit
            if limit < audio.frames:
                end = max((sample for sample in pause_centers if limit - pause_search <= sample < limit), default=limit)
            audio.seek(start)
            chunk = audio.read(end - start, dtype="float32")
            if chunk.ndim > 1:
                chunk = np.mean(chunk, axis=1)
            buf = io.BytesIO()
            sf.write(buf, chunk, sample_rate, format="WAV")
            text, ann = _transcribe_audio(base64.b64encode(buf.getvalue()).decode("ascii"), asr_model, url, headers)
            current = text.strip()
            unique_text = _drop_asr_overlap(previous, current) if overlaps_previous else current
            if unique_text:
                transcripts.append(unique_text)
            previous = current
            if ann:
                annotations.append({"start_s": start / sample_rate, "end_s": end / sample_rate, "annotations": ann})
            if end == audio.frames:
                break
            overlaps_previous = end == limit and overlap_samples > 0
            start = end - overlap_samples if overlaps_previous else end
    return " ".join(transcripts), annotations


def _drop_asr_overlap(previous: str, following: str) -> str:
    # A half-second overlap can repeat a short phrase. Leave uncertain or single-word matches intact.
    previous_words = previous.split()
    following_words = following.split()
    tail = [re.sub(r"^\W+|\W+$", "", word.casefold()) for word in previous_words[-4:]]
    head = [re.sub(r"^\W+|\W+$", "", word.casefold()) for word in following_words[:4]]
    for size in range(min(len(tail), len(head)), 1, -1):
        if all(head[:size]) and tail[-size:] == head[:size]:
            return " ".join(following_words[size:])
    return following


def transcribe_playback_clip(wav_bytes: bytes) -> str:
    key = get_api_key()
    if not key:
        return ""
    models = get_model_names()
    text, _ = _transcribe_audio(
        base64.b64encode(wav_bytes).decode("ascii"),
        models["asr"],
        models["base_url"].rstrip("/") + "/chat/completions",
        {"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        timeout=15,
    )
    return text


def _clean_json_text(s: str) -> str:
    # Remove trailing commas before } or ]
    s = re.sub(r",(\s*[}\]])", r"\1", s)
    # Repair missing commas between a completed JSON property value and the next "key": line
    s = re.sub(
        r'(["\]\}]|\btrue\b|\bfalse\b|\bnull\b|\d)\s*\r?\n(\s*"[^"\r\n]+"\s*:)',
        r"\1,\n\2",
        s,
    )
    return s


class ModelOutputError(ValueError):
    """The model returned a response that could not be read as a report."""


def _extract_json_block(text: str) -> dict:
    cleaned = text.strip()
    candidates_text = [cleaned]
    for m in re.finditer(r"```(?:json)?\s*([\s\S]*?)```", cleaned):
        candidates_text.insert(0, m.group(1).strip())

    decoder = json.JSONDecoder()
    for raw in candidates_text:
        for attempt in (raw, _clean_json_text(raw)):
            try:
                obj = json.loads(attempt)
                if isinstance(obj, dict):
                    return obj
            except json.JSONDecodeError:
                pass

            # Only scan top-level '{' (jump to end_idx on valid decode; never descend into inner dicts!)
            start = attempt.find("{")
            if start != -1:
                try:
                    obj, end_idx = decoder.raw_decode(attempt, start)
                    if isinstance(obj, dict) and any(
                        k in obj for k in ("scores", "rubric_observations", "segments", "script_sections", "polished_script")
                    ):
                        # Check if there is a second top-level dict AFTER end_idx (e.g. split JSON blocks)
                        tail = attempt[end_idx:].strip()
                        if tail.startswith("{"):
                            try:
                                obj2, _ = decoder.raw_decode(tail, 0)
                                if isinstance(obj2, dict):
                                    obj.update({k: v for k, v in obj2.items() if v})
                            except json.JSONDecodeError:
                                pass
                        return obj
                except json.JSONDecodeError:
                    pass

    # Save raw output for debugging before raising
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    err_file = RESULTS_DIR / f"{time.strftime('%Y%m%d_%H%M%S')}_json_parse_error.txt"
    err_file.write_text(text, encoding="utf-8")
    raise ModelOutputError(f"Model output did not contain valid JSON (raw saved to {err_file.name})")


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


def _segment_bounds(segment: dict, duration: float = float("inf")) -> tuple[float, float] | None:
    try:
        start, end = float(segment.get("start_s")), float(segment.get("end_s"))
    except (TypeError, ValueError):
        return None
    return (start, end) if 0 <= start < end <= duration and isfinite(end) else None


def _realign_segments_to_acoustics(segments: list[dict], acoustics: dict) -> list[dict]:
    """Nudge nearby boundaries into silence without presenting pauses as word alignment."""
    duration = float(acoustics.get("duration_s") or 0)
    if not segments or duration <= 0:
        return segments
    speech_start = float(acoustics.get("speech_start_s") or 0)
    speech_end = float(acoustics.get("speech_end_s") or duration)
    bounds = [_segment_bounds(segment, duration + 0.015) for segment in segments]
    pauses = [span for item in acoustics.get("pauses", []) if (span := _segment_bounds(item, duration))]

    for index in range(1, len(bounds)):
        left, right = bounds[index - 1], bounds[index]
        if left is None or right is None or abs(left[1] - right[0]) > 0.4:
            continue
        boundary = (left[1] + right[0]) / 2
        nearby = [span for span in pauses if span[0] - 0.2 <= boundary <= span[1] + 0.2]
        if len(nearby) == 1:
            start_pause, end_pause = nearby[0]
            if left[0] < start_pause < end_pause < right[1]:
                bounds[index - 1] = (left[0], start_pause)
                bounds[index] = (end_pause, right[1])

    if bounds[0] and 0 <= speech_start < bounds[0][1] and abs(bounds[0][0] - speech_start) <= 0.4:
        bounds[0] = (speech_start, bounds[0][1])
    if bounds[-1] and bounds[-1][0] < speech_end <= duration and abs(bounds[-1][1] - speech_end) <= 0.4:
        bounds[-1] = (bounds[-1][0], speech_end)

    return [
        {**segment, "start_s": round(span[0], 2) if span else None,
         "end_s": round(min(span[1], duration), 2) if span else None, "timing_verified": False}
        for segment, span in zip(segments, bounds)
    ]


_WORD_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")
_FILLER_WORDS = {"ah", "eh", "er", "erm", "hm", "hmm", "mm", "uh", "uhh", "um", "umm"}


def _spoken_words(text: str) -> list[str]:
    return _WORD_RE.findall(str(text or ""))


def _similar_word(left: str, right: str) -> bool:
    """Treat improve/improves as the same spoken restart, not two different words."""
    a, b = left.casefold(), right.casefold()
    if a == b:
        return True
    if min(len(a), len(b)) < 4:
        return False
    longer, shorter = (a, b) if len(a) >= len(b) else (b, a)
    extra = longer[len(shorter):]
    return longer.startswith(shorter) and extra in {"s", "es", "ed", "d", "ing"}


def _blocks_similar(left: list[str], right: list[str]) -> bool:
    return len(left) == len(right) and all(_similar_word(a, b) for a, b in zip(left, right))


def _repeat_span(words: list[str]) -> tuple[int, int, int] | None:
    """Return (start, size, count) for the first consecutive repeated 1–3 word group."""
    n = len(words)
    for size in (3, 2, 1):
        start = 0
        while start + 2 * size <= n:
            block = words[start:start + size]
            count = 1
            cursor = start + size
            while cursor + size <= n and _blocks_similar(words[cursor:cursor + size], block):
                count += 1
                cursor += size
            if count >= 2 and any(word.casefold() not in _FILLER_WORDS for word in block):
                return start, size, count
            start += 1
    return None


def _has_repeated_words(text: str) -> bool:
    return _repeat_span(_spoken_words(text)) is not None


def _apply_keep_mask(text: str, keep: list[bool]) -> str:
    spans = [(m.start(), m.end()) for m in _WORD_RE.finditer(text)]
    if len(spans) != len(keep):
        return text
    parts: list[str] = []
    last = 0
    for i, (start, end) in enumerate(spans):
        if keep[i]:
            parts.append(text[last:end])
            last = end
        else:
            last = end
    parts.append(text[last:])
    out = "".join(parts)
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r"\s+,", ",", out)
    out = re.sub(r",\s*,+", ",", out)
    out = re.sub(r"\s+([.!?])", r"\1", out)
    return out.strip(" ,")


def _collapse_spoken_repeats(text: str) -> str:
    cleaned = str(text or "").strip()
    for _ in range(6):
        words = _spoken_words(cleaned)
        span = _repeat_span(words)
        if not span:
            return cleaned
        start, size, count = span
        keep = [True] * len(words)
        for i in range(start, start + size * (count - 1)):
            keep[i] = False
        nxt = _apply_keep_mask(cleaned, keep)
        if nxt == cleaned:
            return cleaned
        cleaned = nxt
    return cleaned


def _stumble_marks(text: str) -> dict:
    words = _spoken_words(text)
    lowered = [w.casefold() for w in words]
    fillers = [w for w in lowered if w in _FILLER_WORDS]
    span = _repeat_span(words)
    if span:
        start, size, count = span
        heard = " ".join(words[start:start + size * count])
        clean = _collapse_spoken_repeats(text)
        return {
            "repeat": True,
            "repeat_phrase": heard,
            "repeat_fix": clean if _norm_text(clean) != _norm_text(text) else "",
            "repeat_reason": f"卡壳重复了 {count} 次：{heard}",
        }
    if len(fillers) >= 2:
        return {
            "repeat": False,
            "filler": True,
            "repeat_phrase": " ".join(fillers[:3]),
            "repeat_fix": "",
            "repeat_reason": "出现多次犹豫词：" + ", ".join(fillers[:4]),
        }
    return {"repeat": False, "filler": False, "repeat_phrase": "", "repeat_fix": "", "repeat_reason": ""}


def _validated_asr_review(text: str, review: object) -> dict | None:
    """Bind a proposed hearing to one exact, unambiguous part of the original card."""
    if not isinstance(review, dict) or not isinstance(review.get("heard"), str):
        return None
    heard = review["heard"].strip()
    if not _norm_text(heard) or len(heard.split()) > 8:
        return None
    matches = list(re.finditer(r"(?<!\w)" + re.escape(heard) + r"(?!\w)", text, re.IGNORECASE))
    if len(matches) != 1:
        return None

    match = matches[0]
    proposed = review.get("candidate")
    candidate = " ".join(proposed.split()) if isinstance(proposed, str) else ""
    suggestion = ""
    candidate_words = _norm_text(candidate)
    if candidate_words and len(candidate.split()) <= 8 and candidate_words != _norm_text(heard):
        suggestion = text[:match.start()] + candidate + text[match.end():]
    return {
        "heard": match.group(),
        "candidate": candidate if suggestion else "",
        "suggestion": suggestion,
        "reason": str(review.get("reason") or "").strip(),
    }


def _finalize_segment(seg: dict) -> dict:
    """Keep one actually cleaned suggestion; drop copies of the original."""
    item = dict(seg or {})
    text = str(item.get("text") or "").strip()
    item["text"] = text
    review = _validated_asr_review(text, item.pop("asr_review", None))
    if review is not None:
        item["asr_review"] = review
    item.update(_stumble_marks(text))
    local_fix = str(item.get("repeat_fix") or "").strip()
    omni_fix = str(item.get("fix") or "").strip()
    seen: set[str] = set()
    candidates: list[str] = []
    raw_list = list(item.get("candidates") or [])
    if omni_fix:
        raw_list.append(omni_fix)
    if local_fix:
        raw_list.insert(0, local_fix)
    orig_n = _norm_text(text)
    for raw in raw_list:
        if not isinstance(raw, str):
            continue
        cand = raw.strip()
        key = _norm_text(cand)
        if not cand or key == orig_n or key in seen:
            continue
        if item.get("repeat") and _has_repeated_words(cand):
            continue
        seen.add(key)
        candidates.append(cand)
    item["candidates"] = candidates[:1]
    if item["candidates"] and not item.get("repeat_fix"):
        item["repeat_fix"] = item["candidates"][0]
    if item.get("repeat"):
        item["uncertain"] = False
        if item.get("repeat_reason"):
            item["reason"] = item["repeat_reason"]
    return item


def _finalize_asr_result(result: dict) -> dict:
    payload = dict(result or {})
    payload["segments"] = [_finalize_segment(seg) for seg in (payload.get("segments") or []) if isinstance(seg, dict)]
    return payload


def _split_verbatim_sentences(transcript: str) -> list[str]:
    text = " ".join(str(transcript or "").split())
    if not text:
        return []
    parts = re.findall(r".+?(?:[.!?](?=(?:\s|$))|$)", text)
    sentences = [" ".join(part.split()) for part in parts if part.strip()]
    return sentences or [text]


def _token_spans(text: str) -> list[tuple[str, int, int]]:
    return [(m.group(0).casefold(), m.start(), m.end()) for m in _WORD_RE.finditer(text)]


def _best_verbatim_window(tokens: list[tuple[str, int, int]], needle: list[str]) -> tuple[int, int] | None:
    if not tokens or not needle:
        return None
    hay = [tok[0] for tok in tokens]
    n, m = len(hay), len(needle)
    best = None
    best_score = -1
    for start in range(n):
        matched = 0
        j = 0
        k = start
        extra = 0
        while k < n and j < m and extra <= 4:
            if hay[k] == needle[j]:
                matched += 1
                j += 1
                k += 1
                continue
            extra += 1
            k += 1
        if matched < min(m, max(2, int(m * 0.6))):
            continue
        end = max(start + 1, k)
        score = matched * 10 - extra - abs(end - start - m)
        if score > best_score:
            best_score = score
            best = (start, end)
    return best


def _restore_verbatim_segments(verbatim: str, segments: list[dict]) -> list[dict]:
    """Use matched Omni segments as anchors for contiguous slices of the ASR text."""
    text = str(verbatim or "").strip()
    if not text:
        return segments or []
    tokens = _token_spans(text)

    restored: list[dict] = []
    cursor = 0
    start_char = 0
    for seg in segments or []:
        if not isinstance(seg, dict):
            continue
        needle = [w.casefold() for w in _spoken_words(seg.get("text") or "")]
        window = _best_verbatim_window(tokens[cursor:], needle)
        if window is None:
            continue

        if restored:
            previous_match_end = tokens[cursor - 1][2]
            boundary = tokens[cursor + window[0]][1]
            # Keep catchwords after a sentence break with the following sentence.
            sentence_break = re.search(r"[.!?][\"”’']*\s+", text[previous_match_end:boundary])
            if sentence_break:
                boundary = previous_match_end + sentence_break.end()
            restored[-1]["text"] = text[start_char:boundary].strip()
            start_char = boundary

        cursor += window[1]
        restored.append({
            **seg,
            "id": len(restored),
            "uncertain": bool(seg.get("uncertain")),
            "candidates": list(seg.get("candidates") or []),
            "reason": seg.get("reason") or "",
        })

    if restored:
        restored[-1]["text"] = text[start_char:].strip()
    else:
        for i, sentence in enumerate(_split_verbatim_sentences(text)):
            restored.append({
                "id": i,
                "start_s": None,
                "end_s": None,
                "text": sentence,
                "uncertain": False,
                "candidates": [],
                "reason": "",
            })
    return [_finalize_segment(item) for item in restored]


def _duration_coaching_note(acoustics: dict, target_minutes: float, locale: str = "zh-Hans") -> str:
    duration = float(acoustics.get("duration_s") or 0.0)
    target_seconds = float(target_minutes or 0.0) * 60.0
    if target_seconds <= 0 or duration <= 0:
        return ""
    ratio = duration / target_seconds
    if locale == "en":
        if ratio < 0.6:
            return (
                f"DURATION RULE: this take is {duration:.0f}s against a {target_minutes:g}-minute target. "
                "It is SHORT, not overtime. Do NOT tell the speaker to compress, cut content, or speed up "
                "to finish on time. Advise adding material or lowering the target duration."
            )
        if ratio > 1.15:
            return (
                f"DURATION RULE: this take is {duration:.0f}s and exceeds the {target_minutes:g}-minute target. "
                "Recommend tightening only the overtime portion."
            )
        return f"DURATION RULE: this take is {duration:.0f}s, close to the {target_minutes:g}-minute target."
    if ratio < 0.6:
        return (
            f"时长硬约束：本次 {duration:.0f} 秒，目标 {target_minutes:g} 分钟，属于内容偏短，不是超时。"
            "禁止说‘压缩时间/加快才能讲完/5分钟内讲不完’。应建议补充例子或把目标时长改短。"
        )
    if ratio > 1.15:
        return (
            f"时长硬约束：本次 {duration:.0f} 秒，已超过目标 {target_minutes:g} 分钟。"
            "只建议压缩超出的部分，不要把语速慢和超时混为一谈。"
        )
    return f"时长硬约束：本次 {duration:.0f} 秒，接近目标 {target_minutes:g} 分钟。"


def _norm_text(s: str) -> str:
    return " ".join(str(s or "").lower().split())


def _locate_flag_time(
    text: str,
    confirmed_transcript: str,
    segments: list[dict],
    timestamp_hint: float | None,
    *,
    allow_repeated: bool = True,
) -> tuple[float, float] | None:
    """Estimate a flag's position within its original VAD-aligned sentences."""
    needle = _norm_text(text)
    confirmed = _norm_text(confirmed_transcript)
    if not needle or not segments:
        return None

    # Match whole words and allow an occurrence to share words with another phrase.
    pattern = rf"(?=(?<!\w)({re.escape(needle)})(?!\w))"
    matches = list(re.finditer(pattern, confirmed))
    if not matches or (len(matches) > 1 and not allow_repeated):
        return None

    original_parts = []
    spans = []
    cursor = 0
    for segment in segments:
        sentence = _norm_text(segment.get("text"))
        if not sentence:
            continue
        end = cursor + len(sentence)
        original_parts.append(sentence)
        bounds = _segment_bounds(segment)
        if bounds:
            spans.append((cursor, end, *bounds))
        cursor = end + 1

    original = " ".join(original_parts)
    edits = SequenceMatcher(None, original, confirmed, autojunk=False).get_opcodes()

    def time_at(position: int, *, end_boundary: bool) -> float | None:
        for tag, old_start, old_end, new_start, new_end in edits:
            if not new_start <= position < new_end:
                continue
            if tag == "insert":
                return None
            offset = position - new_start + int(end_boundary)
            original_position = old_start + offset * (old_end - old_start) / (new_end - new_start)
            for left, right, start_s, end_s in spans:
                if tag == "replace" and not left <= old_start < old_end <= right:
                    continue
                inside = left < original_position <= right if end_boundary else left <= original_position < right
                if inside:
                    return start_s + (original_position - left) / (right - left) * (end_s - start_s)
            return None
        return None

    candidates = []
    for match in matches:
        start_s = time_at(match.start(1), end_boundary=False)
        end_s = time_at(match.end(1) - 1, end_boundary=True)
        if start_s is None or end_s is None or end_s <= start_s:
            return None
        candidates.append((start_s, end_s))

    if len(candidates) == 1:
        return candidates[0]
    if timestamp_hint is None or not isfinite(timestamp_hint) or timestamp_hint < 0:
        return None
    ranked = sorted(candidates, key=lambda bounds: abs(bounds[0] - timestamp_hint))
    if isclose(abs(ranked[0][0] - timestamp_hint), abs(ranked[1][0] - timestamp_hint), abs_tol=0.01):
        return None
    return ranked[0]


def step1_transcribe_and_check(
    wav_path: Path,
    acoustics: dict,
    topic: str,
    target_minutes: float,
    keywords: str,
    ppt_outline: str = "",
    locale: str = "zh-Hans",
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
        return _finalize_asr_result({
            "mode": "local_demo_no_key",
            "model_used": "offline-demo (configure .env DASHSCOPE_API_KEY for live cloud ASR)",
            "raw_transcript": (
                "Hello everyone, today I want to talk about our smart speech project. "
                "Uh, first we build a local server and use a very big mold to check the audio. "
                "Then we compare compare different results and show why our design works."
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
                    "reason": {
                        "en": "“mold” may be a misheard “model” caused by the ending or connected speech.",
                        "zh-Hant": "「mold」疑似因尾音或連讀導致辨識偏差（結合語境推測為 model）。",
                    }.get(locale, "“mold”疑似因尾音/连读导致识别偏差（结合语境推测为 model）。"),
                    "repeat": False,
                    "filler": False,
                    "repeat_phrase": "",
                    "repeat_fix": "",
                    "repeat_reason": "",
                },
                {
                    "id": 2,
                    "start_s": round(min(dur, max(3.0, dur * 0.72)), 2),
                    "end_s": round(dur, 2),
                    "text": "Then we compare compare different results and show why our design works.",
                    "uncertain": False,
                    "candidates": [],
                    "reason": "",
                    **_stumble_marks("Then we compare compare different results and show why our design works."),
                },
            ],
        })

    audio_hash = _file_sha256(wav_path)
    cache_path = _step_cache_path(
        "step1",
        [
            audio_hash,
            models["asr"],
            models["audio_llm"],
            models["base_url"],
            STEP_PROMPT_VERSION,
            {key: acoustics.get(key) for key in ("duration_s", "speech_start_s", "speech_end_s", "pauses")},
            topic,
            str(target_minutes),
            keywords,
            ppt_outline,
            locale,
        ],
    )
    cached = _step_cache_load(cache_path)
    if cached is not None:
        cached["mode"] = "cached"
        return _finalize_asr_result(cached)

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
    verbatim_text, audio_annotations = _transcribe_audio_chunked(
        wav_path, asr_model, url, headers, float(acoustics.get("duration_s") or 0.0),
        pauses=acoustics.get("pauses"),
    )

    # Live DashScope Step 1B: use Audio-LLM to align sentences & flag 0-3 uncertain parts
    check_prompt = (
        "You are assisting a presentation rehearsal coach.\n"
        f"Presentation topic: {topic or 'Auto-detect from speech'}\n"
        f"Expected duration: {target_minutes} min | Optional keywords: {keywords or 'None'}\n"
        f"Extracted PPT slide outline:\n{ppt_outline or 'None'}\n\n"
        f"Measured audio duration: {acoustics.get('duration_s')} s\n"
        f"Verbatim ASR transcript: {verbatim_text}\n\n"
        "Tasks:\n"
        "1. Split the verbatim transcript into sentence segments with approximate start_s and end_s timestamps within [0, duration].\n"
        "2. Copy each segment `text` as an EXACT substring of the verbatim transcript. Keep repeated words, fillers (uh/um), and restarts. Never tidy 'we expect we expect' into 'we expect'.\n"
        "3. Compare the audio with the exact transcript in context. Review at most 3 segments if the audio and text disagree, "
        "or if a phrase does not make sense in context and you cannot verify the words from audio. Set `asr_review.heard` to the shortest "
        "unique exact substring that needs checking (1 to 8 words). Put only the proposed replacement words in `asr_review.candidate` "
        "when supported by what you hear. Leave candidate empty when uncertain; context alone never justifies a replacement. "
        "For example, if the audio has 'Um' but ASR says 'I am we expect we expect', review 'I am' and suggest 'Um', leaving the repeat untouched. "
        "If the speaker really says 'They was ready' or 'We did finished', keep it as spoken and do not mark it as an ASR error. "
        "A clearly heard grammatical error, accent, filler, or repetition alone is not evidence of a mishearing.\n"
        "4. If the speaker stumbled, repeated, or restarted, keep `text` verbatim and use `fix` only for a separate practice suggestion. "
        "Do not put the ASR replacement in `fix` or `candidates`. A repeat and an ASR review can coexist on the same line.\n"
        f"5. Give a short {_explanation_language(locale)} reason for each `asr_review` saying what needs to be checked. "
        "Use null when the transcript matches the audio.\n\n"
        "Return ONLY valid JSON:\n"
        "{\n"
        '  "segments": [\n'
        '    {"id": 0, "start_s": 0.0, "end_s": 3.5, "text": "...", "fix": "", '
        '"asr_review": {"heard": "...", "candidate": "", "reason": "..."}}\n'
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
    segs = _restore_verbatim_segments(verbatim_text.strip(), parsed.get("segments", []))
    segs = _realign_segments_to_acoustics(segs, acoustics)
    result = _finalize_asr_result({
        "mode": "live_cloud_api",
        "model_used": f"{asr_model} + {omni_model}",
        "elapsed_ms": elapsed_ms,
        "raw_transcript": verbatim_text.strip(),
        "audio_info": audio_annotations,
        "segments": segs,
    })
    _save_api_log(
        "step1_asr",
        f"{asr_model}+{omni_model}",
        {"wav": wav_path.name, "duration_s": acoustics.get("duration_s"), "topic": topic},
        result,
    )
    _step_cache_store(cache_path, result)
    return result


_MAX_REPLACEMENT_WORDS = 3


def _content_words(words: list[str]) -> list[str]:
    return [word for word in words if word.casefold() not in _FILLER_WORDS]


def _collapse_exact_repeats(words: list[str]) -> list[str]:
    kept = []
    for word in words:
        if kept and kept[-1].casefold() == word.casefold():
            continue
        kept.append(word)
    return kept


def _same_after_disfluency_cleanup(heard: str, intended: str) -> bool:
    """True when the edit only removes a repeat or filler, not a different word."""
    heard_words = _content_words(_collapse_exact_repeats(_spoken_words(heard)))
    intended_words = _content_words(_collapse_exact_repeats(_spoken_words(intended)))
    return [word.casefold() for word in heard_words] == [word.casefold() for word in intended_words]


def _phrase_in_transcript(phrase: str, transcript: str) -> bool:
    needle = [word.casefold() for word in _spoken_words(phrase)]
    haystack = [word.casefold() for word in _spoken_words(transcript)]
    if not needle or len(needle) > len(haystack):
        return False
    width = len(needle)
    return any(haystack[index:index + width] == needle for index in range(len(haystack) - width + 1))


def _replacement_copy(heard: str, intended: str, locale: str) -> tuple[str, str]:
    if locale == "en":
        return (
            f'The transcript heard "{heard}". You confirmed you meant "{intended}". '
            "This only means a listener may have caught a different word. It is not a phoneme score.",
            "Play your clip next to the model pronunciation and judge by ear.",
        )
    if locale == "zh-Hant":
        return (
            f"聽寫聽到的是「{heard}」，你確認想說的是「{intended}」。"
            "這只說明聽眾可能聽成了另一個詞，不是音素打分。",
            "點開對比你的原聲和標準音，用耳朵判斷。",
        )
    return (
        f"听写听到的是「{heard}」，你确认想说的是「{intended}」。"
        "这只说明听众可能听成了另一个词，不是音素打分。",
        "点开对比你的原声和标准音，用耳朵判断。",
    )


def forced_pronunciation_flags(
    corrections: list,
    confirmed_transcript: str,
    locale: str = "zh-Hans",
) -> list[dict]:
    """Red flags the model is not allowed to drop.

    A flag exists only when the user replaced a heard word with a different
    intended word. Repeat cleanup and a one-word inflection edit stay out.
    """
    flags = []
    seen = set()
    for item in corrections or []:
        if not isinstance(item, dict) or item.get("kind") == "asr":
            continue
        heard = str(item.get("from") or "")
        intended = str(item.get("to") or "")
        if not heard.strip() or not intended.strip() or _same_after_disfluency_cleanup(heard, intended):
            continue
        left = _spoken_words(heard)
        right = _spoken_words(intended)
        matcher = SequenceMatcher(
            a=[word.casefold() for word in left],
            b=[word.casefold() for word in right],
            autojunk=False,
        )
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag != "replace":
                continue
            heard_words = left[i1:i2]
            intended_words = right[j1:j2]
            if (
                not heard_words
                or not intended_words
                or len(heard_words) > _MAX_REPLACEMENT_WORDS
                or len(intended_words) > _MAX_REPLACEMENT_WORDS
                or all(word.casefold() in _FILLER_WORDS for word in heard_words)
            ):
                continue
            if len(heard_words) == len(intended_words) == 1 and _similar_word(heard_words[0], intended_words[0]):
                continue
            heard_phrase = " ".join(heard_words)
            intended_phrase = " ".join(intended_words)
            key = intended_phrase.casefold()
            if key in seen or not _phrase_in_transcript(intended_phrase, confirmed_transcript):
                continue
            seen.add(key)
            issue, tip = _replacement_copy(heard_phrase, intended_phrase, locale)
            flags.append({
                "word": intended_phrase,
                "heard": heard_phrase,
                "source": "user_correction",
                "locked": True,
                "issue": issue,
                "tip": tip,
            })
    return flags


def merge_pronunciation_flags(model_flags, forced_flags) -> list:
    """Put locked correction flags first. The model may add others, not remove these."""
    forced = [dict(item) for item in forced_flags or [] if isinstance(item, dict)]
    taken = {_norm_text(item.get("word")) for item in forced}
    taken.discard("")
    kept = []
    for item in model_flags or []:
        if not isinstance(item, dict):
            continue
        if _norm_text(item.get("word")) in taken:
            continue
        kept.append(item)
    return forced + kept


def _speech_hesitations(items: list, acoustics: dict) -> list[dict]:
    observations = []
    fields = ("heard", "tip", "practice")
    duration_s = float(acoustics.get("duration_s") or 0)
    for item in items:
        if not isinstance(item, dict) or not all(isinstance(item.get(key), str) and item[key].strip() for key in fields):
            continue
        heard = item["heard"]
        kind = item.get("kind")
        start_s = item.get("start_s")
        if type(start_s) not in (int, float) or not 0 <= start_s < duration_s:
            start_s = None
        if kind == "repeat":
            supported = _has_repeated_words(heard) and not _has_repeated_words(item["practice"])
        elif kind == "filler":
            supported = sum(word in _FILLER_WORDS for word in re.findall(r"[a-z]+", heard.casefold())) >= 2
        elif kind == "restart":
            supported = bool(re.search(r"[A-Za-z].*(?:…|\.\.\.)\s*[A-Za-z]", heard))
        elif kind == "pause":
            supported = "[pause]" in heard.casefold() and start_s is not None and any(
                abs(pause["start_s"] - start_s) <= 0.8 for pause in acoustics.get("pauses", [])
            )
        else:
            supported = False
        if not supported:
            continue
        observations.append({
            **{key: item[key].strip() for key in fields},
            "start_s": round(start_s, 1) if start_s is not None else None,
        })
        if len(observations) == 3:
            break
    return observations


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
    locale: str = "zh-Hans",
) -> dict:
    """
    Step 2: Send original audio + confirmed transcript + local VAD/F0 metrics to
    Audio-LLM (Qwen3-Omni-Flash) for joint delivery, pronunciation, grammar, and logic coaching.
    """
    api_key = get_api_key()
    models = get_model_names()

    if not api_key:
        dur = acoustics.get("duration_s", 0.0)
        demo_sections = [
            {
                "section": "1. 开场破题（Hook & Topic）",
                "original": "Hello everyone, today I want to talk about our smart speech project.",
                "revised": "Good morning everyone! / Have you ever rehearsed a **presentation** / and wondered if you sounded **rushed** or unclear? / Today, we built **PresentaCoach** to fix that.",
                "why": "用一句听众有共鸣的反问替代平淡的 today I want to talk about，前 5 秒就能抓住注意力。",
            },
            {
                "section": "2. 核心方案与演示（Method）",
                "original": "Uh, first we build a local server and use a very big mold to check the audio.",
                "revised": "First, / our system runs a **local** acoustic check / and sends your audio directly to an **Audio-LLM**, / instead of relying on text alone.",
                "why": "删掉口头禅 Uh，把书面长句拆成 3 个清晰意群，重读 local 和 Audio-LLM 突出技术差异。",
            },
            {
                "section": "3. 对比验证与收尾（Takeaway）",
                "original": "Then we compare different results and show why our design works.",
                "revised": "To prove it **works**, / we compared text-only feedback with **audio-aware** coaching. / The takeaway is simple: **listening** to the voice catches problems text misses.",
                "why": "补上一句 To prove it works 过渡，并在结尾给出明确的一句话核心结论（Takeaway）。",
            },
        ]
        report = {
            "mode": "local_demo_no_key",
            "model_used": "offline-demo (configure .env DASHSCOPE_API_KEY for Qwen3-Omni-Flash)",
            "rubric_observations": {
                "clarity": {
                    "level": 2,
                    "strength": "mid",
                    "note": "离线演示样例整体可以听懂；真实发音清晰度需要连接 Audio-LLM 后判断。",
                },
                "grammar": {
                    "level": 2,
                    "strength": "mid",
                    "note": "演示转写以完整简单句为主，可理解性稳定。",
                },
                "structure": {
                    "focus": {
                        "level": 2,
                        "strength": "mid",
                        "note": "开场说明了项目主题，听众能够判断这段展示要解决什么问题。",
                    },
                    "flow": {
                        "level": 1,
                        "strength": "high",
                        "note": "从系统搭建进入结果对比时缺少口语过渡，听众需要自行补上两部分的关系。",
                    },
                    "development": {
                        "level": 1,
                        "strength": "high",
                        "note": "提到了系统与对比方法，但对具体验证过程和关键结果说明不足。",
                    },
                },
            },
            "summary": {
                "top_two_priorities": [
                    "把开场第一句改成“痛点反问 + 核心结论”，别用平铺直叙的 today I want to talk about。",
                    "在核心过渡句（First / To prove it works）前后停顿半秒，并用重音突出关键词，避免一口气平着念完。",
                ],
                "overall_note": "当前运行在本地离线演示模式：停顿、语速与音高为真实声学测量值；填入 DASHSCOPE_API_KEY 后将由 Qwen3-Omni-Flash 直接听音返回真实批注。",
            },
            "script_sections": demo_sections,
            "polished_script": "\n\n".join(s["revised"] for s in demo_sections),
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
                    "issue": "长句中间缺少换气停顿，听众来不及抓重点。",
                    "suggested_break": "First, / we built a **local** server / and used an **Audio-LLM** / to analyze your voice.",
                }
            ],
            "grammar_notes": [
                {
                    "original": "first we build a local server and use...",
                    "revised": "First, we built a local server and integrated...",
                    "reason": "汇报已完成的系统实现时，建议统一使用一般过去时，动词用 integrated 比 use 更地道。",
                }
            ],
            "structure_feedback": [
                f"本次录音实测 {dur:.1f} 秒（目标 {target_minutes} 分钟）。当前开场引入偏平淡，缺少让评委记住的一句话痛点。",
                "从“搭建服务”跳到“对比结果”缺少口语过渡，建议直接补一句：'To see if this actually helps, we ran a comparison...'。",
                "结尾缺少总结收束（Takeaway），上台最后 15 秒务必点出核心结论。",
            ],
            "structure_flags": [
                {
                    "phrase": "Then we compare different results",
                    "note": "蓝色结构建议：缺少承上启下的过渡语，建议先交代对比谁和谁（例如 text-only vs Audio-LLM）。",
                }
            ],
            "strength_flags": [
                {
                    "phrase": "Hello everyone, today I want to talk about",
                    "note": "绿色亮点：语音清晰、语速平稳，听众容易听清。",
                }
            ],
            "critique_content": "整体意思能听懂，但更像在念书面实验报告而不是做 Presentation：缺少开头吸引注意力的钩子、各部分之间缺少显式的口语路标（signposting），结尾也没有一句强有力的核心总结。",
            "critique_delivery": f"实测有效发声占比 {int(acoustics.get('speech_ratio', 0)*100)}%，长卡顿 {acoustics.get('long_pause_count', 0)} 处。建议在每次抛观点前停顿半秒给听众反应时间，把关键词重读出来。",
        }
        if wav_path.resolve() != MIDTERM_ENG_SAMPLE.resolve():
            report.pop("rubric_observations", None)
        apply_scores(
            report, acoustics, confirmed_transcript, target_speed, target_minutes,
            spoken_transcript=raw_transcript,
        )
        report["critique_delivery"] = ground_delivery_critique(
            report.get("critique_delivery"), acoustics, target_speed, target_minutes, locale,
        )
        report["watch_words"] = pronunciation_watch(confirmed_transcript)
        return report

    audio_hash = _file_sha256(wav_path)
    cache_path = _step_cache_path(
        "step2",
        [
            audio_hash,
            models["audio_llm"],
            models["base_url"],
            STEP2_PROMPT_VERSION,
            RUBRIC_VERSION,
            acoustics,
            raw_transcript,
            confirmed_transcript,
            user_corrections,
            topic,
            audience,
            str(target_minutes),
            style_goal,
            keywords,
            target_speed,
            ppt_outline,
            locale,
        ],
    )
    cached = _step_cache_load(cache_path)
    if cached is not None:
        cached["mode"] = "cached"
        apply_scores(
            cached, acoustics, confirmed_transcript, target_speed, target_minutes,
            spoken_transcript=raw_transcript,
        )
        cached["critique_delivery"] = ground_delivery_critique(
            cached.get("critique_delivery"), acoustics, target_speed, target_minutes, locale,
        )
        cached["watch_words"] = pronunciation_watch(confirmed_transcript)
        return cached

    audio_b64 = _encode_wav_b64(wav_path)
    omni_model = models["audio_llm"]
    url = models["base_url"].rstrip("/") + "/chat/completions"

    prompt = (
        "You are PresentaCoach, a strict, practical university English Presentation Coach powered by an Audio-LLM.\n"
        "You are coaching a student preparing to speak IN FRONT OF professors and classmates (NOT reading an audiobook, novel, or poem).\n"
        "Listen directly to the attached presentation rehearsal audio AND use the verified transcript & local timing/pitch metrics.\n\n"
        "CRITICAL COACHING RULES (STRICTLY FOLLOW):\n"
        "1. NEVER write abstract acoustic jargon in your advice (e.g., NEVER say '匹配F0波动', 'F0标准差', '增强语调动态性', '强化画面感'). Translate pitch/pace data into plain stage coaching (e.g., '关键转折词前没停顿、语调偏平像背稿').\n"
        "1b. TIME vs SPEED: Follow the duration hard constraint below. If the take is shorter than about 60% of the target duration, do NOT say the speaker will run out of time, and do NOT recommend compressing, cutting, or speeding up to finish. If WPM is below the selected band on a short take, treat that as optional style, not a time emergency.\n"
        "2. Use natural spoken English suited to the requested style. Preserve effective storytelling, demonstrations, and other arrangements. Add explicit signposts where they help the audience follow an actual change in topic or reasoning.\n"
        "3. BE HONEST & SPECIFIC: Point to actual places where the audience may lose the thread, miss the point, or need more explanation. Say what to change for this audience or time limit. An opening hook, slide transition, or explicit summary is useful only when it serves the speaker's purpose.\n"
        "4. For `word` in pronunciation_flags and `phrase` in delivery_flags/structure_flags/strength_flags, copy an EXACT substring from `User-confirmed transcript` so the UI can highlight it.\n"
        "5. For each delivery flag, use one complete sentence or clause for `phrase`. Copy the same text into `suggested_break`, adding only `/` for pauses and `**` around words to stress. Put rewrites in `script_sections` with the same pause and stress marks. Use section titles and boundaries that fit the actual speech.\n"
        "6. STRICT JSON VALIDITY: Never put unescaped ASCII double quotes (\") inside any JSON string value (always escape as \\\" or use single quotes ').\n\n"
        "7. Review pronunciation, delivery, structure, and effective moments separately. A correct transcript does not confirm clear pronunciation, stress, or linking. For each category, return up to four distinct observations that are supported by the audio or confirmed transcript. Quote the relevant words, give one practical adjustment for each problem, and explain what worked for each strength. Assess only the recorded excerpt. Use empty lists when there is no evidence.\n"
        "8. Use speech_hesitations only for clear disruptions heard in the audio. Ignore natural breathing, deliberate pauses, repetition for emphasis and unobtrusive fillers. Do not populate this list with general pacing advice. Report at most three useful cases. Copy what you heard in English even if ASR removed it. Set kind to repeat (include adjacent repeats such as 'I, I' or 'b-b-but'), filler (quote at least two audible filler sounds such as 'um, so, um'), restart (use an ellipsis between the abandoned start and the restart), or pause (put [pause] where the thought audibly stalls and use a measured pause time). Give an approximate time from the start of the recording or null if uncertain, and a short actionable tip in tip. Put only the corrected spoken phrase in practice, with the stumble removed. For example, heard 'We, we tested the seal' becomes practice 'We tested the seal.' Use an empty list if uncertain. Keep these corrections separate from structure scores and measured pace.\n"
        "9. ANTI-ACCENT-BIAS (Srivastava et al., EMNLP 2026): Do NOT penalize non-native English accents or compare against a 'native speaker' baseline. Evaluate clarity strictly on intelligibility, word stress, pacing, and effective pauses.\n\n"
        "Use clipping, background level and spectral measurements only as recording context. They do not establish intelligibility, pronunciation, or presentation quality.\n"
        f"{RUBRIC_INSTRUCTIONS}\n"
        f"Topic: {topic or 'Auto-detect from speech (user left blank)'}\n"
        f"Audience: {audience or 'Professor & classmates'}\n"
        f"Target duration: {target_minutes} min | Target speaking speed: {target_speed}\n"
        f"Style goal: {style_goal or 'Natural, clear, engaging'}\n"
        f"Optional keywords: {keywords or 'None'}\n"
        f"Extracted PPT slide outline (reference slide numbers if provided):\n{ppt_outline or 'None'}\n\n"
        f"Local measured timing/WPM/pause cues: {json.dumps(acoustics, ensure_ascii=False)}\n"
        f"{_duration_coaching_note(acoustics, target_minutes, locale)}\n"
        f"{delivery_facts_note(acoustics, target_speed, target_minutes, locale)}\n"
        f"Original ASR transcript: {raw_transcript}\n"
        f"User-confirmed transcript: {confirmed_transcript}\n"
        f"User transcript corrections (may reflect ASR errors): {json.dumps(user_corrections, ensure_ascii=False)}\n"
        "Corrections marked kind=asr reconcile the transcript with the recording. Never use those changes alone "
        "as evidence of a pronunciation or grammar error by the speaker. Only flag pronunciation supported by audio. "
        "Grammar in rubric_observations must quote the User-confirmed transcript, not the Original ASR transcript. "
        "Do not deduct for a slip the user already corrected. "
        "Give corrections for errors still in the confirmed transcript. Keep occasional slips that leave meaning clear "
        "within the same grammar level and strength because the app deducts points for patterns it verifies. "
        "Clarity may stay at level 3 when the recording supports it. "
        "Do not withhold level 3 only because this system has no word-level stress alignment. "
        "Grammar and structure may be level 3 when the examples are real quotes; grammar also needs two different sentence shapes. "
        "Structure may use the confirmed transcript, and it judges whether the script can be followed, not whether the voice performed that structure.\n\n"
        "Return ONLY ONE valid JSON object with ALL fields below. In rubric_observations, "
        "replace every null placeholder with an object containing level, strength, note and examples "
        "whenever there is enough evidence for that criterion. Fill in the levels independently based on the recording. "
        f"Keep explanations/critiques/why/issue/tip/note/reason in {_explanation_language(locale)}, "
        "and keep ALL spoken English fields (`speech_hesitations.heard`, `speech_hesitations.practice`, `suggested_break`, `grammar_notes.revised`, "
        "`script_sections.revised`) strictly in English. Put `script_sections` LAST:\n"
        "{\n"
        '  "rubric_observations": {\n'
        '    "clarity": null, "grammar": null,\n'
        '    "structure": {"focus": null, "flow": null, "development": null}\n'
        '  },\n'
        '  "summary": {"top_two_priorities": ["可执行的具体改进1（含改法）", "可执行的具体改进2（含改法）"], "overall_note": "1-2句直白总评：像不像上台做Pre、最大短板是什么"},\n'
        '  "critique_content": "用一段话说清听众能抓住什么重点、哪里容易跟丢或听不明白，并给出一个适合这场演讲的改法",\n'
        '  "critique_delivery": "一段话犀利点评：上台表现力——像背书面稿还是自然交流？语速/停顿是否匹配目标时长？重音落在关键词上了吗？",\n'
        '  "pronunciation_flags": [\n'
        '    {"word": "exact English word from transcript", "start_s": 1.2, "end_s": 1.8, "issue": "Chinese explanation of sound problem", "tip": "practical Chinese articulation tip"}\n'
        '  ],\n'
        '  "delivery_flags": [\n'
        '    {"phrase": "exact English phrase from transcript", "start_s": 0.0, "end_s": 3.0, "issue": "Chinese note on pacing/emphasis/signposting", "suggested_break": "ENGLISH spoken phrase using / for pauses and **WORD** for stress"}\n'
        '  ],\n'
        '  "speech_hesitations": [\n'
        '    {"kind": "repeat", "heard": "exact audible wording including the disruption", "start_s": null, "tip": "one concrete rehearsal tip", "practice": "short English phrase to practice"}\n'
        '  ],\n'
        '  "structure_flags": [\n'
        '    {"phrase": "exact English phrase from transcript", "note": "Chinese suggestion explaining what would help listeners follow"}\n'
        '  ],\n'
        '  "strength_flags": [\n'
        '    {"phrase": "exact English phrase from transcript", "note": "Chinese praise on effective Pre technique"}\n'
        '  ],\n'
        '  "grammar_notes": [\n'
        '    {"original": "English original", "revised": "natural spoken English Pre phrasing", "reason": "Chinese explanation"}\n'
        '  ],\n'
        '  "structure_feedback": ["具体Pre结构/篇幅/PPT衔接建议1", "建议2", "建议3"],\n'
        '  "script_sections": [\n'
        '    {\n'
        '      "section": "与这段内容相符的短标题",\n'
        '      "original": "exact English snippet from user speech",\n'
        '      "revised": "ENGLISH spoken Pre rewrite with / for pauses and **WORD** for emphasis (never Chinese)",\n'
        '      "why": "一句大白话中文说明为什么这样改更适合上台讲"\n'
        '    }\n'
        '  ]\n'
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
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    t0 = time.time()
    for attempt in range(2):
        try:
            resp = requests.post(url, headers=headers, json=body, timeout=120)
            if "response_format" in body and resp.status_code == 400 and "response_format" in resp.text:
                body.pop("response_format")
                resp = requests.post(url, headers=headers, json=body, timeout=120)
        except (requests.ConnectionError, requests.Timeout):
            if attempt:
                raise
            logger.warning("Retrying Step 2 after a cloud connection failure")
            continue
        if not resp.ok:
            raise RuntimeError(f"Audio-LLM API error {resp.status_code}: {resp.text[:400]}")

        content = resp.json()["choices"][0]["message"]["content"]
        if isinstance(content, list):
            content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
        try:
            parsed = _extract_json_block(content)
            incomplete = (
                "critique_content" in parsed
                and not parsed.get("critique_delivery")
                and not parsed.get("script_sections")
                and not parsed.get("polished_script")
            )
            if incomplete and attempt == 0:
                raise ModelOutputError("Incomplete Step 2 JSON output (missing critique_delivery/script_sections)")
        except ModelOutputError:
            if attempt:
                raise
            logger.warning("Retrying Step 2 after invalid or incomplete model output")
            body.pop("response_format", None)
            body["temperature"] = 0.2
            body["messages"][0]["content"][-1]["text"] = (
                f"{prompt}\n"
                "Return one complete JSON object including critique_delivery and script_sections. "
                "Keep the rubric and evidence requirements. Use short notes, avoid double quotes within note text, "
                "and include at most two items in each coaching list other than script_sections. Close all arrays and objects."
            )
        else:
            break
    elapsed_ms = int((time.time() - t0) * 1000)
    if isinstance(parsed.get("speech_hesitations"), list):
        parsed["speech_hesitations"] = _speech_hesitations(parsed["speech_hesitations"], acoustics)
    sections = parsed.get("script_sections") or []
    if sections and not parsed.get("polished_script"):
        parsed["polished_script"] = "\n\n".join(
            str(s.get("revised") or "").strip() for s in sections if isinstance(s, dict)
        ).strip()
    elif parsed.get("polished_script") and not sections:
        parsed["script_sections"] = [
            {
                "section": "完整改写参考（Oral Pre 版本）",
                "original": confirmed_transcript,
                "revised": parsed["polished_script"],
                "why": "调整为更适合上台口头表达的节奏与连接词。",
            }
        ]
    parsed["mode"] = "live_cloud_api"
    parsed["model_used"] = omni_model
    parsed["elapsed_ms"] = elapsed_ms
    apply_scores(
        parsed, acoustics, confirmed_transcript, target_speed, target_minutes,
        spoken_transcript=raw_transcript,
    )
    parsed["critique_delivery"] = ground_delivery_critique(
        parsed.get("critique_delivery"), acoustics, target_speed, target_minutes, locale,
    )
    parsed["watch_words"] = pronunciation_watch(confirmed_transcript)

    _save_api_log(
        "step2_omni",
        omni_model,
        {"wav": wav_path.name, "topic": topic, "corrections": len(user_corrections)},
        parsed,
    )
    _step_cache_store(cache_path, parsed)
    return parsed


TTS_VOICE_MAP = {"female": "Cherry", "male": "Ethan"}


def synthesize_tts_clip(text: str, prefix: str = "word", voice: str = "female") -> dict:
    """
    Generate a standard pronunciation audio clip via DashScope TTS API.
    `voice` selects the demo speaker ("female" / "male"). Caches by voice +
    text hash so repeated words do not cost extra API credits and the two
    voices never collide in the cache.
    """
    clean_text = " ".join((text or "").replace("/", " ").replace("**", "").replace("__", "").split())
    if not clean_text:
        return {"ok": False, "url": "", "note": "empty text"}
    voice_name = TTS_VOICE_MAP.get(str(voice or "female"), TTS_VOICE_MAP["female"])

    TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.md5(f"{voice_name}:{clean_text}".encode("utf-8")).hexdigest()[:12]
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
        "input": {"text": clean_text, "voice": voice_name, "language_type": "English"},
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
