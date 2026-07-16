import os
from openai import OpenAI
from django.conf import settings

# Use Django settings for API key (consistent with rest of the codebase)
client = OpenAI(api_key=settings.OPENAI_API_KEY)

# AUDIO_FILE = r"C:\Users\Biki Maharana\Downloads\test.mp3"   # audio or video file

# def transcribe_to_english(file_path: str) -> str:
#     # video / audio to text
#     if not os.path.exists(file_path):
#         raise FileNotFoundError(f"File not found: {file_path}")

#     with open(file_path, "rb") as f:
#         transcript = client.audio.transcriptions.create(
#             file=f,
#             model="whisper-1",
#             response_format="text"  # clean text output
#         )

#     return transcript


def transcribe_to_english(file_path: str) -> str:
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    with open(file_path, "rb") as f:
        transcript = client.audio.transcriptions.create(
            file=f,
            model="whisper-1",
            response_format="text"  # clean text output
        )

    return transcript

# video / audio to text

# if _name_ == "_main_":
#     text = transcribe_to_english(AUDIO_FILE)

#     print("\n===== TRANSCRIPTION (ENGLISH) =====\n")
#     print(text)