"""Zero-dependency Windows microphone recorder using winmm.dll (waveIn*) + PCM WAV.

Polls rolling WAVEHDR buffers (no fragile C callbacks), reports live RMS volume level,
and supports both push-to-talk (stop_event) and hands-free VAD silence detection.
Audio stays purely in RAM (io.BytesIO) and is never written to disk.
"""

from __future__ import annotations

import array
import ctypes
from ctypes import wintypes
import io
import math
import threading
import time
import wave
from typing import Callable

WAVE_MAPPER = 0xFFFFFFFF
WAVE_FORMAT_PCM = 1
CALLBACK_NULL = 0x00000000
WHDR_DONE = 0x00000001
WHDR_PREPARED = 0x00000002

SAMPLE_RATE = 16000
CHANNELS = 1
BITS_PER_SAMPLE = 16
BYTES_PER_SAMPLE = BITS_PER_SAMPLE // 8
CHUNK_MS = 100
CHUNK_BYTES = int(SAMPLE_RATE * (CHUNK_MS / 1000.0)) * CHANNELS * BYTES_PER_SAMPLE
NUM_BUFFERS = 6


class WAVEFORMATEX(ctypes.Structure):
    _fields_ = [
        ("wFormatTag", wintypes.WORD),
        ("nChannels", wintypes.WORD),
        ("nSamplesPerSec", wintypes.DWORD),
        ("nAvgBytesPerSec", wintypes.DWORD),
        ("nBlockAlign", wintypes.WORD),
        ("wBitsPerSample", wintypes.WORD),
        ("cbSize", wintypes.WORD),
    ]


class WAVEHDR(ctypes.Structure):
    _fields_ = [
        ("lpData", ctypes.c_void_p),
        ("dwBufferLength", wintypes.DWORD),
        ("dwBytesRecorded", wintypes.DWORD),
        ("dwUser", ctypes.c_size_t),
        ("dwFlags", wintypes.DWORD),
        ("dwLoops", wintypes.DWORD),
        ("lpNext", ctypes.c_void_p),
        ("reserved", ctypes.c_size_t),
    ]


def _setup_winmm() -> ctypes.WinDLL:
    winmm = ctypes.windll.winmm
    winmm.waveInGetNumDevs.argtypes = []
    winmm.waveInGetNumDevs.restype = wintypes.UINT
    winmm.waveInOpen.argtypes = [
        ctypes.POINTER(ctypes.c_void_p),
        wintypes.UINT,
        ctypes.POINTER(WAVEFORMATEX),
        ctypes.c_size_t,
        ctypes.c_size_t,
        wintypes.DWORD,
    ]
    winmm.waveInOpen.restype = wintypes.UINT
    winmm.waveInPrepareHeader.argtypes = [ctypes.c_void_p, ctypes.POINTER(WAVEHDR), wintypes.UINT]
    winmm.waveInPrepareHeader.restype = wintypes.UINT
    winmm.waveInUnprepareHeader.argtypes = [ctypes.c_void_p, ctypes.POINTER(WAVEHDR), wintypes.UINT]
    winmm.waveInUnprepareHeader.restype = wintypes.UINT
    winmm.waveInAddBuffer.argtypes = [ctypes.c_void_p, ctypes.POINTER(WAVEHDR), wintypes.UINT]
    winmm.waveInAddBuffer.restype = wintypes.UINT
    winmm.waveInStart.argtypes = [ctypes.c_void_p]
    winmm.waveInStart.restype = wintypes.UINT
    winmm.waveInStop.argtypes = [ctypes.c_void_p]
    winmm.waveInStop.restype = wintypes.UINT
    winmm.waveInReset.argtypes = [ctypes.c_void_p]
    winmm.waveInReset.restype = wintypes.UINT
    winmm.waveInClose.argtypes = [ctypes.c_void_p]
    winmm.waveInClose.restype = wintypes.UINT
    return winmm


def _pcm_rms(pcm_bytes: bytes) -> float:
    if len(pcm_bytes) < 2:
        return 0.0
    samples = array.array("h")
    samples.frombytes(pcm_bytes[: len(pcm_bytes) - (len(pcm_bytes) % 2)])
    if not samples:
        return 0.0
    total = 0.0
    for s in samples:
        total += s * s
    return math.sqrt(total / len(samples)) / 32768.0


def pcm_to_wav_bytes(pcm_bytes: bytes) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(BYTES_PER_SAMPLE)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def has_microphone() -> bool:
    try:
        return _setup_winmm().waveInGetNumDevs() > 0
    except Exception:
        return False


def record_audio(
    stop_event: threading.Event,
    cancel_event: threading.Event | None = None,
    level_cb: Callable[[float, bool], None] | None = None,
    vad_auto: bool = False,
    silence_sec: float = 1.35,
    max_sec: float = 20.0,
    idle_wait_sec: float = 12.0,
) -> tuple[bytes, bool, str | None]:
    """Record 16kHz mono PCM from the default Windows microphone.

    - In push-to-talk mode (vad_auto=False): records until stop_event is set (or max_sec).
    - In hands-free mode (vad_auto=True): calibrates ambient noise for 0.3s, waits for
      speech onset (up to idle_wait_sec), then automatically finishes after silence_sec.

    Returns (wav_bytes, had_speech, error_message).
    """
    winmm = _setup_winmm()
    if winmm.waveInGetNumDevs() == 0:
        return b"", False, "No microphone found."

    wfx = WAVEFORMATEX()
    wfx.wFormatTag = WAVE_FORMAT_PCM
    wfx.nChannels = CHANNELS
    wfx.nSamplesPerSec = SAMPLE_RATE
    wfx.wBitsPerSample = BITS_PER_SAMPLE
    wfx.nBlockAlign = CHANNELS * BYTES_PER_SAMPLE
    wfx.nAvgBytesPerSec = SAMPLE_RATE * wfx.nBlockAlign
    wfx.cbSize = 0

    hwi = ctypes.c_void_p()
    res = winmm.waveInOpen(ctypes.byref(hwi), WAVE_MAPPER, ctypes.byref(wfx), 0, 0, CALLBACK_NULL)
    if res != 0 or not hwi.value:
        return b"", False, f"Could not open microphone (waveInOpen error {res})."

    bufs = [ctypes.create_string_buffer(CHUNK_BYTES) for _ in range(NUM_BUFFERS)]
    hdrs = [WAVEHDR() for _ in range(NUM_BUFFERS)]
    prepared = False
    chunks: list[bytes] = []
    pre_roll: list[bytes] = []
    had_speech = False

    try:
        hdr_size = ctypes.sizeof(WAVEHDR)
        for i in range(NUM_BUFFERS):
            hdrs[i].lpData = ctypes.addressof(bufs[i])
            hdrs[i].dwBufferLength = CHUNK_BYTES
            hdrs[i].dwFlags = 0
            if winmm.waveInPrepareHeader(hwi, ctypes.byref(hdrs[i]), hdr_size) != 0:
                return b"", False, "waveInPrepareHeader failed."
            if winmm.waveInAddBuffer(hwi, ctypes.byref(hdrs[i]), hdr_size) != 0:
                return b"", False, "waveInAddBuffer failed."
        prepared = True

        if winmm.waveInStart(hwi) != 0:
            return b"", False, "waveInStart failed."

        t_start = time.monotonic()
        t_speech_start: float | None = None
        t_last_voice: float | None = None
        noise_samples: list[float] = []
        threshold = 0.018
        next_idx = 0

        while True:
            if cancel_event and cancel_event.is_set():
                return b"", False, None
            now = time.monotonic()
            if stop_event.is_set():
                break
            if vad_auto and t_speech_start is None and (now - t_start) >= idle_wait_sec:
                break
            if t_speech_start is not None and (now - t_speech_start) >= max_sec:
                break
            if not vad_auto and (now - t_start) >= max_sec:
                break

            hdr = hdrs[next_idx]
            if hdr.dwFlags & WHDR_DONE:
                n = int(hdr.dwBytesRecorded)
                data = bufs[next_idx].raw[:n] if n > 0 else b""
                if data:
                    rms = _pcm_rms(data)
                    if vad_auto:
                        if t_speech_start is None:
                            # Brief noise-floor calibration (first 3 chunks = ~0.3s)
                            if len(noise_samples) < 3:
                                noise_samples.append(rms)
                                avg_noise = sum(noise_samples) / len(noise_samples)
                                threshold = max(0.016, min(0.085, avg_noise * 3.0 + 0.008))
                            pre_roll.append(data)
                            if len(pre_roll) > 4:
                                pre_roll.pop(0)
                            if rms >= threshold:
                                t_speech_start = now
                                t_last_voice = now
                                had_speech = True
                                chunks.extend(pre_roll)
                                pre_roll.clear()
                        else:
                            chunks.append(data)
                            if rms >= threshold * 0.8:
                                t_last_voice = now
                            elif t_last_voice is not None and (now - t_last_voice) >= silence_sec:
                                # Requeue skipped just before breaking
                                break
                    else:
                        chunks.append(data)
                        if rms >= 0.012:
                            had_speech = True

                    if level_cb:
                        level_cb(min(1.0, rms * 10.0), t_speech_start is not None or not vad_auto)

                # Re-queue buffer cleanly
                hdr.dwFlags &= ~WHDR_DONE
                hdr.dwBytesRecorded = 0
                winmm.waveInAddBuffer(hwi, ctypes.byref(hdrs[next_idx]), hdr_size)
                next_idx = (next_idx + 1) % NUM_BUFFERS
            else:
                time.sleep(0.025)

        # Drain any partially completed buffers in push-to-talk mode
        winmm.waveInStop(hwi)
        winmm.waveInReset(hwi)
        if not vad_auto:
            for i in range(NUM_BUFFERS):
                idx = (next_idx + i) % NUM_BUFFERS
                if hdrs[idx].dwFlags & WHDR_DONE and hdrs[idx].dwBytesRecorded > 0:
                    d = bufs[idx].raw[: int(hdrs[idx].dwBytesRecorded)]
                    chunks.append(d)

        pcm = b"".join(chunks)
        if len(pcm) < int(SAMPLE_RATE * BYTES_PER_SAMPLE * 0.3):
            return b"", False, None
        return pcm_to_wav_bytes(pcm), had_speech, None
    finally:
        try:
            winmm.waveInReset(hwi)
        except Exception:
            pass
        if prepared:
            for i in range(NUM_BUFFERS):
                try:
                    winmm.waveInUnprepareHeader(hwi, ctypes.byref(hdrs[i]), ctypes.sizeof(WAVEHDR))
                except Exception:
                    pass
        try:
            winmm.waveInClose(hwi)
        except Exception:
            pass
