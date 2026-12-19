"""One short, in-memory PCM utterance. Only a locally verified Whisper Base checkpoint."""

import hashlib
import math
import os
import re
import sys
from array import array
from pathlib import Path
from threading import Lock

from speech_guard import Unclear, checked_text, reject_echo

BASE_SHA256 = "ed3a0b6b1c0edf879ad9b11b1af5a0e6ab5db9205f891f668f8b0e6c6326e34e"
MAX_BYTES = 120 * 16000 * 2


class Unavailable(Exception):
    pass


def check_audio(data, language):
    if (
        language not in ("en", "hi")
        or not 8000 <= len(data) <= MAX_BYTES
        or len(data) % 2
    ):
        raise ValueError
    samples = array("h", data)
    if sys.byteorder != "little":
        samples.byteswap()
    # Reject weak, stationary input before decoding. 20 ms frames at 16 kHz.
    energy = [
        math.sqrt(sum(x * x for x in samples[i : i + 320]) / 320)
        for i in range(0, len(samples) - 319, 320)
    ]
    floor = sorted(energy)[len(energy) // 10]
    threshold = max(220, floor * 1.65)
    if sum(v >= threshold for v in energy) < 8 or max(energy) < 400:
        raise Unclear("quiet")


class WhisperBase:
    """Explicit absolute checkpoint path only. Never request a model by alias."""

    status = "warming"

    def __init__(self):
        self.gate = Lock()

    def load(self):
        path = Path.home() / ".cache" / "whisper" / "base.pt"
        try:
            if path.is_symlink() or not path.is_file():
                raise Unavailable
            with path.open("rb") as f:
                digest = hashlib.sha256()
                for block in iter(lambda: f.read(1024 * 1024), b""):
                    digest.update(block)
            if digest.hexdigest() != BASE_SHA256:
                raise Unavailable
            import torch
            import whisper

            torch.set_num_threads(min(4, os.cpu_count() or 1))
            self.model = whisper.load_model(str(path), device="cpu")
            self.status = "ready"
        except Exception:
            self.status = "unavailable"

    def transcribe(self, data, language, interim=False):
        if self.status != "ready" or not self.gate.acquire(blocking=False):
            raise Unavailable
        try:
            import numpy as np

            audio = np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768
            output = self.model.transcribe(
                audio,
                language=language,
                task="transcribe",
                fp16=False,
                verbose=None,
                temperature=0.0,
                condition_on_previous_text=False,
            )
            return trusted_transcript(output)
        finally:
            self.gate.release()


def trusted_transcript(output):
    if not output.get("segments") or any(
        not (
            -0.78 <= seg.get("avg_logprob", -10) <= 0.01
            and 0 <= seg.get("no_speech_prob", 1) < 0.40
            and 0 < seg.get("compression_ratio", 10) < 2.25
        )
        for seg in output["segments"]
    ):
        # Never auto-apply low-confidence text. Surface a private editable
        # suggestion only for plausible speech, never an echo or silence.
        from stylist import NOISE, RELEVANT

        segs = output.get("segments", [])
        if segs and all(
            -1.05 <= s.get("avg_logprob", -10) <= 0.01
            and 0 <= s.get("no_speech_prob", 1) < 0.55
            and 0 < s.get("compression_ratio", 10) < 2.25
            for s in segs
        ):
            draft = checked_text(output.get("text"))
            reject_echo(draft)
            if (
                len(draft) <= 480
                and "<|" not in draft
                and not re.search(r"(.{6,}?)\1\1", draft, re.I)
                and not NOISE.search(draft)
                and (
                    RELEVANT.search(draft)
                    or re.search(
                        r"\b(?:wide|narrow|medium|clear|mumbai|pune|friday|black|round|blue cut|check the pair)\b",
                        draft,
                        re.I,
                    )
                )
            ):
                raise Unclear("uncertain", draft)
        raise Unclear
    text = checked_text(output["text"])
    if "<|" in text or re.search(r"(.{6,}?)\1\1", text, re.I):
        raise Unclear
    reject_echo(text)
    return text
