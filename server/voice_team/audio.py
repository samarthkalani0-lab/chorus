"""Audio in/out: one shared speaker queue (agents take turns, never talk over each other),
interruptible playback, per-agent earcons, and a mic recorder with silence detection or push-to-talk.

Cross-process control uses plain files in ~/.voice-team/control so hooks and the CLI can
reach the server without any IPC library:
  stop_audio        -> cut current speech now and drop anything queued
  halt_<agent>      -> that agent is told to stop at its next check_in; its speech is muted
"""
from __future__ import annotations

import json
import os
import queue
import threading
import time
from pathlib import Path

import numpy as np

from .config import AGENTS, CONTROL_DIR, EARCONS, INBOX_DIR
from .events import emit
from .tts import log

try:
    import sounddevice as sd
except Exception as e:  # PortAudio missing: still allow synth-to-file / tests
    sd = None
    log(f"sounddevice unavailable: {e}")


# ---------- control files ----------

def _sentences(text: str) -> list[str]:
    """Split into sentences, merging tiny ones so speech doesn't sound choppy."""
    import re
    raw = [p.strip() for p in re.split(r"(?<=[.!?।])\s+", text or "") if p.strip()]
    out: list[str] = []
    for p in raw:
        if out and (len(out[-1].split()) < 4 or len(p.split()) < 3):
            out[-1] += " " + p
        else:
            out.append(p)
    return out or [text or ""]


def halted(agent: str) -> bool:
    return (CONTROL_DIR / f"halt_{agent}").exists() or (CONTROL_DIR / "halt_all").exists()


def set_halt(agent: str, on: bool, reason: str = "") -> None:
    targets = AGENTS if agent == "all" else [agent]
    for a in targets:
        p = CONTROL_DIR / f"halt_{a}"
        if on:
            p.write_text(reason or "stopped by user")
        else:
            p.unlink(missing_ok=True)
    if agent == "all" and not on:
        (CONTROL_DIR / "halt_all").unlink(missing_ok=True)


def request_stop_audio() -> None:
    (CONTROL_DIR / "stop_audio").write_text(str(time.time()))


def earcon(agent: str, sr: int = 24000) -> np.ndarray:
    f1, f2 = EARCONS.get(agent, (600, 800))
    t = np.arange(int(sr * 0.06)) / sr
    env = np.hanning(len(t))
    blip = lambda f: 0.18 * np.sin(2 * np.pi * f * t) * env
    return np.concatenate([blip(f1), blip(f2), np.zeros(int(sr * 0.08))]).astype(np.float32)


# Per-agent emoji markers; server.speak() prefixes its result with one when cursor is True
CURSOR_MARKERS = {"lead": "🟦", "planner": "🟩", "coder": "🟨", "reviewer": "🟪", "tester": "🟥", "security": "⬜", "docs": "🟧",
                  "architect": "🟫", "frontend": "🔵", "backend": "🟢", "database": "🟤", "api": "🟣",
                  "devops": "⬛", "debugger": "🔴", "performance": "🟡", "accessibility": "⚪",
                  "refactorer": "🔷", "dependencies": "🔶", "localizer": "🟠", "release": "⚫"}


# Demo recording: set VOICE_TEAM_RECORD_DIR to save every spoken line as a WAV plus a
# timestamped log (handy for making demo videos with the real voices).
RECORD_DIR = os.environ.get("VOICE_TEAM_RECORD_DIR")


def _record(agent: str, text: str, audio: np.ndarray, sr: int) -> None:
    if not RECORD_DIR:
        return
    try:
        import soundfile as sf

        d = Path(RECORD_DIR)
        d.mkdir(parents=True, exist_ok=True)
        t = time.time()
        name = f"{t:.3f}_{agent}.wav"
        sf.write(d / name, audio, sr)
        with open(d / "lines.jsonl", "a") as f:
            f.write(json.dumps({"t": t, "agent": agent, "text": text, "file": name,
                                "seconds": round(len(audio) / sr, 3)}, ensure_ascii=False) + "\n")
    except Exception as e:
        log(f"record failed: {e}")


# ---------- speaker ----------

class Speaker:
    def __init__(self, tts, cfg: dict):
        self.tts, self.cfg = tts, cfg
        self.q: queue.Queue = queue.Queue()
        self.stop_evt = threading.Event()
        self.speaking: str | None = None
        self.last_said: dict[str, str] = {}
        threading.Thread(target=self._worker, daemon=True).start()
        threading.Thread(target=self._watch_control, daemon=True).start()

    def say(self, agent: str, text: str, wait: bool = False) -> None:
        done = threading.Event()
        self.q.put((agent, text, done))
        if wait:
            done.wait(timeout=120)

    def stop(self, agent: str | None = None) -> None:
        """Stop now. With agent: only if that agent is talking, and drop its queued lines."""
        kept = []
        while True:
            try:
                item = self.q.get_nowait()
            except queue.Empty:
                break
            if agent and item[0] != agent:
                kept.append(item)
            else:
                item[2].set()
        for item in kept:
            self.q.put(item)
        if agent is None or self.speaking == agent:
            self.stop_evt.set()
            if sd:
                sd.stop()

    def _worker(self):
        """Speak sentence by sentence: the first sentence starts playing as soon as it is
        synthesized, and the next one is synthesized while the current one plays."""
        from concurrent.futures import ThreadPoolExecutor

        pool = ThreadPoolExecutor(max_workers=1)
        while True:
            agent, text, done = self.q.get()
            try:
                if halted(agent) and agent != "lead":
                    continue
                parts = _sentences(text)
                self.stop_evt.clear()
                self.speaking = agent
                (CONTROL_DIR / "speaking").write_text(agent)  # lets `chorus ears` ignore our own voices
                self.last_said[agent] = text
                emit(agent, "speak", text=text, seconds=round(len(text.split()) / 2.6, 2))
                nxt = pool.submit(self.tts.synth, agent, parts[0])
                for i in range(len(parts)):
                    audio, sr = nxt.result()
                    if i + 1 < len(parts):
                        nxt = pool.submit(self.tts.synth, agent, parts[i + 1])
                    if i == 0 and self.cfg.get("earcons"):
                        audio = np.concatenate([earcon(agent, sr), audio])
                    if self.stop_evt.is_set():
                        break
                    _record(agent, parts[i], audio, sr)
                    self._play(audio, sr)
                    if self.stop_evt.is_set():
                        break
            except Exception as e:
                log(f"speak failed for {agent}: {e}")
            finally:
                self.speaking = None
                (CONTROL_DIR / "speaking").unlink(missing_ok=True)
                done.set()

    def _play(self, audio: np.ndarray, sr: int):
        if sd is None:
            if RECORD_DIR:  # headless demo recording: keep real timing so lines don't overlap
                time.sleep(len(audio) / sr)
            return
        sd.play(audio, sr)
        dur = len(audio) / sr
        start = time.time()
        mon = BargeIn(self.cfg) if self.cfg.get("barge_in") else None
        try:
            while time.time() - start < dur + 0.02:
                if self.stop_evt.is_set() or (mon and mon.triggered):
                    sd.stop()
                    break
                time.sleep(0.03)
        finally:
            if mon:
                mon.close()


    def _watch_control(self):
        flag = CONTROL_DIR / "stop_audio"
        while True:
            if flag.exists():
                flag.unlink(missing_ok=True)
                self.stop()
            for f in sorted(INBOX_DIR.glob("*.json")):  # lines queued by hooks / CLI
                try:
                    msg = json.loads(f.read_text())
                    self.say(msg.get("agent", "lead"), msg["text"])
                except Exception as e:
                    log(f"bad inbox file {f.name}: {e}")
                f.unlink(missing_ok=True)
            # Stop the current speaker the moment it is halted.
            if self.speaking and self.speaking != "lead" and halted(self.speaking):
                self.stop(self.speaking)
            time.sleep(0.1)


class BargeIn:
    """Listens while an agent speaks; trips when the user talks over it. Needs headphones,
    otherwise the agent's own voice from the speakers trips it."""

    def __init__(self, cfg):
        self.triggered = False
        self.loud = 0
        thr = cfg["stt"]["energy_threshold"] * 2.5

        def cb(indata, frames, t, status):
            if float(np.sqrt(np.mean(indata ** 2))) > thr:
                self.loud += 1
                if self.loud >= 8:  # ~250 ms of speech
                    self.triggered = True
            else:
                self.loud = 0

        self.stream = sd.InputStream(channels=1, samplerate=16000, blocksize=512, callback=cb)
        self.stream.start()

    def close(self):
        self.stream.stop()
        self.stream.close()


# ---------- recorder ----------

def record(cfg: dict, max_seconds: float | None = None, wait_seconds: float = 12) -> np.ndarray:
    """Record 16 kHz mono. VAD mode: starts on speech, ends after a pause.
    PTT mode: records while the push-to-talk key is held (pip install pynput; on macOS grant
    your terminal Accessibility + Input Monitoring permission)."""
    if sd is None:
        raise RuntimeError("no audio device: install PortAudio (brew install portaudio) and sounddevice")
    s = cfg["stt"]
    max_seconds = max_seconds or s["max_seconds"]
    if s.get("input_mode") == "ptt":
        return _record_ptt(s, max_seconds)
    sr, block = 16000, 480  # 30 ms
    thr, need_silence = s["energy_threshold"], s["silence_seconds"]
    chunks, started, quiet, t0 = [], False, 0.0, time.time()
    with sd.InputStream(channels=1, samplerate=sr, blocksize=block, dtype="float32") as st:
        t_speech = None
        while t_speech is None or time.time() - t_speech < max_seconds:
            data, _ = st.read(block)
            rms = float(np.sqrt(np.mean(data ** 2)))
            if rms > thr:
                if not started:
                    t_speech = time.time()
                started, quiet = True, 0.0
            elif started:
                quiet += block / sr
            if started:
                chunks.append(data[:, 0].copy())
                if quiet >= need_silence:
                    break
            elif time.time() - t0 > wait_seconds:  # nobody spoke
                break
    return np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)


def _record_ptt(s: dict, max_seconds: float) -> np.ndarray:
    from pynput import keyboard

    key = getattr(keyboard.Key, s.get("ptt_key", "alt_r"), keyboard.Key.alt_r)
    held, released = threading.Event(), threading.Event()

    def on_press(k):
        if k == key:
            held.set()

    def on_release(k):
        if k == key and held.is_set():
            released.set()
            return False

    lst = keyboard.Listener(on_press=on_press, on_release=on_release)
    lst.start()
    if not held.wait(timeout=30):
        lst.stop()
        return np.zeros(0, dtype=np.float32)
    chunks, t0 = [], time.time()
    with sd.InputStream(channels=1, samplerate=16000, blocksize=480, dtype="float32") as st:
        while not released.is_set() and time.time() - t0 < max_seconds:
            data, _ = st.read(480)
            chunks.append(data[:, 0].copy())
    lst.stop()
    return np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)
