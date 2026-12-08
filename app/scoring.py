"""Versioned scoring rules for presentation reports."""

import re
from itertools import permutations

RUBRIC_VERSION = "3.0"
LANGUAGE_SCORES = ((38, 44, 50), (56, 63, 70), (76, 82, 88), (93, 97, 100))
STRUCTURE_SCORES = ((0, 0, 0), (35, 49, 62), (72, 82, 89), (93, 97, 100))
STRENGTHS = ("low", "mid", "high")
STRUCTURE_ITEMS = ("focus", "flow", "development")
WORD_PATTERN = re.compile(r"\b[\w]+(?:['’][\w]+)*\b")

RUBRIC_INSTRUCTIONS = (
    "Score each rubric observation with an integer level 0 through 3 and a short note explaining "
    "what earns that level. Use null when evidence is insufficient. Level 2 means the criterion is "
    "met in ordinary delivery. Reserve level 3 for the distinct strengths described below. "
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
    "grammar: 0 = grammar errors obscure meaning; 1 = clear errors occur but meaning remains "
    "clear; 2 = wording is grammatically sound, including ordinary simple sentences; "
    "3 = accurate use of varied sentence constructions makes relationships between ideas clearer. "
    "For level 3, identify distinctly different constructions and what each one makes clearer. "
    "A series of correct everyday sentences usually fits level 2. "
    "Judge the confirmed transcript and accept usual spoken contractions and fragments.\n"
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
        return 160, None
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
        result += f" This take is {duration:.0f}s for a {target_minutes:g}-minute target." if locale == "en" else f"本次 {duration:.0f} 秒，目标 {target_minutes:g} 分钟。"
    elif target_seconds > 0 and duration > target_seconds * 1.15:
        result += f" This take exceeds the {target_minutes:g}-minute target." if locale == "en" else f"本次已超过 {target_minutes:g} 分钟目标。"
    return result


def _words(value: str) -> tuple[str, ...]:
    return tuple(WORD_PATTERN.findall(value.casefold().replace("’", "'")))


def _has_level_three_evidence(examples: object, words: tuple[str, ...], required: int) -> bool:
    if not isinstance(examples, list):
        return False

    # Find short excerpts in transcript order. Two examples must come from separate passages.
    matches = {}
    for example in examples:
        if not isinstance(example, str):
            continue
        phrase = _words(example)
        if not 2 <= len(phrase) <= 25 or phrase in matches:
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


def _observations(
    data: object, keys: tuple[str, ...], points: tuple[tuple[int, int, int], ...],
    top_level_words: tuple[str, ...], required: int,
) -> dict:
    if not isinstance(data, dict):
        return {}
    observations = {}
    for key in keys:
        item = data.get(key)
        if not isinstance(item, dict):
            continue
        level, note = item.get("level"), item.get("note")
        if type(level) is not int or not 0 <= level < len(points) or not isinstance(note, str) or not note.strip():
            continue
        strength = item.get("strength")
        if strength not in STRENGTHS:
            strength = "mid"
        if level == 3:
            examples = item.get("examples")
            if not _has_level_three_evidence(examples, top_level_words, required):
                level, strength = 2, "mid"
            elif strength == "high" and not _has_level_three_evidence(examples, top_level_words, required + 1):
                strength = "mid"
        observations[key] = {"level": level, "points": points[level][STRENGTHS.index(strength)], "note": note.strip()}
    return observations


def apply_scores(report: dict, acoustics: dict, transcript: str, target_speed: str) -> dict:
    duration = float(acoustics.get("duration_s") or 0)
    speech = float(acoustics.get("speech_s") or 0)
    words = len(transcript.split())
    evidence = report.get("rubric_observations")
    evidence = evidence if isinstance(evidence, dict) else {}
    long_enough = duration >= 30 and words >= 40
    top_level_words = _words(transcript) if long_enough else ()
    language = _observations(
        evidence, ("clarity", "grammar"), LANGUAGE_SCORES, top_level_words, required=2,
    ) if words >= 5 and speech >= 1 else {}
    structure = _observations(
        evidence.get("structure"), STRUCTURE_ITEMS, STRUCTURE_SCORES, top_level_words, required=1,
    ) if long_enough else {}

    low, high = pace_target(target_speed)
    actual_wpm = round(words * 60 / duration, 1) if duration > 0 and words else None
    pace_score = None
    if actual_wpm is not None and low is not None and duration >= 15 and words >= 20 and speech >= 1:
        difference = max(low - actual_wpm, actual_wpm - high if high is not None else 0, 0)
        pace_score = max(0, round(100 - difference))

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
    report["scoring"] = {
        "version": RUBRIC_VERSION,
        "source": source,
        "language": language,
        "structure": structure,
        "pace": {"wpm": actual_wpm, "low": low, "high": high},
    }
    return report
