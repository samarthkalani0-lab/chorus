"""Text-to-speech engines. Each returns (float32 mono samples, sample_rate).

kokoro      local, default. Model (~120 MB int8) downloads to ~/.voice-team/models on first use.
say         macOS built-in voices. Zero download; handy fallback.
openai      needs OPENAI_API_KEY.
elevenlabs  needs ELEVENLABS_API_KEY and voice IDs in config.
sarvam      needs SARVAM_API_KEY. Best for Hindi / Hinglish.
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import urllib.request
from pathlib import Path

import numpy as np

from .config import MODELS_DIR
from .text import has_devanagari

KOKORO_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
# SHA-256 of the official kokoro-onnx v1.0 release files; a download that doesn't match is thrown away.
KOKORO_SHA256 = {
    "kokoro-v1.0.int8.onnx": "6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}


def log(*a):
    print("[voice-team]", *a, file=sys.stderr, flush=True)


def _download(name: str) -> Path:
    path = MODELS_DIR / name
    if path.exists() and path.stat().st_size > 1_000_000:
        return path
    log(f"downloading {name} (first run only)…")
    tmp = path.with_suffix(".part")
    urllib.request.urlretrieve(KOKORO_URL + name, tmp)
    want = KOKORO_SHA256.get(name)
    if want:
        import hashlib

        h = hashlib.sha256()
        with open(tmp, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        if h.hexdigest() != want:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(f"{name} failed its checksum check; not using it. Try again, or report it.")
    tmp.rename(path)
    return path


class KokoroTTS:
    def __init__(self, cfg: dict):
        from kokoro_onnx import Kokoro  # heavy import, keep lazy

        k = cfg["kokoro"]
        self.k = Kokoro(str(_download(k["model"])), str(_download(k["voices_file"])))
        self.voices = k["voices"]
        self.lang = cfg["language"]
        self._lock = threading.Lock()

    def _style(self, spec: str):
        # "hm_psi:am_puck:0.6" -> 60% hm_psi + 40% am_puck
        if ":" not in spec:
            return spec
        a, b, w = spec.split(":")
        w = float(w)
        return self.k.get_voice_style(a) * w + self.k.get_voice_style(b) * (1 - w)

    def synth(self, agent: str, text: str):
        table = self.voices["hi" if self.lang in ("hi", "hinglish") else "en"]
        v = table.get(agent, table["lead"])
        style, speed = self._style(v["voice"]), v.get("speed", 1.0)
        with self._lock:
            if has_devanagari(text):
                # Mixed script Hinglish: espeak's Hindi phonemizer handles the Latin words too,
                # marking them "(en)…(hi)". Strip the markers and feed phonemes straight in.
                ph = self.k.tokenizer.phonemize(text, lang="hi")
                ph = re.sub(r"\((?:en|hi)[^)]*\)", "", ph)
                return self.k.create(ph, voice=style, speed=speed, is_phonemes=True)
            return self.k.create(text, voice=style, speed=speed, lang="en-us")


def _decode(data: bytes):
    import soundfile as sf

    a, sr = sf.read(io.BytesIO(data), dtype="float32", always_2d=False)
    if a.ndim > 1:
        a = a.mean(axis=1)
    return a, sr


def _post(url: str, headers: dict, body: dict) -> bytes:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={**headers, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


class OpenAITTS:
    def __init__(self, cfg):
        self.key = os.environ["OPENAI_API_KEY"]
        self.c = cfg["openai"]

    def synth(self, agent, text):
        data = _post("https://api.openai.com/v1/audio/speech", {"Authorization": f"Bearer {self.key}"},
                     {"model": self.c["model"], "voice": self.c["voices"].get(agent, "alloy"), "input": text,
                      "response_format": "wav"})
        return _decode(data)


class ElevenLabsTTS:
    def __init__(self, cfg):
        self.key = os.environ["ELEVENLABS_API_KEY"]
        self.c = cfg["elevenlabs"]

    def synth(self, agent, text):
        vid = self.c["voices"].get(agent) or ""
        if not vid:
            raise RuntimeError(f"set elevenlabs.voices.{agent} in ~/.voice-team/config.json")
        data = _post(f"https://api.elevenlabs.io/v1/text-to-speech/{vid}?output_format=pcm_24000",
                     {"xi-api-key": self.key}, {"text": text, "model_id": self.c["model"]})
        return np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0, 24000


class SarvamTTS:
    def __init__(self, cfg):
        self.key = os.environ["SARVAM_API_KEY"]
        self.c = cfg["sarvam"]

    def synth(self, agent, text):
        data = _post("https://api.sarvam.ai/text-to-speech", {"api-subscription-key": self.key},
                     {"text": text, "target_language_code": self.c["language_code"],
                      "speaker": self.c["voices"].get(agent, "anushka"), "model": self.c["model"]})
        return _decode(base64.b64decode(json.loads(data)["audios"][0]))


class SayTTS:
    def __init__(self, cfg):
        self.voices = cfg["say"]["voices"]

    def synth(self, agent, text):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "s.aiff"
            subprocess.run(["say", "-v", self.voices.get(agent, "Samantha"), "-o", str(out), text], check=True)
            return _decode(out.read_bytes())


ENGINES = {"kokoro": KokoroTTS, "openai": OpenAITTS, "elevenlabs": ElevenLabsTTS, "sarvam": SarvamTTS, "say": SayTTS}


def make(cfg: dict):
    name = cfg["engine"]
    try:
        return ENGINES[name](cfg)
    except Exception as e:  # missing key, no network, etc.
        if name != "say" and sys.platform == "darwin":
            log(f"{name} TTS unavailable ({e}); falling back to macOS say")
            return SayTTS(cfg)
        raise
