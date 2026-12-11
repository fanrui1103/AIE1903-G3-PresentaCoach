"""Local HTTP server for PresentaCoach (AIE1903 Group 3 Final Project)."""
import io
import json
import mimetypes
import re
import socket
import time
from dataclasses import dataclass
from difflib import SequenceMatcher
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse
from uuid import uuid4

import soundfile as sf

from acoustic_metrics import analyze_acoustics, delivery_clip_bounds, load_mono_16k, slice_wav_bytes
from cloud_clients import (
    _locate_flag_time,
    _segment_bounds,
    forced_pronunciation_flags,
    merge_pronunciation_flags,
    step1_transcribe_and_check,
    step2_analyze_with_audio_llm,
    synthesize_tts_clip,
    transcribe_playback_clip,
)
from pptx_parser import parse_pptx_bytes
from scoring import pace_target, pace_verdict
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


def _finite_float(value, default=None):
    """Return a real number, or None when the form field is junk."""
    if value in (None, ""):
        value = default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def _dict_items(value) -> list[dict]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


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
    *, verify: bool,
) -> tuple[str, tuple[float, float] | None, bool]:
    """Prefer a verified comparison, with a pause-bounded clip for reference."""
    phrase = str(item.get("phrase") or "")
    demo = str(item.get("suggested_break") or phrase)
    hint = _finite_float(item.get("start_s"))
    phrase_words = _spoken_words(phrase)
    spoken_transcript = _spoken_words(transcript)
    spoken_segments = [{**segment, "text": _spoken_words(segment.get("text") or "")} for segment in segments]
    candidates = [demo]
    anchor = _locate_flag_time(phrase_words, spoken_transcript, spoken_segments, hint)
    if anchor:
        candidates.extend(
            segment["text"] for segment in segments
            if (span := _segment_bounds(segment)) and span[0] <= anchor[0] < span[1] and segment.get("text")
        )
    checked = set()
    reference = (demo, None, False)
    audio, sample_rate = load_mono_16k(wav_path)
    for candidate in candidates:
        words = _spoken_words(candidate)
        if len(words.split()) < 2 or not phrase_words or f" {phrase_words} " not in f" {words} " or words in checked:
            continue
        checked.add(words)
        loc = _locate_flag_time(words, spoken_transcript, spoken_segments, hint)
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
        if _spoken_words(heard) == words:
            return candidate, bounds, True
    return (demo, None, False) if verify else reference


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

    def _send_recording(self, path: Path) -> None:
        with path.open("rb") as audio:
            size = audio.seek(0, 2)
            start, end, status = 0, size - 1, 200
            byte_range = re.fullmatch(r"bytes=([0-9]{0,20})-([0-9]{0,20})", self.headers.get("Range", ""))
            if byte_range and any(byte_range.groups()):
                low, high = byte_range.groups()
                start = int(low) if low else max(0, size - int(high))
                if low and high:
                    end = min(end, int(high))
                if start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                status = 206
            length = end - start + 1
            self.send_response(status)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", "no-store")
            if status == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            audio.seek(start)
            try:
                self.wfile.write(audio.read(length))
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                # Browsers cancel the previous range request when seeking again.
                pass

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
            self._send_recording(MIDTERM_ENG_SAMPLE)
            return

        if path.startswith("/recording-audio/"):
            audio_id = path.rsplit("/", 1)[-1]
            wav_path = _resolve_audio_path(audio_id)
            if wav_path is None:
                self._json(404, {"error": "recording not found"})
                return
            self._send_recording(wav_path)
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
            target_minutes = _finite_float(form.getfirst("target_minutes"), 5.0)
            if target_minutes is None or target_minutes <= 0:
                self._json(400, {"error": "target_minutes must be a number greater than 0"})
                return
            keywords = str(form.getfirst("keywords") or "")
            ppt_outline = str(form.getfirst("ppt_outline") or "")
            sample_key = str(form.getfirst("sample_key") or "")
            locale = str(form.getfirst("locale") or "zh-Hans")

            if sample_key == "eng_demo":
                if not MIDTERM_ENG_SAMPLE.is_file():
                    self._json(404, {"error": "demo sample missing"})
                    return
                audio_id = "__midterm_eng__"
                wav_path = MIDTERM_ENG_SAMPLE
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
                audio_id = _safe_name(f"{ts}_{uuid4().hex[:12]}_{orig_name}")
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
            target_minutes = _finite_float(req.get("target_minutes"), 5.0)
            if target_minutes is None or target_minutes <= 0:
                self._json(400, {"error": "target_minutes must be a number greater than 0"})
                return

            try:
                acoustics = analyze_acoustics(wav_path)
                confirmed_text = str(req.get("confirmed_transcript") or "")
                segments = _dict_items(req.get("segments"))
                tts_voice = str(req.get("tts_voice") or "female").strip()
                word_count = len([w for w in confirmed_text.split() if w.strip()])
                dur_s = float(acoustics.get("duration_s") or 0.0)
                speech_s = float(acoustics.get("speech_s") or 0.0)
                acoustics["word_count"] = word_count
                acoustics["actual_wpm"] = round(word_count / (dur_s / 60.0), 1) if dur_s > 0 else 0.0
                acoustics["articulation_wpm"] = round(word_count / (speech_s / 60.0), 1) if speech_s > 0 else 0.0

                target_speed = str(req.get("target_speed") or "自然适中 (约 130–160 词/分)")
                locale = str(req.get("locale") or "zh-Hans")
                acoustics["target_speed"] = target_speed
                acoustics["target_minutes"] = target_minutes
                acoustics["pace_verdict"] = pace_verdict(
                    acoustics["actual_wpm"], target_speed, dur_s, target_minutes, locale,
                )

                ppt_outline = str(req.get("ppt_outline") or "")
                report = step2_analyze_with_audio_llm(
                    wav_path=wav_path,
                    acoustics=acoustics,
                    raw_transcript=str(req.get("raw_transcript") or ""),
                    confirmed_transcript=confirmed_text,
                    user_corrections=_dict_items(req.get("user_corrections")),
                    topic=str(req.get("topic") or ""),
                    audience=str(req.get("audience") or ""),
                    target_minutes=target_minutes,
                    style_goal=str(req.get("style_goal") or ""),
                    keywords=str(req.get("keywords") or ""),
                    target_speed=target_speed,
                    ppt_outline=ppt_outline,
                    locale=locale,
                )

                report["pronunciation_flags"] = merge_pronunciation_flags(
                    report.get("pronunciation_flags"),
                    forced_pronunciation_flags(
                        list(req.get("user_corrections") or []),
                        confirmed_text,
                        locale,
                    ),
                )

                original_url = (
                    "/sample-audio/eng_demo" if audio_id == "__midterm_eng__"
                    else f"/recording-audio/{quote(audio_id, safe='')}"
                )
                duration = _finite_float(acoustics.get("duration_s"), 0)
                spoken_confirmed = _spoken_words(confirmed_text)
                spoken_segments = [{**segment, "text": _spoken_words(segment.get("text") or "")} for segment in segments]
                # A text match gives an approximate place to start, not an isolated word clip.
                for item in _dict_items(report.get("pronunciation_flags")):
                    loc = _locate_flag_time(
                        _spoken_words(item.get("word") or ""), spoken_confirmed, spoken_segments,
                        None, allow_repeated=False,
                    )
                    item["orig_audio_url"] = original_url
                    item["orig_slice_url"] = ""
                    item["orig_seek_s"] = round(max(0, loc[0] - 1.0), 2) if loc and loc[1] <= duration else None
                    item["start_s"] = item["end_s"] = None
                    tts_info = synthesize_tts_clip(
                        str(item.get("word") or ""), prefix="word", voice=tts_voice
                    )
                    item["tts"] = tts_info

                for item in _dict_items(report.get("delivery_flags")):
                    demo, loc, verified = _delivery_demo(
                        item, confirmed_text, segments, wav_path,
                        verify=req.get("verify_delivery_audio") is True,
                    )
                    item["orig_slice_url"] = ""
                    item["orig_clip_verified"] = verified
                    item["orig_audio_url"] = original_url
                    item["orig_seek_s"] = None
                    item["suggested_break"] = demo
                    item["start_s"] = item["end_s"] = None
                    if verified and loc:
                        item["start_s"], item["end_s"] = loc
                        item["orig_slice_url"] = (
                            f"/slice-audio?file={quote(audio_id, safe='')}&start={loc[0]:.2f}&end={loc[1]:.2f}&delivery=1"
                        )
                    elif loc and loc[1] <= duration:
                        item["orig_seek_s"] = round(max(0, loc[0] - 1.0), 2)
                    item["tts"] = synthesize_tts_clip(demo, prefix="phrase", voice=tts_voice)

                report["acoustics"] = acoustics
                report["audio_id"] = audio_id
                report["confirmed_transcript"] = str(req.get("confirmed_transcript") or "")
                report["segments"] = [
                    {
                        "text": str(item.get("text") or ""),
                        "start_s": item.get("start_s"),
                        "end_s": item.get("end_s"),
                    }
                    for item in segments
                    if isinstance(item, dict) and str(item.get("text") or "").strip()
                ]

                history_entry = {
                    "id": uuid4().hex,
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
                    "scoring_version": report.get("scoring", {}).get("version"),
                    "scoring_pace_target": pace_target(target_speed),
                    "pronunciation_flag_count": len(report.get("pronunciation_flags", [])),
                    "top_priority": (report.get("summary", {}).get("top_two_priorities") or [""])[0],
                }
                _append_history(history_entry)
                report["history_entry"] = history_entry
            except Exception as exc:
                try:
                    self._json(500, {"error": str(exc)})
                except Exception:
                    return
                return

            self._json(200, report)
            return

        if path == "/api/retry_sentence":
            form = self._parse_multipart_form()
            target = str(form.getfirst("target") or "").strip()
            target_words = _spoken_words(target).split()
            if not target_words:
                self._json(400, {"error": "missing target sentence"})
                return
            upload = form.getfile("audio")
            if upload is None:
                self._json(400, {"error": "missing audio file"})
                return
            raw = upload.data
            if not raw:
                self._json(400, {"error": "empty audio"})
                return
            if not get_api_key():
                self._json(503, {"error": "单句再评需要启用云端转写。"})
                return
            try:
                x, sr = load_mono_16k(raw)
                wav_buf = io.BytesIO()
                sf.write(wav_buf, x, sr, format="WAV")
                wav_bytes = wav_buf.getvalue()
            except Exception as exc:
                self._json(400, {"error": f"could not decode audio: {exc}"})
                return

            try:
                acoustics = analyze_acoustics(wav_bytes)
                heard = transcribe_playback_clip(wav_bytes).strip() if acoustics["speech_s"] > 0 else ""
            except Exception as exc:
                self._json(500, {"error": str(exc)})
                return

            heard_words = _spoken_words(heard).split()
            similarity = (
                SequenceMatcher(None, target_words, heard_words, autojunk=False).ratio() if heard_words else None
            )

            speech_ratio = float(acoustics.get("speech_ratio") or 0.0)
            long_pauses = int(acoustics.get("long_pause_count") or 0)
            if similarity is None:
                verdict = "未能识别到目标句中的用词，请确认录入后再试。"
            elif similarity >= 0.9:
                verdict = "用词接近目标句。"
            elif similarity >= 0.6:
                verdict = "用词和目标句有出入，建议对照示范再练一遍。"
            else:
                verdict = "识别到的内容和目标句差别较大，建议先完整听示范再重录。"

            self._json(
                200,
                {
                    "ok": True,
                    "target": target,
                    "heard": heard,
                    "target_word_count": len(target_words),
                    "heard_word_count": len(heard_words),
                    "similarity": round(similarity, 3) if similarity is not None else None,
                    "verdict": verdict,
                    "pace_note": f"有效发声占比 {int(speech_ratio * 100)}%，长停顿 {long_pauses} 处",
                    "acoustics": acoustics,
                },
            )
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
