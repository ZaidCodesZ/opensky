"""Dual RAM-only audio hub: Microphone + Windows WASAPI PC Internal Audio (Loopback).

- Keeps rolling ~20s RAM buffers of BOTH mic and PC speaker audio (never writes to disk).
- Runs adaptive VAD on the microphone to emit discrete spoken utterances for local
  offline wake-word checking ('skydive786') with ZERO cloud API calls while idle.
- When triggered, provides BOTH the user's mic clip and recent PC internal audio
  (e.g. what another AI or lecture just said) as multimodal context.
"""

from __future__ import annotations

from collections import deque
import io
import math
import queue
import threading
import time
import wave
from typing import Callable

import numpy as np
import pyaudiowpatch as pyaudio

TARGET_SR = 16000
CHANNELS = 1
SAMPLE_WIDTH = 2  # int16
MAX_RING_SECONDS = 22.0
CHUNK_FRAMES_MIC = 1600  # 100ms at 16kHz


def _to_mono_int16_16k(raw_bytes: bytes, src_rate: int, src_channels: int) -> np.ndarray:
    """Convert raw int16 interleaved PCM into mono 16kHz int16 numpy array."""
    if not raw_bytes:
        return np.empty(0, dtype=np.int16)
    samples = np.frombuffer(raw_bytes, dtype=np.int16)
    if src_channels > 1:
        usable = (len(samples) // src_channels) * src_channels
        if usable == 0:
            return np.empty(0, dtype=np.int16)
        samples = samples[:usable].reshape(-1, src_channels).astype(np.float32).mean(axis=1)
    else:
        samples = samples.astype(np.float32)

    if src_rate != TARGET_SR and len(samples) > 1:
        out_len = max(1, int(round(len(samples) * TARGET_SR / float(src_rate))))
        x_old = np.linspace(0.0, 1.0, len(samples), endpoint=False)
        x_new = np.linspace(0.0, 1.0, out_len, endpoint=False)
        samples = np.interp(x_new, x_old, samples)

    return np.clip(samples, -32768, 32767).astype(np.int16)


def _rms_norm(samples: np.ndarray) -> float:
    if len(samples) == 0:
        return 0.0
    f = samples.astype(np.float32) / 32768.0
    return float(np.sqrt(np.mean(f * f)))


def pcm16_to_wav_bytes(samples: np.ndarray) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(SAMPLE_WIDTH)
        wf.setframerate(TARGET_SR)
        wf.writeframes(samples.astype(np.int16).tobytes())
    return buf.getvalue()


class DualAudioHub:
    """Captures microphone + default WASAPI loopback speaker into rolling RAM buffers."""

    def __init__(
        self,
        pc_audio_enabled: bool = True,
        level_cb: Callable[[float, float, bool], None] | None = None,
        silence_sec: float = 1.15,
        max_utt_sec: float = 18.0,
    ) -> None:
        self.pc_audio_enabled = pc_audio_enabled
        self.level_cb = level_cb
        self.silence_sec = silence_sec
        self.max_utt_sec = max_utt_sec

        self._stop = threading.Event()
        self._pause_wake_vad = threading.Event()
        self._lock = threading.Lock()
        self._pa: pyaudio.PyAudio | None = None

        self._mic_ring: deque[np.ndarray] = deque()
        self._mic_ring_samples = 0
        self._pc_ring: deque[np.ndarray] = deque()
        self._pc_ring_samples = 0
        self._max_ring_samples = int(MAX_RING_SECONDS * TARGET_SR)

        self.utterance_queue: queue.Queue[bytes] = queue.Queue(maxsize=6)
        self.mic_name = ""
        self.pc_name = ""
        self.mic_ok = False
        self.pc_ok = False
        self._mic_level = 0.0
        self._pc_level = 0.0
        self._speaking = False

        # Manual push-to-talk capture buffer
        self._ptt_active = False
        self._ptt_chunks: list[np.ndarray] = []

        self._threads: list[threading.Thread] = []

    def start(self) -> None:
        if self._threads:
            return
        self._stop.clear()
        self._pa = pyaudio.PyAudio()

        # 1. Start Microphone thread
        try:
            def_in = self._pa.get_default_input_device_info()
            self.mic_name = str(def_in.get("name", "Microphone"))
            mic_idx = int(def_in["index"])
            mic_rate = int(def_in.get("defaultSampleRate", TARGET_SR))
            mic_ch = max(1, min(2, int(def_in.get("maxInputChannels", 1))))
            self.mic_ok = True
            t_mic = threading.Thread(
                target=self._mic_loop,
                args=(mic_idx, mic_rate, mic_ch),
                daemon=True,
            )
            self._threads.append(t_mic)
            t_mic.start()
        except Exception as exc:
            print(f"[AudioHub] Mic unavailable: {exc}")

        # 2. Start PC Internal Audio (WASAPI Loopback) thread
        if self.pc_audio_enabled:
            try:
                lb = self._pa.get_default_wasapi_loopback()
                self.pc_name = str(lb.get("name", "Speakers [Loopback]"))
                lb_idx = int(lb["index"])
                lb_rate = int(lb.get("defaultSampleRate", 48000))
                lb_ch = max(1, int(lb.get("maxInputChannels", 2)))
                self.pc_ok = True
                t_pc = threading.Thread(
                    target=self._pc_loop,
                    args=(lb_idx, lb_rate, lb_ch),
                    daemon=True,
                )
                self._threads.append(t_pc)
                t_pc.start()
            except Exception as exc:
                print(f"[AudioHub] PC loopback unavailable: {exc}")

    def stop(self) -> None:
        self._stop.set()
        for t in self._threads:
            t.join(timeout=1.5)
        self._threads.clear()
        if self._pa is not None:
            try:
                self._pa.terminate()
            except Exception:
                pass
            self._pa = None

    def set_wake_listening(self, enabled: bool) -> None:
        if enabled:
            self._pause_wake_vad.clear()
        else:
            self._pause_wake_vad.set()

    def begin_manual_talk(self) -> None:
        with self._lock:
            self._ptt_chunks.clear()
            self._ptt_active = True

    def end_manual_talk(self) -> bytes:
        with self._lock:
            self._ptt_active = False
            if not self._ptt_chunks:
                return b""
            pcm = np.concatenate(self._ptt_chunks)
            self._ptt_chunks.clear()
        if len(pcm) < int(TARGET_SR * 0.25):
            return b""
        return pcm16_to_wav_bytes(pcm)

    def get_recent_pc_audio_wav(self, seconds: float = 18.0, min_rms: float = 0.008) -> bytes | None:
        """Return recent PC internal audio (other AI / lecture) as WAV only if non-silent."""
        target = int(seconds * TARGET_SR)
        with self._lock:
            if not self._pc_ring:
                return None
            all_chunks = list(self._pc_ring)
        pcm = np.concatenate(all_chunks)
        if len(pcm) > target:
            pcm = pcm[-target:]
        if len(pcm) < int(TARGET_SR * 0.5) or _rms_norm(pcm) < min_rms:
            return None
        return pcm16_to_wav_bytes(pcm)

    def _push_ring(self, is_mic: bool, chunk: np.ndarray) -> None:
        with self._lock:
            if is_mic:
                self._mic_ring.append(chunk)
                self._mic_ring_samples += len(chunk)
                while self._mic_ring_samples > self._max_ring_samples and self._mic_ring:
                    old = self._mic_ring.popleft()
                    self._mic_ring_samples -= len(old)
                if self._ptt_active:
                    self._ptt_chunks.append(chunk)
            else:
                self._pc_ring.append(chunk)
                self._pc_ring_samples += len(chunk)
                while self._pc_ring_samples > self._max_ring_samples and self._pc_ring:
                    old = self._pc_ring.popleft()
                    self._pc_ring_samples -= len(old)

    def _notify_levels(self) -> None:
        if self.level_cb:
            self.level_cb(
                min(1.0, self._mic_level * 12.0),
                min(1.0, self._pc_level * 10.0),
                self._speaking,
            )

    def _mic_loop(self, dev_idx: int, rate: int, ch: int) -> None:
        assert self._pa is not None
        frames_per_buf = max(256, int(rate * 0.10))
        try:
            stream = self._pa.open(
                format=pyaudio.paInt16,
                channels=ch,
                rate=rate,
                input=True,
                input_device_index=dev_idx,
                frames_per_buffer=frames_per_buf,
            )
        except Exception as exc:
            print(f"[AudioHub] Mic open failed: {exc}")
            self.mic_ok = False
            return

        noise_floor: deque[float] = deque(maxlen=25)
        pre_roll: deque[np.ndarray] = deque(maxlen=6)  # ~0.6s pre-roll so wake start isn't clipped
        utt_chunks: list[np.ndarray] = []
        in_speech = False
        t_speech_start = 0.0
        t_last_voice = 0.0

        try:
            while not self._stop.is_set():
                try:
                    raw = stream.read(frames_per_buf, exception_on_overflow=False)
                except Exception:
                    time.sleep(0.05)
                    continue
                mono = _to_mono_int16_16k(raw, rate, ch)
                if len(mono) == 0:
                    continue
                self._push_ring(True, mono)
                rms = _rms_norm(mono)
                self._mic_level = rms
                self._speaking = in_speech or self._ptt_active
                self._notify_levels()

                if self._pause_wake_vad.is_set() or self._ptt_active:
                    in_speech = False
                    utt_chunks.clear()
                    pre_roll.append(mono)
                    continue

                now = time.monotonic()
                if not in_speech:
                    noise_floor.append(rms)
                    median_noise = float(np.median(list(noise_floor))) if noise_floor else 0.005
                    thresh = max(0.015, min(0.09, median_noise * 3.2 + 0.009))
                    pre_roll.append(mono)
                    if rms >= thresh:
                        in_speech = True
                        t_speech_start = now
                        t_last_voice = now
                        utt_chunks = list(pre_roll)
                        pre_roll.clear()
                else:
                    utt_chunks.append(mono)
                    median_noise = float(np.median(list(noise_floor))) if noise_floor else 0.005
                    keep_thresh = max(0.012, min(0.075, median_noise * 2.5 + 0.006))
                    if rms >= keep_thresh:
                        t_last_voice = now

                    if (now - t_last_voice) >= self.silence_sec or (now - t_speech_start) >= self.max_utt_sec:
                        pcm = np.concatenate(utt_chunks)
                        utt_chunks.clear()
                        in_speech = False
                        # Ignore tiny clicks/coughs under 0.45s
                        if len(pcm) >= int(TARGET_SR * 0.45):
                            wav = pcm16_to_wav_bytes(pcm)
                            if self.utterance_queue.full():
                                try:
                                    self.utterance_queue.get_nowait()
                                except queue.Empty:
                                    pass
                            self.utterance_queue.put(wav)
        finally:
            try:
                stream.stop_stream()
                stream.close()
            except Exception:
                pass

    def _pc_loop(self, dev_idx: int, rate: int, ch: int) -> None:
        assert self._pa is not None
        frames_per_buf = max(512, int(rate * 0.10))
        try:
            stream = self._pa.open(
                format=pyaudio.paInt16,
                channels=ch,
                rate=rate,
                input=True,
                input_device_index=dev_idx,
                frames_per_buffer=frames_per_buf,
            )
        except Exception as exc:
            print(f"[AudioHub] PC loopback open failed: {exc}")
            self.pc_ok = False
            return

        try:
            while not self._stop.is_set():
                try:
                    raw = stream.read(frames_per_buf, exception_on_overflow=False)
                except Exception:
                    time.sleep(0.05)
                    continue
                mono = _to_mono_int16_16k(raw, rate, ch)
                if len(mono) == 0:
                    continue
                self._push_ring(False, mono)
                self._pc_level = _rms_norm(mono)
        finally:
            try:
                stream.stop_stream()
                stream.close()
            except Exception:
                pass
