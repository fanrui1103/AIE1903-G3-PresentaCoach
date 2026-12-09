"""List uncommon script words with dictionary IPA. This does not detect mispronunciation.

A word is shown only when it is still uncommon after two checks:

1. Six letters or fewer never count. That removes vague, messy, was, and kept.
2. The word, or the everyday word it comes from, is outside the 5,000 most
   common English words. putting returns to put, usually returns to usual,
   laziness returns to lazy. procrastination has no such everyday base, so it stays.
"""
import re
from pathlib import Path

import eng_to_ipa

_WORD = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")
_LIST = Path(__file__).with_name("data") / "common_5000.txt"
_SHORT = 6

_IRREGULAR = {
    "am": "be", "is": "be", "are": "be", "was": "be", "were": "be", "been": "be", "being": "be",
    "kept": "keep", "keeping": "keep",
    "putting": "put",
    "said": "say", "says": "say", "saying": "say",
    "went": "go", "gone": "go", "going": "go",
    "felt": "feel", "feeling": "feel",
    "made": "make", "making": "make",
    "took": "take", "taken": "take", "taking": "take",
    "got": "get", "gotten": "get", "getting": "get",
    "came": "come", "coming": "come",
    "thought": "think", "thinking": "think",
    "brought": "bring", "bringing": "bring",
    "bought": "buy", "buying": "buy",
    "taught": "teach", "teaching": "teach",
    "caught": "catch", "catching": "catch",
    "left": "leave", "leaving": "leave",
    "meant": "mean", "meaning": "mean",
    "heard": "hear", "hearing": "hear",
    "found": "find", "finding": "find",
    "told": "tell", "telling": "tell",
    "gave": "give", "given": "give", "giving": "give",
    "knew": "know", "known": "know", "knowing": "know",
    "saw": "see", "seen": "see", "seeing": "see",
    "became": "become", "becoming": "become",
    "began": "begin", "begun": "begin", "beginning": "begin",
    "did": "do", "done": "do", "doing": "do", "does": "do",
    "had": "have", "has": "have", "having": "have",
}


def _load_common() -> set[str]:
    words = set()
    if not _LIST.is_file():
        return words
    for line in _LIST.read_text(encoding="utf-8").splitlines():
        token = line.strip().casefold()
        if token and token.isalpha():
            words.add(token)
    return words


_COMMON = _load_common()


def _everyday(word: str) -> bool:
    return len(word) <= _SHORT or word in _COMMON


def _is_familiar(word: str) -> bool:
    key = word.casefold()
    if _everyday(key):
        return True
    base = _IRREGULAR.get(key)
    if base and _everyday(base):
        return True
    for suffix in ("ness", "ing", "ies", "ied", "ly", "ed", "es", "s"):
        if not key.endswith(suffix) or len(key) - len(suffix) < 3:
            continue
        stem = key[: -len(suffix)]
        candidates = [stem + "y"] if suffix in {"ies", "ied"} else [stem]
        if suffix in {"ing", "ed"}:
            candidates.append(stem + "e")
            if len(stem) >= 2 and stem[-1] == stem[-2]:
                candidates.append(stem[:-1])
        for candidate in candidates:
            mapped = _IRREGULAR.get(candidate, candidate)
            if _everyday(candidate) or _everyday(mapped):
                return True
    return False


def _ipa(word: str) -> str:
    converted = eng_to_ipa.convert(word)
    cleaned = str(converted or "").replace("*", "").strip()
    if not cleaned or cleaned.casefold() == word.casefold():
        return ""
    return cleaned


def pronunciation_watch(transcript: str, limit: int = 12) -> list[dict]:
    """Return uncommon words in spoken order, with American IPA from the CMU dictionary."""
    seen = set()
    items = []
    for match in _WORD.finditer(str(transcript or "")):
        word = match.group(0)
        key = word.casefold()
        if key in seen or _is_familiar(key):
            continue
        seen.add(key)
        ipa = _ipa(key)
        items.append({
            "word": word,
            "ipa": ipa,
            "source": "cmu" if ipa else "",
            "note": "日常高频词以外。这是词典里的美式读法，不是系统听出来的对错。" if ipa else "这本词典里没有这个词，只能听标准音。",
        })
        if len(items) >= limit:
            break
    return items
