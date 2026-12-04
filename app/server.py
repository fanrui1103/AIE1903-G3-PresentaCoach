"""Local HTTP server for PresentaCoach (AIE1903 Group 3 Final Project)."""
import json
import io
import mimetypes
import re
import socket
import time
from dataclasses import dataclass
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import soundfile as sf

from acoustic_metrics import (
    analyze_acoustics,
    assess_audio_quality,
    delivery_clip_bounds,
    load_mono_16k,
    slice_wav_bytes,
)
from alignment import compare_script_to_transcript, phrase_time, word_match_score
from cloud_clients import (
    _locate_flag_time,
    step1_transcribe_and_check,
    step2_analyze_with_audio_llm,
    synthesize_tts_clip,
    transcribe_playback_clip,
)
from pptx_parser import parse_pptx_bytes
from config import (
    HOST,
    MIDTERM_ENG_SAMPLE,
    PORT,
    RECORDINGS_DIR,
    RESULTS_DIR,
    STATIC_DIR,
    TTS_CACHE_DIR,
    ensure_dirs,
    get_api_key,
    get_model_names,
)

HISTORY_FILE = RESULTS_DIR / "practice_history.jsonl"


def _load_history(limit: int = 20) -> list[dict]:
    if not HISTORY_FILE.is_file():
        return []
    items: list[dict] = []
    for line in HISTORY_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            items.append(json.loads(line))
        except Exception:
            continue
    items.reverse()
    return items[:limit]


def _append_history(entry: dict) -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    with HISTORY_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _safe_name(name: str, default: str = "rehearsal.wav") -> str:
    base = Path(name or "").name
    if not base.lower().endswith(".wav"):
        base = base + ".wav"
    keep = "".join(ch for ch in base if ch.isalnum() or ch in ("-", "_", "."))
    if not keep.endswith(".wav") or keep == ".wav":
        keep = default
    return keep


def _resolve_audio_path(audio_id: str) -> Path | None:
    audio_id = unquote(audio_id or "")
    if audio_id == "__midterm_eng__":
        return MIDTERM_ENG_SAMPLE if MIDTERM_ENG_SAMPLE.is_file() else None
    safe = _safe_name(audio_id, "")
    if not safe:
        return None
    p = RECORDINGS_DIR / safe
    if p.parent == RECORDINGS_DIR and p.is_file():
        return p
    return None


def _spoken_words(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+(?:'[^\W_]+)*", text.casefold().replace("’", "'")))


@dataclass(frozen=True)
class FormFile:
    filename: str
    data: bytes


class FormData:
    def __init__(self) -> None:
        self._fields: dict[str, list[str | FormFile]] = {}

    def add_field(self, name: str, value: str) -> None:
        self._fields.setdefault(name, []).append(value)

    def add_file(self, name: str, filename: str, data: bytes) -> None:
        self._fields.setdefault(name, []).append(FormFile(filename, data))

    def getfirst(self, name: str, default: str | None = None) -> str | None:
        values = self._fields.get(name)
        if not values:
            return default
        first = values[0]
        return first if isinstance(first, str) else default

    def getfile(self, name: str) -> FormFile | None:
        return next((value for value in self._fields.get(name, []) if isinstance(value, FormFile)), None)


def _delivery_demo(
    item: dict, transcript: str, segments: list[dict], wav_path: Path,
    *, verify: bool, word_timings: list[dict] | None = None,
) -> tuple[str, tuple[float, float] | None, bool]:
    """Prefer a verified comparison, with a pause-bounded clip for reference."""
    phrase = str(item.get("phrase") or "")
    demo = str(item.get("suggested_break") or phrase)
    hint = float(item["start_s"]) if item.get("start_s") is not None else None
    phrase_words = _spoken_words(phrase)
    spoken_transcript = _spoken_words(transcript)
    spoken_segments = [{**segment, "text": _spoken_words(segment.get("text") or "")} for segment in segments]
    candidates = [demo]
    anchor = (
        phrase_time(phrase, word_timings or [], hint)
        or _locate_flag_time(phrase_words, spoken_transcript, spoken_segments, hint)
    )
    if anchor:
        candidates.extend(
            segment["text"] for segment in segments
            if float(segment["start_s"]) <= anchor[0] < float(segment["end_s"])
            and segment.get("text")
        )
    checked = set()
    reference = (demo, None, False)
    audio, sample_rate = load_mono_16k(wav_path)
    for candidate in candidates:
        spoken_candidate = _spoken_words(candidate)
        if (
            len(spoken_candidate.split()) < 2
            or not phrase_words
            or f" {phrase_words} " not in f" {spoken_candidate} "
            or spoken_candidate in checked
        ):
            continue
        checked.add(spoken_candidate)
        loc = (
            phrase_time(candidate, word_timings or [], hint)
            or _locate_flag_time(spoken_candidate, spoken_transcript, spoken_segments, hint)
        )
        if not loc:
            continue
        bounds = delivery_clip_bounds(audio, sample_rate, *loc)
        if not bounds:
            continue
        if reference[1] is None:
            reference = (candidate, bounds, False)
        if not verify:
            break
        try:
            heard = transcribe_playback_clip(slice_wav_bytes(wav_path, *bounds, delivery=True))
        except Exception as exc:
            print(f"Could not verify delivery clip: {type(exc).__name__}", flush=True)
            break
        if _spoken_words(heard) == spoken_candidate:
            return candidate, bounds, True
    return reference


def _quote_location(
    text: str,
    confirmed_text: str,
    segments: list[dict],
    word_timings: list[dict],
    hint_s: float | None = None,
) -> tuple[float, float] | None:
    return (
        phrase_time(text, word_timings, hint_s)
        or _locate_flag_time(_spoken_words(text), _spoken_words(confirmed_text), segments, hint_s)
    )


def _audio_slice_url(
    audio_id: str,
    bounds: tuple[float, float] | None,
    *,
    delivery: bool = False,
) -> str:
    if not bounds:
        return ""
    start_s, end_s = bounds
    suffix = "&delivery=1" if delivery else ""
    clip_start = start_s if delivery else max(0.0, start_s - 0.08)
    clip_end = end_s if delivery else end_s + 0.18
    return (
        f"/slice-audio?file={audio_id}&start={clip_start:.2f}"
        f"&end={clip_end:.2f}{suffix}"
    )


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        print(self.address_string(), fmt % args, flush=True)

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj: dict) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send(code, raw, "application/json; charset=utf-8")

    def _parse_multipart_form(self) -> FormData:
        form = FormData()
        ctype = self.headers.get("Content-Type", "")
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            return form
        if length <= 0 or ctype.partition(";")[0].strip().lower() != "multipart/form-data":
            return form
        raw = self.rfile.read(length)
        if not raw:
            return form
        try:
            message = BytesParser(policy=policy.default).parsebytes(
                b"Content-Type: " + ctype.encode("latin-1") + b"\r\nMIME-Version: 1.0\r\n\r\n" + raw
            )
        except Exception:
            return form
        if not message.is_multipart():
            return form
        for part in message.iter_parts():
            name = part.get_param("name", header="content-disposition")
            filename = part.get_filename()
            payload = part.get_payload(decode=True) or b""
            if name is None:
                continue
            if filename is not None:
                form.add_file(name, filename, payload)
            else:
                charset = part.get_content_charset() or "utf-8"
                try:
                    value = payload.decode(charset, errors="replace")
                except LookupError:
                    value = payload.decode("utf-8", errors="replace")
                form.add_field(name, value)
        return form

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path in ("/", "/index.html", "/PR3COACH.com", "/PR3COACH.com/"):
            html_path = STATIC_DIR / "index.html"
            self._send(200, html_path.read_bytes(), "text/html; charset=utf-8")
            return

        if path.startswith("/static/"):
            relative_path = path.removeprefix("/static/")
            candidate = (STATIC_DIR / relative_path).resolve()
            static_root = STATIC_DIR.resolve()
            if candidate != static_root and static_root not in candidate.parents:
                self._json(404, {"error": "not found"})
                return
            if not candidate.is_file():
                self._json(404, {"error": "not found"})
                return
            ctype = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
            self._send(200, candidate.read_bytes(), ctype)
            return

        if path == "/api/status":
            files = sorted(
                [p.name for p in RECORDINGS_DIR.glob("*.wav") if p.is_file()],
                reverse=True,
            )[:20]
            self._json(
                200,
                {
                    "api_ready": bool(get_api_key()),
                    "models": get_model_names(),
                    "has_demo_sample": MIDTERM_ENG_SAMPLE.is_file(),
                    "recordings": files,
                    "history_count": len(_load_history(100)),
                },
            )
            return

        if path == "/api/history":
            self._json(200, {"items": _load_history(20)})
            return

        if path == "/sample-audio/eng_demo":
            if not MIDTERM_ENG_SAMPLE.is_file():
                self._json(404, {"error": "demo sample not found"})
                return
            self._send(200, MIDTERM_ENG_SAMPLE.read_bytes(), "audio/wav")
            return

        if path.startswith("/recording-audio/"):
            audio_id = path.rsplit("/", 1)[-1]
            wav_path = _resolve_audio_path(audio_id)
            if wav_path is None:
                self._json(404, {"error": "recording not found"})
                return
            self._send(200, wav_path.read_bytes(), "audio/wav")
            return

        if path == "/slice-audio":
            qs = parse_qs(parsed.query)
            audio_id = (qs.get("file") or [""])[0]
            wav_path = _resolve_audio_path(audio_id)
            if wav_path is None:
                self._json(404, {"error": "audio not found"})
                return
            try:
                start_s = float((qs.get("start") or ["0"])[0])
                end_s = float((qs.get("end") or ["1"])[0])
                seg = slice_wav_bytes(wav_path, start_s, end_s, delivery=qs.get("delivery") == ["1"])
            except Exception as exc:
                self._json(400, {"error": str(exc)})
                return
            self._send(200, seg, "audio/wav")
            return

        if path.startswith("/tts-audio/"):
            fname = Path(path.rsplit("/", 1)[-1]).name
            p = TTS_CACHE_DIR / fname
            if p.parent != TTS_CACHE_DIR or not p.is_file():
                self._json(404, {"error": "tts clip not found"})
                return
            ctype = "audio/mpeg" if fname.endswith(".mp3") else "audio/wav"
            self._send(200, p.read_bytes(), ctype)
            return

        self._json(404, {"error": "not found"})

    def do_POST(self) -> None:
        path = urlparse(self.path).path

        if path == "/api/parse_pptx":
            form = self._parse_multipart_form()
            upload = form.getfile("pptx")
            if upload is None:
                self._json(400, {"error": "missing pptx file"})
                return
            raw = upload.data
            if not raw:
                self._json(400, {"error": "empty pptx file"})
                return
            try:
                parsed_ppt = parse_pptx_bytes(raw)
            except Exception as exc:
                self._json(400, {"error": f"could not parse .pptx: {exc}"})
                return
            self._json(200, parsed_ppt)
            return

        if path == "/api/step1_transcribe":
            form = self._parse_multipart_form()
            topic = str(form.getfirst("topic") or "")
            target_minutes = float(form.getfirst("target_minutes") or 5.0)
            keywords = str(form.getfirst("keywords") or "")
            ppt_outline = str(form.getfirst("ppt_outline") or "")
            sample_key = str(form.getfirst("sample_key") or "")
            existing_audio_id = str(form.getfirst("existing_audio_id") or "")
            locale = str(form.getfirst("locale") or "zh-Hans")
            script_text = str(form.getfirst("script_text") or "")

            if sample_key == "eng_demo":
                if not MIDTERM_ENG_SAMPLE.is_file():
                    self._json(404, {"error": "demo sample missing"})
                    return
                audio_id = "__midterm_eng__"
                wav_path = MIDTERM_ENG_SAMPLE
            elif existing_audio_id:
                wav_path = _resolve_audio_path(existing_audio_id)
                if wav_path is None:
                    self._json(404, {"error": "saved audio not found"})
                    return
                audio_id = _safe_name(existing_audio_id)
            else:
                upload = form.getfile("audio")
                if upload is None:
                    self._json(400, {"error": "missing audio file"})
                    return
                raw = upload.data
                if not raw:
                    self._json(400, {"error": "empty audio"})
                    return
                ts = time.strftime("%Y%m%d_%H%M%S")
                orig_name = upload.filename or "live.wav"
                audio_id = _safe_name(f"{ts}_{orig_name}")
                wav_path = RECORDINGS_DIR / audio_id
                try:
                    # Normalize uploaded audio to 16 kHz mono WAV so all downstream tools align cleanly
                    x, sr = load_mono_16k(raw)
                    sf.write(str(wav_path), x, sr)
                except Exception as exc:
                    self._json(400, {"error": f"could not decode audio (please upload WAV): {exc}"})
                    return

            try:
                acoustics = analyze_acoustics(wav_path)
                asr_out = step1_transcribe_and_check(
                    wav_path=wav_path,
                    acoustics=acoustics,
                    topic=topic,
                    target_minutes=target_minutes,
                    keywords=keywords,
                    ppt_outline=ppt_outline,
                    locale=locale,
                    script_text=script_text,
                )
            except Exception as exc:
                self._json(500, {"error": str(exc)})
                return

            self._json(
                200,
                {
                    "audio_id": audio_id,
                    "audio_url": (
                        "/sample-audio/eng_demo"
                        if audio_id == "__midterm_eng__"
                        else f"/recording-audio/{audio_id}"
                    ),
                    "acoustics": acoustics,
                    "asr": asr_out,
                },
            )
            return

        if path == "/api/upload_audio":
            form = self._parse_multipart_form()
            item = form.getfile("audio")
            if item is None or not item.data:
                self._json(400, {"error": "missing audio file"})
                return
            try:
                x, sr = load_mono_16k(item.data)
                quality = assess_audio_quality(x, sr)
                ts = time.strftime("%Y%m%d_%H%M%S")
                orig_name = item.filename or "project.wav"
                audio_id = _safe_name(f"{ts}_{orig_name}")
                wav_path = RECORDINGS_DIR / audio_id
                sf.write(str(wav_path), x, sr)
            except Exception as exc:
                self._json(400, {"error": f"could not save audio: {exc}"})
                return
            self._json(
                200,
                {
                    "audio_id": audio_id,
                    "audio_url": f"/recording-audio/{audio_id}",
                    "audio_quality": quality,
                },
            )
            return

        if path == "/api/step2_analyze":
            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(length)
            try:
                req = json.loads(raw_body.decode("utf-8"))
            except Exception as exc:
                self._json(400, {"error": f"invalid JSON: {exc}"})
                return

            audio_id = str(req.get("audio_id") or "")
            wav_path = _resolve_audio_path(audio_id)
            if wav_path is None:
                self._json(404, {"error": "audio_id not found"})
                return

            try:
                acoustics = analyze_acoustics(wav_path)
                confirmed_text = str(req.get("confirmed_transcript") or "")
                segments = list(req.get("segments") or [])
                word_timings = list(req.get("words") or [])
                if not word_timings:
                    word_timings = [
                        word
                        for segment in segments
                        for word in (segment.get("words") or [])
                    ]
                tts_voice = str(req.get("tts_voice") or "female").strip()
                word_count = len([w for w in confirmed_text.split() if w.strip()])
                dur_s = float(acoustics.get("duration_s") or 0.0)
                speech_s = float(acoustics.get("speech_s") or 0.0)
                acoustics["word_count"] = word_count
                acoustics["actual_wpm"] = round(word_count / (dur_s / 60.0), 1) if dur_s > 0 else 0.0
                acoustics["articulation_wpm"] = round(word_count / (speech_s / 60.0), 1) if speech_s > 0 else 0.0

                target_speed = str(req.get("target_speed") or "自然适中 (约 130–160 词/分)")
                target_minutes = float(req.get("target_minutes") or 5.0)
                locale = str(req.get("locale") or "zh-Hans")
                wpm = acoustics["actual_wpm"]
                target_s = target_minutes * 60.0
                if locale == "en":
                    if wpm <= 0:
                        pace_verdict = "No usable English words were detected, so pace cannot be evaluated."
                    elif "偏慢" in target_speed:
                        pace_verdict = (
                            f"Measured {wpm} wpm (in the slower-and-clearer range)."
                            if wpm <= 135
                            else f"Measured {wpm} wpm (slightly faster than the slower target; slow down around key concepts)."
                        )
                    elif "紧凑" in target_speed:
                        pace_verdict = (
                            f"Measured {wpm} wpm (compact and energetic)."
                            if wpm >= 150
                            else f"Measured {wpm} wpm (slow for a pitch; aim for 155–175 wpm)."
                        )
                    elif wpm < 120:
                        pace_verdict = f"Measured {wpm} wpm (slow overall; speed up slightly to avoid overtime)."
                    elif wpm > 170:
                        pace_verdict = f"Measured {wpm} wpm (fast; breathe between sentences so the audience can follow)."
                    else:
                        pace_verdict = f"Measured {wpm} wpm (a natural on-stage pace)."
                    if target_s > 0 and dur_s < target_s * 0.6:
                        pace_verdict += (
                            f" This take is only {dur_s:.0f}s and needs more content for a "
                            f"{target_minutes:g}-minute target."
                        )
                    elif target_s > 0 and dur_s > target_s * 1.15:
                        pace_verdict += (
                            f" This take is {dur_s:.0f}s and exceeds the "
                            f"{target_minutes:g}-minute target, so trim it."
                        )
                else:
                    if wpm <= 0:
                        pace_verdict = "未检测到有效英文词数，无法评估语速。"
                    elif "偏慢" in target_speed:
                        pace_verdict = (
                            f"实测 {wpm} 词/分（符合偏慢清晰节奏）"
                            if wpm <= 135
                            else f"实测 {wpm} 词/分（略快于偏慢目标，关键概念处可再放慢）"
                        )
                    elif "紧凑" in target_speed:
                        pace_verdict = (
                            f"实测 {wpm} 词/分（紧凑有冲劲）"
                            if wpm >= 150
                            else f"实测 {wpm} 词/分（偏慢，路演建议提速到 155–175 词/分）"
                        )
                    elif wpm < 120:
                        pace_verdict = f"实测 {wpm} 词/分（整体偏慢，容易拖超时，建议略微加快）"
                    elif wpm > 170:
                        pace_verdict = f"实测 {wpm} 词/分（语速偏快，听众可能跟不上重点，记得句间换气）"
                    else:
                        pace_verdict = f"实测 {wpm} 词/分（处于上台自然舒适区间）"
                    if target_s > 0 and dur_s < target_s * 0.6:
                        pace_verdict += f"；本次仅 {dur_s:.0f}s，距离 {target_minutes:g} 分钟目标还差较多内容"
                    elif target_s > 0 and dur_s > target_s * 1.15:
                        pace_verdict += f"；本次已达 {dur_s:.0f}s，超过 {target_minutes:g} 分钟目标上限，需删减"
                acoustics["pace_verdict"] = pace_verdict

                ppt_outline = str(req.get("ppt_outline") or "")
                script_text = str(req.get("script_text") or "")
                report = step2_analyze_with_audio_llm(
                    wav_path=wav_path,
                    acoustics=acoustics,
                    raw_transcript=str(req.get("raw_transcript") or ""),
                    confirmed_transcript=confirmed_text,
                    user_corrections=list(req.get("user_corrections") or []),
                    topic=str(req.get("topic") or ""),
                    audience=str(req.get("audience") or ""),
                    target_minutes=target_minutes,
                    style_goal=str(req.get("style_goal") or ""),
                    keywords=str(req.get("keywords") or ""),
                    target_speed=target_speed,
                    ppt_outline=ppt_outline,
                    locale=locale,
                    script_text=script_text,
                )

                # Attach original slice URL + TTS standard audio URL for flagged words & phrases
                for item in report.get("pronunciation_flags", []):
                    hint_s = (
                        float(item["start_s"])
                        if item.get("start_s") is not None
                        else None
                    )
                    loc = _quote_location(
                        str(item.get("word") or ""), confirmed_text, segments,
                        word_timings, hint_s,
                    )
                    if loc:
                        item["start_s"], item["end_s"] = round(loc[0], 2), round(loc[1], 2)
                    s = float(item.get("start_s", 0.0))
                    e = float(item.get("end_s", s + 0.8))
                    item["orig_slice_url"] = _audio_slice_url(
                        audio_id, (s, e), delivery=False
                    )
                    matched_word = next(
                        (
                            word
                            for word in word_timings
                            if abs(float(word.get("start_s") or 0.0) - s) <= 0.12
                        ),
                        next(
                            (
                                word
                                for word in word_timings
                                if str(word.get("normalized") or "").casefold()
                                == _spoken_words(str(item.get("word") or ""))
                            ),
                            None,
                        ),
                    )
                    item["evidence"] = {
                        "start_s": round(s, 3),
                        "end_s": round(e, 3),
                        "asr_confidence": (matched_word or {}).get("confidence"),
                        "uncertain": bool((matched_word or {}).get("uncertain")),
                        "audio_quality_score": (acoustics.get("quality") or {}).get("score"),
                        "source": "word-timing + Audio-LLM pronunciation assessment",
                    }
                    tts_info = synthesize_tts_clip(
                        str(item.get("word") or ""), prefix="word", voice=tts_voice
                    )
                    item["tts"] = tts_info

                for item in report.get("delivery_flags", []):
                    demo, loc, verified = _delivery_demo(
                        item, confirmed_text, segments, wav_path,
                        verify=req.get("verify_delivery_audio") is True,
                        word_timings=word_timings,
                    )
                    item["orig_slice_url"] = ""
                    item["orig_clip_verified"] = verified
                    item["orig_audio_url"] = (
                        "/sample-audio/eng_demo" if audio_id == "__midterm_eng__"
                        else f"/recording-audio/{audio_id}"
                    )
                    item["suggested_break"] = demo
                    if loc:
                        item["start_s"], item["end_s"] = loc
                        item["orig_slice_url"] = (
                            _audio_slice_url(audio_id, loc, delivery=True)
                        )
                    item["tts"] = synthesize_tts_clip(demo, prefix="phrase", voice=tts_voice)

                for section in report.get("script_sections", []):
                    loc = _quote_location(
                        str(section.get("original") or ""),
                        confirmed_text,
                        segments,
                        word_timings,
                    )
                    section["orig_slice_url"] = _audio_slice_url(
                        audio_id, loc, delivery=False
                    )

                for note in report.get("grammar_notes", []):
                    loc = _quote_location(
                        str(note.get("original") or ""),
                        confirmed_text,
                        segments,
                        word_timings,
                    )
                    note["orig_slice_url"] = _audio_slice_url(
                        audio_id, loc, delivery=False
                    )

                for field in ("structure_flags", "strength_flags"):
                    for item in report.get(field, []):
                        loc = _quote_location(
                            str(item.get("phrase") or ""),
                            confirmed_text,
                            segments,
                            word_timings,
                        )
                        item["orig_slice_url"] = _audio_slice_url(
                            audio_id, loc, delivery=False
                        )

                report["acoustics"] = acoustics
                report["audio_id"] = audio_id
                report["audio_quality"] = acoustics.get("quality", {})
                report["intelligibility"] = req.get("intelligibility") or {}
                report["script_alignment"] = (
                    compare_script_to_transcript(script_text, confirmed_text)
                    if script_text
                    else req.get("script_alignment") or {}
                )
                report["words"] = word_timings
                report["word_alignment_source"] = str(
                    req.get("word_alignment_source") or ""
                )
                report["confirmed_transcript"] = str(req.get("confirmed_transcript") or "")

                history_entry = {
                    "id": f"{time.strftime('%Y%m%d_%H%M%S')}_{audio_id}",
                    "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "topic": str(req.get("topic") or "自动识别主题"),
                    "audio_id": audio_id,
                    "mode": report.get("mode", ""),
                    "duration_s": acoustics.get("duration_s", 0.0),
                    "speech_ratio": acoustics.get("speech_ratio", 0.0),
                    "actual_wpm": acoustics.get("actual_wpm", 0.0),
                    "long_pause_count": acoustics.get("long_pause_count", 0),
                    "f0_mean_hz": acoustics.get("f0_mean_hz"),
                    "f0_std_hz": acoustics.get("f0_std_hz"),
                    "scores": report.get("scores", {}),
                    "pronunciation_flag_count": len(report.get("pronunciation_flags", [])),
                    "top_priority": (report.get("summary", {}).get("top_two_priorities") or [""])[0],
                }
                _append_history(history_entry)
                report["history_entry"] = history_entry
            except Exception as exc:
                self._json(500, {"error": str(exc)})
                return

            self._json(200, report)
            return

        if path == "/api/practice_sentence":
            form = self._parse_multipart_form()
            audio_file = form.getfile("audio")
            target_text = str(form.getfirst("target_text") or "").strip()
            original_text = str(form.getfirst("original_text") or "").strip()
            requested_voice = str(form.getfirst("voice") or "female")
            if audio_file is None or not audio_file.data:
                self._json(400, {"error": "missing sentence audio"})
                return
            if not target_text:
                self._json(400, {"error": "missing target text"})
                return

            try:
                waveform, sample_rate = load_mono_16k(audio_file.data)
                quality = assess_audio_quality(waveform, sample_rate)
                wav_buffer = io.BytesIO()
                sf.write(wav_buffer, waveform, sample_rate, format="WAV")
                recognized = transcribe_playback_clip(wav_buffer.getvalue()) if get_api_key() else ""
                match = (
                    word_match_score(target_text, recognized)
                    if recognized
                    else {
                        "score": None,
                        "matched_words": 0,
                        "reference_words": len(_spoken_words(target_text).split()),
                        "spoken_words": [],
                    }
                )
                self._json(
                    200,
                    {
                        "ok": True,
                        "mode": "live_cloud_api" if get_api_key() else "offline_demo_no_asr",
                        "recognized_text": recognized,
                        "target_text": target_text,
                        "original_text": original_text,
                        "score": match["score"],
                        "matched_words": match["matched_words"],
                        "target_word_count": match["reference_words"],
                        "spoken_words": match["spoken_words"],
                        "audio_quality": quality,
                        "original_clip_url": str(form.getfirst("original_clip_url") or ""),
                        "tts": synthesize_tts_clip(
                            target_text,
                            prefix="sentence",
                            voice=requested_voice,
                        ),
                    },
                )
            except Exception as exc:
                self._json(500, {"error": str(exc)})
            return

        if path == "/api/tts":
            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(length)
            try:
                req = json.loads(raw_body.decode("utf-8"))
            except Exception as exc:
                self._json(400, {"error": f"invalid JSON: {exc}"})
                return
            text = str(req.get("text") or "").strip()
            if not text:
                self._json(400, {"error": "empty text"})
                return
            voice = str(req.get("voice") or "female").strip()
            self._json(200, synthesize_tts_clip(text, prefix="sec", voice=voice))
            return

        self._json(404, {"error": "not found"})


class PresentaCoachServer(ThreadingHTTPServer):
    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            # Windows can otherwise let two SO_REUSEADDR listeners serve the same port.
            self.allow_reuse_address = False
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def main() -> None:
    ensure_dirs()
    api_ready = bool(get_api_key())
    print("=== PR3COACH Server (AIE1903 Group 3) ===", flush=True)
    print("Cloud API configured:", api_ready, flush=True)
    print("Models:", get_model_names(), flush=True)
    print(f"Open in Chrome: http://pr3coach.localhost:{PORT}/", flush=True)
    print(f"Fallback URL: http://{HOST}:{PORT}/PR3COACH.com/", flush=True)
    print("Leave this window open. Ctrl+C to stop.", flush=True)
    with PresentaCoachServer((HOST, PORT), Handler) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
