"""Record several voice clips from the mic and re-enroll a user's voice.

Dev helper for improving voice accuracy. Enrollment in the GUI captures a single
clip, which makes a noisy reference; recording several clips here gives a steadier
one. It records with the same rate and length the app uses, then rebuilds that
user's voice vectors (replacing the old enrollment) via `VoiceClassifier`.

Needs the voice extra and model weights: `uv sync --extra voice`.

Usage (run from the project dir so uv uses the project venv):
    uv run python -m smart_bookstore.auth.record_voice            # list users
    uv run python -m smart_bookstore.auth.record_voice 1          # 4 clips, user 1
    uv run python -m smart_bookstore.auth.record_voice 1 --clips 5
"""

import argparse
import io
import sys
from pathlib import Path

from smart_bookstore.auth.voice import VoiceClassifier
from smart_bookstore.storage import JsonStore

# Mirror controller.py (importing it would pull in cv2, which we do not need here).
_DATA_DIR = Path(__file__).resolve().parents[3] / "data"
VOICE_CLIP_SECONDS = 3
VOICE_SAMPLE_RATE = 16000


def record_clip() -> bytes:
    """Record one fixed-length clip from the default mic as WAV bytes."""
    import sounddevice as sd
    import soundfile as sf

    frames = int(VOICE_CLIP_SECONDS * VOICE_SAMPLE_RATE)
    recording = sd.rec(frames, samplerate=VOICE_SAMPLE_RATE, channels=1, dtype="float32")
    sd.wait()
    buffer = io.BytesIO()
    sf.write(buffer, recording, VOICE_SAMPLE_RATE, format="WAV")
    return buffer.getvalue()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Record voice clips and re-enroll a user.")
    parser.add_argument("user_id", type=int, nargs="?", help="user to re-enroll; omit to list")
    parser.add_argument("--clips", type=int, default=4, help="how many clips (default 4)")
    args = parser.parse_args(argv)

    store = JsonStore(_DATA_DIR)
    users = store.read("users", default=[])

    if args.user_id is None:
        print(f"Users in {_DATA_DIR}/users.json:")
        for u in users:
            print(f"  {u['user_id']}: {u.get('name', '')}")
        return 0

    if not any(u["user_id"] == args.user_id for u in users):
        print(f"No user with user_id {args.user_id} in {_DATA_DIR}/users.json")
        return 1

    print(f"Recording {args.clips} clips for user {args.user_id}.")
    print("Say something a little different each time (the encoder matches your voice,")
    print("not the words). This replaces the existing voice enrollment.\n")

    clips = []
    for i in range(1, args.clips + 1):
        input(f"Clip {i}/{args.clips}: press Enter, then speak for {VOICE_CLIP_SECONDS}s... ")
        print("  recording...")
        clips.append(record_clip())
        print("  done")

    ok = VoiceClassifier(store).train_model([(args.user_id, clip) for clip in clips])
    print("\nEnrolled." if ok else "\nFailed: no usable clips.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
