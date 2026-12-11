"""Versioned scoring rules for presentation reports."""

import math
import re
from itertools import permutations

RUBRIC_VERSION = "3.7"
# Shared scale: 60 pass, 70 mid, 80 good on the CUHKSZ percentage scale.
# Level 2 mid is a solid pass (74), not "good". Level 3 stops at 97 because
# nothing measured here can separate 97 from 100. An empty score is null, not 0.
RUBRIC_SCORES = ((8, 15, 22), (40, 52, 62), (68, 74, 80), (86, 92, 97))
LANGUAGE_SCORES = RUBRIC_SCORES
STRUCTURE_SCORES = RUBRIC_SCORES
# Flat means the middle 80% of voiced pitch (P90 minus P10) stays inside
# half an octave. That is a musical interval, the same for every speaker.
# It is not a cutoff placed just above one rehearsal. Pitch still cannot
# show whether stress landed on the intended word, so it only stops clarity
# from being marked "high". It does not touch grammar or structure.
FLAT_SEMITONE_RANGE = 6.0
# For a roughly normal contour, P90-P10 is about 2.563 standard deviations.
_RANGE_PER_STD = 2.563
STRENGTHS = ("low", "mid", "high")
STRUCTURE_ITEMS = ("focus", "flow", "development")
WORD_PATTERN = re.compile(r"\b[\w]+(?:['’][\w]+)*\b")

RUBRIC_INSTRUCTIONS = (
    "Score each rubric observation with an integer level 0 through 3 and a short note explaining "
    "what earns that level. Use null when evidence is insufficient. Level 2 means the criterion is "
    "met in ordinary delivery; this is the correct score for a competent student rehearsal. "
    "Do not award level 3 because the written script is fluent or because the user chose a 'natural' pace target. "
    "Reserve level 3 for the distinct strengths described below. "
    "Within the chosen level give a strength of low, mid, or high. Low means it barely meets "
    "that level or the strength breaks down at important moments. Mid means it generally fits "
    "the level. High means it consistently fits and shows some traits of the next level. "
    "At level 3, use high only for consistently exceptional performance supported by distinct examples. "
    "Explain the concrete difference in the note. The app converts level and strength to points.\n"
    "For level 3, include two examples for clarity or grammar, or one for a structure item, "
    "in an examples array. Include one additional example for high at level 3. Each must show a distinct "
    "strength relevant to that criterion. Copy short multi-word excerpts from the confirmed transcript. "
    "For two examples, use separate, non-overlapping excerpts with different wording. "
    "Explain in the note what each excerpt demonstrates.\n"
    "clarity: 0 = unclear speech repeatedly blocks understanding; 1 = a few words take extra "
    "effort but meaning remains clear; 2 = speech is easy to understand; 3 = challenging phrases "
    "are consistently easy to follow and the speaker uses clear stress, phrasing, or articulation "
    "to draw attention to key ideas. Clear diction by itself usually fits level 2. "
    "For level 3, explain what was audibly challenging and how the speaker handled it in each excerpt. "
    "Judge this from the audio without penalizing accents.\n"
    "grammar: 0 = grammar errors obscure meaning; 1 = recurring or substantial grammar problems "
    "make the script harder to follow; 2 = wording is generally sound and easy to follow, "
    "including ordinary simple sentences and occasional slips; "
    "3 = accurate use of varied sentence constructions makes relationships between ideas clearer. "
    "For level 3, identify distinctly different constructions and what each one makes clearer. "
    "A series of correct everyday sentences usually fits level 2. "
    "Judge grammar only from the user-confirmed transcript. Ignore slips the speaker already corrected. "
    "Mention errors still in the confirmed transcript, but do not lower the level or strength for isolated slips "
    "that leave the meaning clear. The app applies small point deductions for errors it can verify. "
    "Accept usual spoken contractions and fragments.\n"
    "Assess structure by what this audience can follow and understand, given the speaker's goal. "
    "A story, a live demonstration, a comparison, or a discussion can earn full marks. "
    "A formal opening, explicit thesis, numbered points, slide transitions, data citations, "
    "closing summary, and call to action are optional. Their absence alone costs no points. "
    "Mention a missing piece only when it causes a specific problem for the audience. "
    "For an excerpt, assess what is audible and use null for any criterion the excerpt cannot support.\n"
    "structure.focus (can the audience tell what matters?): 0 = purpose or central idea is "
    "unidentifiable despite enough material; 1 = topic is apparent but the listener has to guess "
    "what matters; 2 = the listener can identify the main idea or purpose; 3 = the speaker uses "
    "the material to keep a specific focus clear and show why it matters. The focus can emerge "
    "through the events of a story or the results of a demonstration.\n"
    "structure.flow (can the audience follow how parts fit?): 0 = the sequence makes the "
    "relationships unintelligible; 1 = abrupt jumps or detours make the listener reconstruct "
    "important links; 2 = the sequence is clear and most connections are easy to follow; "
    "3 = the sequence makes key relationships or changes especially easy to grasp. Chronology, "
    "cause and effect, or a well-placed contrast can carry the connection on their own. Base a "
    "deduction on a specific connection that listeners would miss. A natural link carried by "
    "the events earns full credit even without transition words or an explicit recap.\n"
    "structure.development (does the audience understand enough?): 0 = a complete take gives "
    "virtually no substance beyond the topic or claim; 1 = key steps or details are too vague for "
    "the stated purpose; 2 = relevant details make the important ideas understandable; "
    "3 = well-chosen specifics let the audience understand how, why, or what changed. "
    "Choose the kind of detail that fits the purpose, such as a scene, a demo result, "
    "a worked example, or an explanation. Use the audience's likely background knowledge "
    "to decide what needs explaining. Everyday observations can speak for themselves.\n"
)


def pace_target(target_speed: str) -> tuple[int | None, int | None]:
    if "不限制" in target_speed or target_speed == "unrestricted":
        return None, None
    if "偏慢" in target_speed or target_speed == "slow":
        return 110, 130
    if "紧凑" in target_speed or target_speed == "fast":
        return 160, 190
    return 130, 160


def pace_verdict(wpm: float, target_speed: str, duration: float, target_minutes: float, locale: str) -> str:
    if not wpm:
        return "No usable English words were detected, so pace cannot be evaluated." if locale == "en" else "未检测到有效英文词数，无法评估语速。"

    low, high = pace_target(target_speed)
    if low is None:
        en, zh = "no pace target", "未设语速目标"
    elif wpm < low:
        en, zh = "below the selected target", "低于所选目标"
    elif high is not None and wpm > high:
        en, zh = "above the selected target", "高于所选目标"
    else:
        en, zh = "within the selected target", "符合所选目标"

    result = f"Measured {wpm} wpm ({en})." if locale == "en" else f"实测 {wpm} 词/分（{zh}）。"
    target_seconds = target_minutes * 60
    if target_seconds > 0 and 30 <= duration < target_seconds * 0.6:
        extra = (
            f" This take is {duration:.0f}s for a {target_minutes:g}-minute target, so it is short; do not compress it."
            if locale == "en"
            else f"本次 {duration:.0f} 秒，目标 {target_minutes:g} 分钟，内容偏短，不要压缩时间。"
        )
        result += extra
    elif target_seconds > 0 and duration > target_seconds * 1.15:
        result += f" This take exceeds the {target_minutes:g}-minute target." if locale == "en" else f"本次已超过 {target_minutes:g} 分钟目标。"
    return result


def _measured_wpm(acoustics: dict) -> float | None:
    wpm = acoustics.get("actual_wpm")
    if isinstance(wpm, (int, float)):
        return float(wpm)
    duration = float(acoustics.get("duration_s") or 0)
    words = acoustics.get("word_count")
    if duration > 0 and isinstance(words, (int, float)) and words:
        return words * 60.0 / duration
    return None


def _pace_band_status(acoustics: dict, target_speed: str) -> tuple[str, float | None, int | None, int | None]:
    low, high = pace_target(target_speed)
    wpm = _measured_wpm(acoustics)
    if low is None or wpm is None:
        return "unrestricted", wpm, low, high
    if wpm < low:
        return "below", wpm, low, high
    if high is not None and wpm > high:
        return "above", wpm, low, high
    return "within", wpm, low, high


def _semitone_std(acoustics: dict) -> float | None:
    """How many semitones the pitch wanders, relative to this speaker."""
    stored = acoustics.get("f0_semitone_std")
    if isinstance(stored, (int, float)) and not isinstance(stored, bool):
        return float(stored)
    mean = acoustics.get("f0_mean_hz")
    std = acoustics.get("f0_std_hz")
    if isinstance(mean, (int, float)) and isinstance(std, (int, float)) and not isinstance(mean, bool) and mean > 50:
        # For a small spread, std of 12*log2(f/mean) is about (12/ln 2) * (std/mean).
        return (12.0 / math.log(2.0)) * (float(std) / float(mean))
    return None


def _semitone_range(acoustics: dict) -> float | None:
    """Width of the middle 80% of voiced pitch, in semitones."""
    stored = acoustics.get("f0_semitone_range")
    if isinstance(stored, (int, float)) and not isinstance(stored, bool):
        return float(stored)
    std = _semitone_std(acoustics)
    if std is None:
        return None
    return _RANGE_PER_STD * std


def _is_flat_pitch(acoustics: dict) -> bool:
    voiced = acoustics.get("voiced_ratio")
    if isinstance(voiced, (int, float)) and not isinstance(voiced, bool) and voiced < 0.05:
        return False
    spread = _semitone_range(acoustics)
    return spread is not None and spread < FLAT_SEMITONE_RANGE


def _is_short_take(acoustics: dict, target_minutes: float | None) -> bool:
    duration = float(acoustics.get("duration_s") or 0)
    if not target_minutes or target_minutes <= 0 or duration <= 0:
        return False
    return duration < float(target_minutes) * 60.0 * 0.6


def _pitch_measurement_note(acoustics: dict) -> str:
    spread = _semitone_range(acoustics)
    spread_text = f"{spread:.1f} 个半音" if spread is not None else "很窄"
    return (
        f"中间 80% 的音高只跨了 {spread_text}，窄于半个八度（{FLAT_SEMITONE_RANGE:.0f} 个半音）。"
        "这只说明旋律窄，不能说明重音落在哪个词上，所以清晰度不能记成「高」。"
    )


def rubric_ceilings(
    acoustics: dict,
    target_minutes: float | None = None,
) -> dict[str, int]:
    """Clarity can reach level 3 from the audio.

    Missing word-level stress alignment is a limit of this system, so it does
    not by itself block level 3. A narrow pitch contour can still stop clarity
    from being marked high. Grammar and structure need real quotes. Grammar
    also needs two different sentence shapes. A short take lowers only
    development.
    """
    ceilings = {
        "clarity": 3,
        "grammar": 3,
        "focus": 3,
        "flow": 3,
        "development": 3,
    }
    if _is_short_take(acoustics, target_minutes):
        ceilings["development"] = min(ceilings["development"], 2)
    return ceilings


def delivery_facts_note(acoustics: dict, target_speed: str, target_minutes: float | None, locale: str = "zh-Hans") -> str:
    status, wpm, low, high = _pace_band_status(acoustics, target_speed)
    flat = _is_flat_pitch(acoustics)
    short = _is_short_take(acoustics, target_minutes)
    duration = float(acoustics.get("duration_s") or 0)
    if locale == "en":
        lines = ["DELIVERY FACTS — do not contradict these measurements:"]
        if status == "below":
            lines.append(f"- Pace {wpm:.0f} wpm is BELOW the selected {low}–{high} band. Do not call it natural or well-matched.")
        elif status == "above":
            lines.append(f"- Pace {wpm:.0f} wpm is ABOVE the selected {low}–{high} band.")
        elif status == "within" and wpm is not None:
            lines.append(f"- Pace {wpm:.0f} wpm is within the selected {low}–{high} band.")
        if flat:
            spread = _semitone_range(acoustics)
            lines.append(
                f"- The middle 80% of pitch spans about {spread:.1f} semitones, "
                f"narrower than half an octave ({FLAT_SEMITONE_RANGE:.0f}). "
                "This does not show whether stress landed on the right words. "
                "Do not say it is natural conversation or unlike reciting."
            )
        if short:
            lines.append(f"- Duration {duration:.0f}s is short against a {target_minutes:g}-minute target. development is at most level 2.")
        lines.append(
            "Clarity may be level 3 when the audio supports it. "
            "Do not refuse level 3 only because word stress is not aligned automatically. "
            "Grammar and structure may be level 3 only with real quotes, and grammar needs two different sentence shapes."
        )
        return "\n".join(lines)
    lines = ["表现硬约束（禁止和实测对着干）："]
    if status == "below":
        lines.append(f"- 实测 {wpm:.0f} 词/分，低于所选 {low}–{high}，禁止说语速适中/匹配/自然。")
    elif status == "above":
        lines.append(f"- 实测 {wpm:.0f} 词/分，高于所选 {low}–{high}。")
    elif status == "within" and wpm is not None:
        lines.append(f"- 实测 {wpm:.0f} 词/分，落在所选 {low}–{high} 区间。")
    if flat:
        spread = _semitone_range(acoustics)
        lines.append(
            f"- 中间 80% 的音高只跨了约 {spread:.1f} 个半音，窄于半个八度（{FLAT_SEMITONE_RANGE:.0f}）。"
            "这不能说明重音位置对错，禁止说自然交流、不像背诵、非背稿。"
        )
    if short:
        lines.append(f"- 本次 {duration:.0f} 秒，短于目标 {target_minutes:g} 分钟，structure.development 最高只能是 2 级。")
    lines.append("清晰度可以给 3 级，不能只因为系统没有逐词重音对齐就拒绝。语法和稿子结构可以给 3 级，但要引用确认稿原句；语法还要有两种不同句式。")
    return "\n".join(lines)


def ground_delivery_critique(
    text: str,
    acoustics: dict,
    target_speed: str,
    target_minutes: float | None = None,
    locale: str = "zh-Hans",
) -> str:
    """Rewrite polite LLM delivery comments that contradict measured pace/pitch."""
    status, wpm, low, high = _pace_band_status(acoustics, target_speed)
    flat = _is_flat_pitch(acoustics)
    body = re.sub(r"^(实测：[^。]*。|Measured: [^.]*\.\s*)", "", str(text or "").strip())
    facts = []
    if locale == "en":
        if status == "below" and wpm is not None:
            facts.append(f"measured {wpm:.0f} wpm, below the selected {low}–{high} target")
            body = re.sub(r"(?i)natural pace|well[- ]matched pace|comfortable pace", "below the selected pace", body)
        if flat:
            facts.append("pitch is flat, closer to reading than to conversation")
            body = re.sub(r"(?i)natural conversation|not like recit(?:ing|ation)|unlike reciting", "more like reading a script", body)
        if not facts:
            return body
        lead = "Measured: " + "; ".join(facts) + ". "
        return lead + body
    if status == "below" and wpm is not None:
        facts.append(f"语速 {wpm:.0f} 词/分，低于所选 {low}–{high}，不是语速适中")
        body = re.sub(r"语速适中|语速匹配|语速自然", "语速未达目标", body)
    elif status == "above" and wpm is not None:
        facts.append(f"语速 {wpm:.0f} 词/分，高于所选 {low}–{high}")
    if flat:
        facts.append("音高起伏偏平，更像念稿，而不是自然交流")
        body = re.sub(r"像自然交流而非背稿|不像背[稿诵]|非背稿|像自然交流", "更像念稿", body)
    if not facts:
        return body
    lead = "实测：" + "；".join(facts) + "。"
    return lead + body


def _words(value: str) -> tuple[str, ...]:
    return tuple(WORD_PATTERN.findall(value.casefold().replace("’", "'")))


def _example_phrases(example: str) -> list[tuple[str, ...]]:
    """English quotes only. A Chinese gloss or an ellipsis is not part of the quote."""
    text = str(example or "").strip()
    text = re.split(r"\s*(?:—|–|——)\s*", text, maxsplit=1)[0]
    text = re.split(r"[\u4e00-\u9fff]", text, maxsplit=1)[0]
    phrases = []
    for part in re.split(r"(?:\.{3}|…)", text):
        phrase = _words(part)
        if 2 <= len(phrase) <= 25 and phrase not in phrases:
            phrases.append(phrase)
    return phrases


def _has_level_three_evidence(examples: object, words: tuple[str, ...], required: int) -> bool:
    if not isinstance(examples, list):
        return False

    # Find short excerpts in transcript order. Two examples must come from separate passages.
    matches = {}
    for example in examples:
        if not isinstance(example, str):
            continue
        for phrase in _example_phrases(example):
            if phrase in matches:
                continue
            matches[phrase] = [
                (start, start + len(phrase))
                for start in range(len(words) - len(phrase) + 1)
                if words[start:start + len(phrase)] == phrase
            ]
    passages = [spans for spans in matches.values() if spans]
    for excerpts in permutations(passages, required):
        previous_end = 0
        for spans in excerpts:
            next_end = next((end for start, end in spans if start >= previous_end), None)
            if next_end is None:
                break
            previous_end = next_end
        else:
            return True
    return False


def _coerce_observation(item: object) -> dict | None:
    """Accept a bare level when the model skips the explanation object."""
    if isinstance(item, bool):
        return None
    if isinstance(item, int):
        return {"level": item, "strength": "low", "note": "模型只给了等级，没有写理由。"}
    if not isinstance(item, dict):
        return None
    coerced = dict(item)
    level = coerced.get("level")
    if isinstance(level, str) and level.isdigit():
        coerced["level"] = int(level)
    note = coerced.get("note")
    if not isinstance(note, str) or not note.strip():
        coerced["note"] = "模型这次没有写下评分理由。"
    return coerced


_REPAIR_GAP = {
    "a", "an", "the", "then", "and", "or", "but", "to", "of", "in", "on",
    "uh", "um", "er", "hmm", "like", "just", "so", "i", "we", "it",
}
_DETERMINERS = {"a", "an", "the"}
_ADVERBS = {"really", "just", "also", "always", "never", "often", "still", "already", "actually", "indeed"}
_SINGULAR_SUBJECTS = {"he", "she", "it"}
_PLURAL_SUBJECTS = {"we", "you", "they"}
# Common verbs, not words from one script. Third-person form is the value.
_BASE_TO_THIRD = {
    "have": "has", "do": "does", "go": "goes", "want": "wants", "need": "needs",
    "make": "makes", "take": "takes", "give": "gives", "say": "says", "come": "comes",
    "look": "looks", "start": "starts", "seem": "seems", "keep": "keeps", "try": "tries",
    "ask": "asks", "use": "uses", "work": "works", "get": "gets", "know": "knows",
    "think": "thinks", "see": "sees", "feel": "feels", "show": "shows", "help": "helps",
    "find": "finds", "leave": "leaves", "call": "calls", "study": "studies",
    "carry": "carries", "become": "becomes", "tell": "tells",
}
_THIRD_TO_BASE = {third: base for base, third in _BASE_TO_THIRD.items()}
_A_BEFORE_CONSONANT_SOUND = {"university", "uniform", "union", "european", "one", "once", "used"}
_AN_BEFORE_VOWEL_SOUND = {"hour", "honest", "honor", "honour", "heir"}


def _inflection_pair(left: str, right: str) -> bool:
    if left == right or min(len(left), len(right)) < 4:
        return False
    short, long = (left, right) if len(left) <= len(right) else (right, left)
    if not long.startswith(short):
        return False
    return long[len(short):] in {"s", "es", "ed", "d", "ing"}


def _inflection_repairs(words: tuple[str, ...]) -> int:
    """A restart still in the script, such as 'improve, then improves'.

    A noun used once in the singular and once in the plural is not a repair
    when either word sits after a, an, or the.
    """
    count = 0
    last_repair_end = -1
    for index, word in enumerate(words):
        for other_at in range(index + 1, min(index + 4, len(words))):
            other = words[other_at]
            if not _inflection_pair(word, other):
                continue
            between = words[index + 1:other_at]
            if any(token not in _REPAIR_GAP for token in between):
                continue
            if index > 0 and words[index - 1] in _DETERMINERS:
                continue
            if words[other_at - 1] in _DETERMINERS:
                continue
            if {word, other} == {"use", "used"} and "to" in between:
                continue
            # Count a chain of adjacent restarts once.
            if index > last_repair_end:
                count += 1
            last_repair_end = max(last_repair_end, other_at)
            break
    return count


def _content_after(words: tuple[str, ...], index: int) -> int | None:
    cursor = index
    while cursor < len(words) and words[cursor] in _ADVERBS:
        cursor += 1
    if cursor >= len(words):
        return None
    return cursor


def _agreement_errors(words: tuple[str, ...]) -> int:
    """he/she/it + base verb, or I/we/you/they + a third-person verb."""
    count = 0
    for index, word in enumerate(words):
        verb_at = _content_after(words, index + 1)
        if verb_at is None:
            continue
        verb = words[verb_at]
        # Singular 'were' can express a hypothetical, as in 'If I were you'.
        if word in _SINGULAR_SUBJECTS:
            if verb in _BASE_TO_THIRD or verb == "are":
                count += 1
        elif word == "i":
            if verb in _THIRD_TO_BASE or verb in {"is", "are"}:
                count += 1
        elif word in _PLURAL_SUBJECTS:
            if verb in _THIRD_TO_BASE or verb in {"is", "was"}:
                count += 1
    return count


def _article_errors(words: tuple[str, ...]) -> int:
    count = 0
    for index, word in enumerate(words[:-1]):
        nxt = words[index + 1]
        if word == "a" and (nxt in _AN_BEFORE_VOWEL_SOUND or (nxt[:1] in "aeio" and nxt not in _A_BEFORE_CONSONANT_SOUND)):
            count += 1
        if word == "an" and nxt[:1] not in "aeiou" and nxt not in _AN_BEFORE_VOWEL_SOUND:
            count += 1
    return count


# A spelling suffix alone would catch base verbs such as 'succeed' and 'proceed'.
_PAST_AFTER_DID = {
    "asked", "called", "changed", "checked", "compared", "explained", "finished",
    "helped", "learned", "looked", "needed", "opened", "started", "stopped",
    "talked", "tried", "used", "waited", "wanted", "worked",
}


_SUBJECT_PRONOUNS = _SINGULAR_SUBJECTS | _PLURAL_SUBJECTS | {"i"}


def _did_plus_past_errors(words: tuple[str, ...]) -> int:
    count = 0
    for index, word in enumerate(words):
        if word not in {"did", "didn't"}:
            continue
        verb_at = _content_after(words, index + 1)
        # Require a nearby subject so an adjective in 'Did finished products pass?' is not a verb.
        if verb_at is not None and words[verb_at] in _SUBJECT_PRONOUNS:
            verb_at = _content_after(words, verb_at + 1)
        elif index == 0 or words[index - 1] not in _SUBJECT_PRONOUNS:
            continue
        if verb_at is not None and words[verb_at] in _PAST_AFTER_DID:
            count += 1
    return count


def _grammar_findings(text: str) -> list[tuple[str, int, int]]:
    """Return each detected issue with its occurrence count and point cost."""
    sentences = re.split(r"[.!?;:]+", text)
    clauses = [_words(clause) for sentence in sentences for clause in sentence.split(",")]
    return [
        ("同一词的两种词形还挨在一起", sum(_inflection_repairs(_words(sentence)) for sentence in sentences), 4),
        ("主谓不一致", sum(map(_agreement_errors, clauses)), 4),
        ("a/an 用错", sum(map(_article_errors, clauses)), 2),
        ("did 后面又用了过去式", sum(map(_did_plus_past_errors, clauses)), 4),
    ]


_CLAUSE_MARKERS = {
    "although": "although", "though": "although", "because": "because", "if": "if",
    "when": "when", "while": "while", "unless": "unless", "before": "before",
    "after": "after", "until": "until", "whether": "whether", "which": "which",
    "who": "who", "instead": "instead", "but": "but", "however": "however",
}


def _grammar_examples_vary(examples: object) -> bool:
    """True when two quotes use different sentence shapes, not two plain clauses."""
    if not isinstance(examples, list):
        return False
    shapes = []
    for example in examples:
        if not isinstance(example, str):
            continue
        for phrase in _example_phrases(example):
            shapes.append(frozenset(_CLAUSE_MARKERS[word] for word in phrase if word in _CLAUSE_MARKERS))
    for index, left in enumerate(shapes):
        for right in shapes[index + 1:]:
            if left != right and (left or right):
                return True
    return False


def _observations(
    data: object, keys: tuple[str, ...], points: tuple[tuple[int, int, int], ...],
    top_level_words: tuple[str, ...], required: int, ceilings: dict[str, int] | None = None,
    strength_caps: dict[str, str] | None = None, cap_notes: dict[str, str] | None = None,
    always_notes: dict[str, str] | None = None,
) -> dict:
    if not isinstance(data, dict):
        return {}
    observations = {}
    for key in keys:
        item = _coerce_observation(data.get(key))
        if item is None:
            continue
        level, note = item.get("level"), item.get("note")
        if type(level) is not int or not 0 <= level < len(points) or not isinstance(note, str) or not note.strip():
            continue
        strength = item.get("strength")
        if strength not in STRENGTHS:
            strength = "mid"
        asked_level = level
        capped = False
        variety_note = ""
        if level == 3:
            examples = item.get("examples")
            if not _has_level_three_evidence(examples, top_level_words, required):
                level = 2
                capped = True
                variety_note = "摘录对不上确认稿里的原句，没有记成 3 级。"
                if strength == "high":
                    strength = "mid"
            elif key == "grammar" and not _grammar_examples_vary(examples):
                level = 2
                capped = True
                variety_note = "两段摘录没有不同的句式，语法停在 2 级。"
                if strength == "high":
                    strength = "mid"
            elif strength == "high" and not _has_level_three_evidence(examples, top_level_words, required + 1):
                strength = "mid"
        ceiling = (ceilings or {}).get(key, 3)
        if level > ceiling:
            level = ceiling
            capped = True
        strength_cap = (strength_caps or {}).get(key)
        if strength_cap == "mid" and strength == "high":
            strength = "mid"
            capped = True
        if variety_note and level < 2:
            variety_note = ""
        pieces = [note.strip()]
        if variety_note:
            pieces.append(variety_note)
        if asked_level > level and (cap_notes or {}).get(key):
            pieces.append(cap_notes[key])
        if (always_notes or {}).get(key):
            pieces.append(always_notes[key])
        observations[key] = {
            "level": level,
            "points": points[level][STRENGTHS.index(strength)],
            "note": " ".join(pieces),
            "capped": capped,
            "asked_level": asked_level,
        }
    return observations


def _pace_points(wpm: float, low: int, high: int | None, long_pause_count: object) -> int:
    if wpm < low:
        gap = low - wpm
    elif high is not None and wpm > high:
        gap = wpm - high
    else:
        gap = 0
    if gap == 0:
        return 100 if long_pause_count == 0 else 90
    return max(0, round(90 - (gap / 10.0) * 8))


def apply_scores(
    report: dict,
    acoustics: dict,
    transcript: str,
    target_speed: str,
    target_minutes: float | None = None,
    spoken_transcript: str | None = None,
) -> dict:
    duration = float(acoustics.get("duration_s") or 0)
    speech = float(acoustics.get("speech_s") or 0)
    words = len(transcript.split())
    spoken = spoken_transcript if spoken_transcript is not None else transcript
    evidence = report.get("rubric_observations")
    evidence = evidence if isinstance(evidence, dict) else {}
    minutes = target_minutes if target_minutes is not None else acoustics.get("target_minutes")
    try:
        minutes = float(minutes) if minutes is not None else None
    except (TypeError, ValueError):
        minutes = None
    findings = [finding for finding in _grammar_findings(transcript) if finding[1]]
    issues = [label for label, _, _ in findings]
    ceilings = rubric_ceilings(acoustics, minutes)
    flat = _is_flat_pitch(acoustics)
    cap_notes = {
        "development": "录音短于目标时长的 60%，只压「关键内容讲透」。" if _is_short_take(acoustics, minutes) else "",
    }
    always_notes = {"clarity": _pitch_measurement_note(acoustics)} if flat else None
    confirmed_words = _words(transcript)
    can_score_language = speech >= 1 and len(transcript.split()) >= 5
    clarity = _observations(
        evidence, ("clarity",), LANGUAGE_SCORES, confirmed_words, required=2,
        ceilings=ceilings,
        strength_caps={"clarity": "mid"} if flat else None,
        always_notes=always_notes,
    ) if can_score_language else {}
    grammar = _observations(
        evidence, ("grammar",), LANGUAGE_SCORES, confirmed_words, required=2,
        ceilings=ceilings,
    ) if can_score_language else {}
    grammar_row = grammar.get("grammar")
    if grammar_row and findings:
        details = "、".join(f"{label}（{count} 处）" for label, count, _ in findings)
        grammar_row["note"] += f" 确认稿里还有语法问题：{details}。"
        # Levels 0 and 1 already account for substantial grammar problems.
        if grammar_row["level"] >= 2:
            deduction = min(12, sum(count * cost for _, count, cost in findings))
            grammar_row["base_points"] = grammar_row["points"]
            grammar_row["deduction"] = deduction
            grammar_row["points"] -= deduction
    language = {**clarity, **grammar}
    structure = _observations(
        evidence.get("structure"), STRUCTURE_ITEMS, STRUCTURE_SCORES, confirmed_words, required=1,
        ceilings=ceilings, cap_notes=cap_notes,
    )

    low, high = pace_target(target_speed)
    actual_wpm = round(words * 60 / duration, 1) if duration > 0 and words else None
    articulation = acoustics.get("articulation_wpm")
    if not isinstance(articulation, (int, float)) and speech > 0 and words:
        articulation = round(words * 60 / speech, 1)
    long_pauses = acoustics.get("long_pause_count")
    pace_score = None
    if actual_wpm is not None and low is not None and duration >= 15 and words >= 20 and speech >= 1:
        pace_score = _pace_points(actual_wpm, low, high, long_pauses)

    report["scores"] = {
        "clarity_score": language.get("clarity", {}).get("points"),
        "grammar_score": language.get("grammar", {}).get("points"),
        "fluency_score": pace_score,
        "structure_score": round(sum(item["points"] for item in structure.values()) / len(STRUCTURE_ITEMS))
        if len(structure) == len(STRUCTURE_ITEMS) else None,
    }
    source = "audio_llm"
    if report.get("mode") == "local_demo_no_key":
        source = "offline_demo_rubric" if evidence else "local_measurements"
    structure_gap = "ok" if len(structure) == len(STRUCTURE_ITEMS) else "model_incomplete"
    edited = " ".join(spoken.split()) != " ".join(transcript.split())
    report["scoring"] = {
        "version": RUBRIC_VERSION,
        "source": source,
        "language": language,
        "structure": structure,
        "structure_gap": structure_gap,
        "grammar_basis": "confirmed",
        "spoken_inflection_slip": bool(issues),
        "grammar_issues": issues,
        "revised_script_note": "语法按第一轮确认稿。已经改掉的口误不计。" if edited else "",
        "pace": {
            "wpm": actual_wpm,
            "articulation_wpm": articulation if isinstance(articulation, (int, float)) else None,
            "long_pause_count": long_pauses if isinstance(long_pauses, int) else None,
            "low": low,
            "high": high,
        },
        "ceilings": ceilings,
    }
    return report
