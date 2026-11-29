"""Configuration and .env loader for PresentaCoach."""
import os
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
PROJECT_DIR = APP_DIR.parent
STATIC_DIR = APP_DIR / "static"
RECORDINGS_DIR = APP_DIR / "recordings"
TTS_CACHE_DIR = APP_DIR / "cache" / "tts"
RESULTS_DIR = APP_DIR / "cache" / "results"
STEP_CACHE_DIR = APP_DIR / "cache" / "steps"
SAMPLES_DIR = PROJECT_DIR / "samples"

# Built-in clean English presentation rehearsal sample inside samples/ (with fallback to short LibriSpeech clip).
_PRE_REHEARSAL_SAMPLE = SAMPLES_DIR / "rehearsal_demo_procrastination.wav"
_LOCAL_ENG_SAMPLE = SAMPLES_DIR / "librispeech_eng_6930-75918-0000.wav"
_MIDTERM_ENG_SAMPLE = (
    PROJECT_DIR.parent
    / "lid_project"
    / "samples"
    / "librispeech_eng_6930-75918-0000.wav"
)
if _PRE_REHEARSAL_SAMPLE.is_file():
    MIDTERM_ENG_SAMPLE = _PRE_REHEARSAL_SAMPLE
elif _LOCAL_ENG_SAMPLE.is_file():
    MIDTERM_ENG_SAMPLE = _LOCAL_ENG_SAMPLE
else:
    MIDTERM_ENG_SAMPLE = _MIDTERM_ENG_SAMPLE

HOST = "127.0.0.1"
PORT = 8766
TARGET_SR = 16000
MAX_SECONDS = 600.0  # 10 min cap for首版


def load_env_file(env_path: Path | None = None) -> dict[str, str]:
    """Read key=value pairs from .env without requiring python-dotenv."""
    path = env_path or (PROJECT_DIR / ".env")
    loaded: dict[str, str] = {}
    if not path.is_file():
        return loaded
    for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k:
            loaded[k] = v
            os.environ.setdefault(k, v)
    return loaded


def get_api_key() -> str:
    load_env_file()
    key = os.environ.get("DASHSCOPE_API_KEY", "").strip()
    if key in ("", "your_aliyun_bailian_api_key_here"):
        return ""
    return key


def get_model_names() -> dict[str, str]:
    load_env_file()
    return {
        "asr": os.environ.get("PRESENTACOACH_ASR_MODEL", "qwen3-asr-flash"),
        "audio_llm": os.environ.get("PRESENTACOACH_OMNI_MODEL", "qwen3-omni-flash"),
        "tts": os.environ.get("PRESENTACOACH_TTS_MODEL", "qwen3-tts-flash"),
        "base_url": os.environ.get(
            "DASHSCOPE_BASE_URL",
            "https://dashscope.aliyuncs.com/compatible-mode/v1",
        ),
    }


def ensure_dirs() -> None:
    RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
    TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    STEP_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
