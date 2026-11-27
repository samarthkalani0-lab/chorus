"""Audio in/out: one shared speaker queue (agents take turns, never talk over each other),
interruptible playback, per-agent earcons, and a mic recorder with silence detection or push-to-talk.

Cross-process control uses plain files in ~/.voice-team/control so hooks and the CLI can
reach the server without any IPC library:
  stop_audio        -> cut current speech now and drop anything queued
  halt_<agent>      -> that agent is told to stop at its next check_in; its speech is muted
"""
from __future__ import annotations

import json
import queue
import sys
import threading
import time

import numpy as np

from .config import AGENTS, CONTROL_DIR, EARCONS, INBOX_DIR
from .tts import log

try:
    import sounddevice as sd
except Exception as e:  # PortAudio missing: still allow synth-to-file / tests
    sd = None
    log(f"sounddevice unavailable: {e}")


# ---------- control files ----------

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


# Per-agent cursor markers (ANSI terminal sequences), shown when cursor setting is True
CURSOR_MARKERS = {
    "lead": "\033[94m🟦\033[0m",      # bright blue square
    "planner": "\033[92m🟩\033[0m",    # bright green square
    "coder": "\033[93m🟨\033[0m",      # bright yellow square
    "reviewer": "\033[95m🟪\033[0m",   # bright purple square
    "tester": "\033[91m🟥\033[0m",     # bright red square
    "security": "\033[96m🟦\033[0m",   # bright cyan square
    "docs": "\033[93m🟧\033[0m",       # bright orange square
}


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
        while True:
            agent, text, done = self.q.get()
            try:
                if halted(agent) and agent != "lead":
                    continue
                audio, sr = self.tts.synth(agent, text)
                if self.cfg.get("earcons"):
                    audio = np.concatenate([earcon(agent, sr), audio])
                self.stop_evt.clear()
                self.speaking = agent
                self.last_said[agent] = text
                if self.cfg.get("cursor"):
                    self._show_cursor(agent)
                self._play(audio, sr)
            except Exception as e:
                log(f"speak failed for {agent}: {e}")
            finally:
                self.speaking = None
                done.set()

    def _play(self, audio: np.ndarray, sr: int):
        if sd is None:
            return
        sd.play(audio, sr)
        dur = len(audio) / sr
        start = time.time()
        mon = BargeIn(self.cfg) if self.cfg.get("barge_in") else None
        try:
            while time.time() - start < dur + 0.1:
                if self.stop_evt.is_set() or (mon and mon.triggered):
                    sd.stop()
                    break
                time.sleep(0.03)
        finally:
            if mon:
                mon.close()

    def _show_cursor(self, agent: str) -> None:
        """Show a per-agent cursor marker on screen using ANSI terminal sequences."""
        marker = CURSOR_MARKERS.get(agent, "▶")
        # Use carriage return to overwrite previous marker
        sys.stdout.write(f"\r{marker}  ")
        sys.stdout.flush()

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

def record(cfg: dict, max_seconds: float | None = None) -> np.ndarray:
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
        while time.time() - t0 < max_seconds:
            data, _ = st.read(block)
            rms = float(np.sqrt(np.mean(data ** 2)))
            if rms > thr:
                started, quiet = True, 0.0
            elif started:
                quiet += block / sr
            if started:
                chunks.append(data[:, 0].copy())
                if quiet >= need_silence:
                    break
            elif time.time() - t0 > 12:  # nobody spoke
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
