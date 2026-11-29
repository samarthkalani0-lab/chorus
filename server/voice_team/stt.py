"""Speech-to-text. Local faster-whisper by default (model downloads from Hugging Face on first use).

Hinglish: Whisper tends to write Hindi in Devanagari or translate it. An initial prompt written in
code-mixed Hinglish nudges it to keep the mix, and the team names, as spoken.
"""
from __future__ import annotations

import io
import json
import os
import urllib.request
import uuid

import numpy as np

from .config import MODELS_DIR

HINGLISH_PROMPT = ("Lead, planner, coder, reviewer, tester, security, docs. "
                   "Tester, stop. Coder ruko. Planner, login page ka plan banao. "
                   "Tests chalao aur bug fix karo. API endpoint, function, commit, pull request.")
EN_PROMPT = "Lead, planner, coder, reviewer, tester, security, docs. Tester, stop. Run the tests."


class WhisperSTT:
    def __init__(self, cfg):
        from faster_whisper import WhisperModel

        self.lang = cfg["language"]
        name = cfg["stt"]["model"]
        if name == "auto":  # English: small and fast. Hindi/Hinglish needs the bigger model.
            name = "base.en" if cfg["language"] == "en" else "small"
        self.model = WhisperModel(name, device="auto", compute_type="int8", cpu_threads=os.cpu_count() or 4,
                                  download_root=str(MODELS_DIR / "whisper"))

    def transcribe(self, audio: np.ndarray) -> str:
        if audio.size < 16000 * 0.3:
            return ""
        lang = {"en": "en", "hi": "hi"}.get(self.lang)  # hinglish: auto-detect per utterance
        prompt = EN_PROMPT if self.lang == "en" else HINGLISH_PROMPT
        segs, _ = self.model.transcribe(audio, language=lang, initial_prompt=prompt, vad_filter=True, beam_size=1,
                                        without_timestamps=True, condition_on_previous_text=False)
        return " ".join(s.text.strip() for s in segs).strip()


class SarvamSTT:
    """Sarvam saarika handles Hindi/Hinglish well. Needs SARVAM_API_KEY. Untested draft."""

    def __init__(self, cfg):
        self.key = os.environ["SARVAM_API_KEY"]

    def transcribe(self, audio: np.ndarray) -> str:
        import soundfile as sf

        buf = io.BytesIO()
        sf.write(buf, audio, 16000, format="WAV")
        b = uuid.uuid4().hex
        body = (f"--{b}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\nsaarika:v2.5\r\n"
                f"--{b}\r\nContent-Disposition: form-data; name=\"language_code\"\r\n\r\nunknown\r\n"
                f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.wav\"\r\n"
                f"Content-Type: audio/wav\r\n\r\n").encode() + buf.getvalue() + f"\r\n--{b}--\r\n".encode()
        req = urllib.request.Request("https://api.sarvam.ai/speech-to-text", data=body, headers={
            "api-subscription-key": self.key, "Content-Type": f"multipart/form-data; boundary={b}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read()).get("transcript", "")


def make(cfg: dict):
    eng = cfg["stt"]["engine"]
    if eng == "none":
        return None
    return SarvamSTT(cfg) if eng == "sarvam" else WhisperSTT(cfg)
