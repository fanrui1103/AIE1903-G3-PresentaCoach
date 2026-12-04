"""Lightweight word timing and script-to-transcript alignment helpers."""
from __future__ import annotations

from difflib import SequenceMatcher
import re


TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:['’][A-Za-z0-9]+)*|[\u3400-\u9fff]")
VOWEL_GROUP_RE = re.compile(r"[aeiouy]+", re.IGNORECASE)


def normalized_words(text: str) -> list[str]:
    return [match.group(0).replace("’", "'").casefold() for match in TOKEN_RE.finditer(text or "")]


def _word_weight(word: str) -> float:
    if re.search(r"[\u3400-\u9fff]", word):
        return 1.35
    syllables = max(1, len(VOWEL_GROUP_RE.findall(word)))
    return float(max(1, syllables))


def _time_value(item: dict, names: tuple[str, ...]) -> float | None:
    for name in names:
        value = item.get(name)
        if value is None:
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if "ms" in name:
            number /= 1000.0
        return number
    return None


def extract_provider_word_timings(annotations, source_name: str = "provider_asr") -> list[dict]:
    """Extract word timestamps from common ASR annotation shapes."""
    found: list[dict] = []

    def visit(value):
        if isinstance(value, list):
            for item in value:
                visit(item)
            return
        if not isinstance(value, dict):
            return
        text = value.get("word") or value.get("text")
        if isinstance(text, str) and len(TOKEN_RE.findall(text)) == 1:
            start_s = _time_value(
                value,
                ("start_s", "start", "start_time", "start_seconds", "start_ms", "start_time_ms"),
            )
            end_s = _time_value(
                value,
                ("end_s", "end", "end_time", "end_seconds", "end_ms", "end_time_ms"),
            )
            if start_s is not None and end_s is not None and end_s > start_s:
                confidence = value.get("confidence", value.get("probability", value.get("score")))
                found.append(
                    {
                        "segment_id": value.get("segment_id"),
                        "word": text,
                        "normalized": text.replace("’", "'").casefold(),
                        "start_s": round(max(0.0, start_s), 3),
                        "end_s": round(max(start_s + 0.02, end_s), 3),
                        "confidence": float(confidence) if isinstance(confidence, (int, float)) else None,
                        "uncertain": False,
                        "source": source_name,
                    }
                )
        for child in value.values():
            if isinstance(child, (dict, list)):
                visit(child)

    visit(annotations)
    found.sort(key=lambda item: (float(item["start_s"]), float(item["end_s"])))
    return found


def _active_intervals(start_s: float, end_s: float, pauses: list[dict]) -> list[tuple[float, float]]:
    intervals = [(max(0.0, start_s), max(start_s, end_s))]
    for pause in pauses:
        p_start = max(start_s, float(pause.get("start_s") or 0.0))
        p_end = min(end_s, float(pause.get("end_s") or 0.0))
        if p_end <= p_start:
            continue
        next_intervals = []
        for left, right in intervals:
            if p_end <= left or p_start >= right:
                next_intervals.append((left, right))
                continue
            if p_start > left:
                next_intervals.append((left, p_start))
            if p_end < right:
                next_intervals.append((p_end, right))
        intervals = next_intervals
    return [(left, right) for left, right in intervals if right - left >= 0.04]


def build_word_timings(segments: list[dict], acoustics: dict) -> list[dict]:
    """Attach approximate word boundaries constrained by VAD speech intervals."""
    all_words: list[dict] = []
    pauses = list(acoustics.get("pauses") or [])
    for segment_index, segment in enumerate(segments):
        words = list(TOKEN_RE.finditer(str(segment.get("text") or "")))
        if not words:
            segment["words"] = []
            continue
        start_s = float(segment.get("start_s") or 0.0)
        end_s = float(segment.get("end_s") or start_s + 0.5)
        intervals = _active_intervals(start_s, end_s, pauses)
        if not intervals:
            intervals = [(start_s, end_s)]
        available_s = sum(right - left for left, right in intervals)
        weights = [_word_weight(match.group(0)) for match in words]
        total_weight = sum(weights) or 1.0

        segment_words: list[dict] = []
        interval_index = 0
        interval_cursor = intervals[0][0]
        for match, weight in zip(words, weights):
            word_duration = max(0.075, available_s * weight / total_weight)
            remaining = word_duration
            word_start = None
            word_end = None
            while remaining > 1e-6 and interval_index < len(intervals):
                left, right = intervals[interval_index]
                interval_cursor = max(interval_cursor, left)
                available = right - interval_cursor
                if available <= 1e-6:
                    interval_index += 1
                    if interval_index < len(intervals):
                        interval_cursor = intervals[interval_index][0]
                    continue
                used = min(available, remaining)
                if word_start is None:
                    word_start = interval_cursor
                word_end = interval_cursor + used
                interval_cursor += used
                remaining -= used
                if interval_cursor >= right - 1e-6:
                    interval_index += 1
                    if interval_index < len(intervals):
                        interval_cursor = intervals[interval_index][0]

            if word_start is None:
                word_start = max(start_s, end_s - 0.08)
                word_end = end_s
            item = {
                "segment_id": segment_index,
                "word": match.group(0),
                "normalized": match.group(0).replace("’", "'").casefold(),
                "start_s": round(float(word_start), 3),
                "end_s": round(float(max(word_start + 0.04, word_end or word_start + 0.08)), 3),
                "confidence": segment.get("confidence"),
                "uncertain": bool(segment.get("uncertain")),
                "source": "vad_weighted_alignment",
            }
            segment_words.append(item)
            all_words.append(item)
        segment["words"] = segment_words
    return all_words


def phrase_time(
    phrase: str,
    words: list[dict],
    hint_s: float | None = None,
) -> tuple[float, float] | None:
    needle = normalized_words(phrase)
    if not needle or not words:
        return None
    haystack = [str(item.get("normalized") or "").casefold() for item in words]
    matches: list[tuple[float, float]] = []
    width = len(needle)
    for index in range(0, len(haystack) - width + 1):
        if haystack[index : index + width] == needle:
            matches.append(
                (
                    float(words[index].get("start_s") or 0.0),
                    float(words[index + width - 1].get("end_s") or 0.0),
                )
            )
    if not matches:
        if len(needle) != 1:
            return None
        fuzzy = []
        for word in words:
            ratio = SequenceMatcher(None, needle[0], str(word.get("normalized") or "")).ratio()
            if ratio >= 0.6:
                fuzzy.append(
                    (
                        float(word.get("start_s") or 0.0),
                        float(word.get("end_s") or 0.0),
                        ratio,
                    )
                )
        if not fuzzy:
            return None
        if hint_s is None:
            return max(fuzzy, key=lambda item: item[2])[:2]
        return min(fuzzy, key=lambda item: (abs(item[0] - hint_s) - item[2] * 0.35))[:2]
    if hint_s is None or len(matches) == 1:
        return matches[0]
    return min(matches, key=lambda bounds: abs(bounds[0] - hint_s))


def compare_script_to_transcript(script_text: str, transcript: str) -> dict:
    script_words = normalized_words(script_text)
    spoken_words = normalized_words(transcript)
    if not script_words:
        return {
            "available": False,
            "coverage": None,
            "matched_words": 0,
            "missing_words": [],
            "extra_words": [],
            "substituted_words": [],
        }

    matcher = SequenceMatcher(None, script_words, spoken_words, autojunk=False)
    matched_words = 0
    missing_words: list[str] = []
    extra_words: list[str] = []
    substituted_words: list[dict] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            matched_words += i2 - i1
        elif tag == "delete":
            missing_words.extend(script_words[i1:i2])
        elif tag == "insert":
            extra_words.extend(spoken_words[j1:j2])
        elif tag == "replace":
            expected = script_words[i1:i2]
            heard = spoken_words[j1:j2]
            for offset in range(max(len(expected), len(heard))):
                substituted_words.append(
                    {
                        "expected": expected[offset] if offset < len(expected) else None,
                        "heard": heard[offset] if offset < len(heard) else None,
                    }
                )

    coverage = matched_words / max(1, len(script_words))
    return {
        "available": True,
        "coverage": round(coverage, 4),
        "matched_words": matched_words,
        "script_word_count": len(script_words),
        "spoken_word_count": len(spoken_words),
        "missing_words": missing_words[:100],
        "extra_words": extra_words[:100],
        "substituted_words": substituted_words[:100],
    }


def word_match_score(reference: str, spoken: str) -> dict:
    reference_words = normalized_words(reference)
    spoken_words = normalized_words(spoken)
    if not reference_words:
        return {"score": 0.0, "matched_words": 0, "reference_words": 0, "spoken_words": spoken_words}
    matcher = SequenceMatcher(None, reference_words, spoken_words, autojunk=False)
    matched = sum(i2 - i1 for tag, i1, i2, _j1, _j2 in matcher.get_opcodes() if tag == "equal")
    return {
        "score": round(100.0 * matched / len(reference_words), 1),
        "matched_words": matched,
        "reference_words": len(reference_words),
        "spoken_words": spoken_words,
    }


def intelligibility_estimate(segments: list[dict], audio_quality: dict | None = None) -> dict:
    total = len(segments)
    uncertain = sum(1 for segment in segments if segment.get("uncertain"))
    uncertainty_ratio = uncertain / total if total else 0.0
    quality_score = float((audio_quality or {}).get("score") or 100.0)
    estimate = max(0.0, min(100.0, 100.0 - uncertainty_ratio * 45.0 - (100.0 - quality_score) * 0.25))
    return {
        "score": round(estimate, 1),
        "uncertain_segment_count": uncertain,
        "segment_count": total,
        "confidence_source": "ASR/Audio-LLM sentence confidence, not a phoneme score",
    }
