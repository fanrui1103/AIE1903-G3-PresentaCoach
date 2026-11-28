"""Quick CLI smoke test for Aliyun DashScope API after configuring ../.env."""
import json

from acoustic_metrics import analyze_acoustics
from cloud_clients import step1_transcribe_and_check, step2_analyze_with_audio_llm, synthesize_tts_clip
from config import MIDTERM_ENG_SAMPLE, ensure_dirs, get_api_key, get_model_names


def main() -> None:
    ensure_dirs()
    key = get_api_key()
    models = get_model_names()
    print("API Key configured:", bool(key))
    print("Models:", models)
    if not key:
        print("请先将 ../ .env.example 复制为 ../.env 并填入真实的 DASHSCOPE_API_KEY。")
        return

    wav = MIDTERM_ENG_SAMPLE
    if not wav.is_file():
        print("Demo wav missing:", wav)
        return

    print("1) Running local acoustics on", wav.name)
    ac = analyze_acoustics(wav)
    print("   Acoustics:", json.dumps(ac, ensure_ascii=False))

    print("2) Calling cloud ASR:", models["asr"])
    s1 = step1_transcribe_and_check(wav, ac, topic="Smoke Test", target_minutes=1.0, keywords="")
    print("   ASR:", json.dumps(s1, ensure_ascii=False, indent=2))

    print("3) Calling cloud Audio-LLM:", models["audio_llm"])
    s2 = step2_analyze_with_audio_llm(
        wav_path=wav,
        acoustics=ac,
        raw_transcript=s1.get("raw_transcript", ""),
        confirmed_transcript=s1.get("raw_transcript", ""),
        user_corrections=[],
        topic="Smoke Test",
        audience="Classmates",
        target_minutes=1.0,
        style_goal="Natural",
        keywords="",
    )
    print("   Scores:", s2.get("scores"))
    print("   Content critique:", s2.get("critique_content"))
    print("   Delivery critique:", s2.get("critique_delivery"))

    print("4) Calling cloud TTS:", models["tts"])
    tts = synthesize_tts_clip("architecture", prefix="smoke")
    print("   TTS:", tts)


if __name__ == "__main__":
    main()
