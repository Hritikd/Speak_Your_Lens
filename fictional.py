"""Independently fictional utterances only. No voice or text is accepted from a visitor here."""

import subprocess
import tempfile
import wave
from pathlib import Path

PHRASES = {
    "face": "I'm looking for glasses that suit my oval face.",
    "frame": "I want oval frames.",
    "piece": "I have an oval piece.",
    "both": "My face is oval. I'd like black rectangular glasses for the office.",
    "size": "Wide, with blue cut lenses please.",
    "route": "Pune by Friday, under eighteen hundred rupees.",
    "correct": "Actually, make that Mumbai before Friday.",
    "strict": "Under six hundred and fifty rupees.",
    "inclusive": "Up to six hundred and fifty rupees.",
    "ambient": "We should catch the next train. Can you close the kitchen window?",
    "tv": "Don't forget to subscribe to our channel.",
    "echo": "A conversation about spectacles, eyeglasses, frame size, lenses, delivery and prices in rupees.",
    "hindi": "मुझे काले चौकोर चश्मे मीडियम साइज क्लियर लेंस मुंबई में शुक्रवार तक दो हजार से कम",
    "mixed": "Mujhe black rectangle chashme wide blue cut Pune mein Friday tak do hazaar se kam.",
    "correctface": "I meant oval face.",
    "city": "Pune, by Friday.",
    "short": "Medium.",
    "background_limit": "The train from Mumbai is due on Friday.",
    "brief": "I have an oval face and I need glasses for work.",
}
DEMO = ("face", "size", "route")


def fixture(key):
    text = PHRASES[key]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "invented.wav"
        subprocess.run(
            [
                "/usr/bin/say",
                "-v",
                "Lekha" if key == "hindi" else "Rishi",
                "-o",
                str(path),
                "--file-format=WAVE",
                "--data-format=LEI16@16000",
                "--channels=1",
                text,
            ],
            timeout=12,
            check=True,
            stderr=subprocess.DEVNULL,
        )
        with wave.open(str(path)) as wav:
            if (wav.getnchannels(), wav.getframerate(), wav.getsampwidth()) != (
                1,
                16000,
                2,
            ):
                raise ValueError
            return wav.readframes(wav.getnframes())
