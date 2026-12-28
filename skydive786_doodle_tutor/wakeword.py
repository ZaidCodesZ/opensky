"""Persistent local offline wake-word detector for 'skydive786' (zero API calls idle)."""

from __future__ import annotations

import re
import subprocess
import tempfile
import threading
from pathlib import Path

_CREATE_NO_WINDOW = 0x08000000
_SCRIPT = Path(__file__).resolve().parent / "wake_worker.ps1"

WAKE_TEXT_RE = re.compile(
    r"(?:sky\s*dive|skydive|sky\s*die|skydyve|sky\s*drive|sky\s*diver)\s*"
    r"(?:7\s*8\s*6|786|seven\s*eight\s*six|seven\s*eighty\s*six|seven\s*86|7\s*eight\s*six)",
    re.IGNORECASE,
)


def matches_wake_text(text: str, wake_word: str = "skydive786") -> bool:
    t = (text or "").strip().lower()
    if not t:
        return False
    compact = re.sub(r"[\s\-_.,!?;:']+", "", t)
    target_compact = re.sub(r"[\s\-_.,!?;:']+", "", (wake_word or "skydive786").lower())
    if target_compact and target_compact in compact:
        return True
    if target_compact == "skydive786" and WAKE_TEXT_RE.search(t):
        return True
    if ("skydive" in compact or "skydrive" in compact) and ("786" in compact or "seveneightsix" in compact):
        return True
    return False


class LocalWakeDetector:
    """Keeps one offline Windows System.Speech worker warm for fast wake-word checks."""

    def __init__(self, wake_word: str = "skydive786") -> None:
        self.wake_word = wake_word
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None

    def _ensure_started(self) -> subprocess.Popen[str]:
        if self._proc is not None and self._proc.poll() is None:
            return self._proc
        proc = subprocess.Popen(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(_SCRIPT)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=_CREATE_NO_WINDOW,
        )
        # Wait for READY line
        ready = proc.stdout.readline().strip() if proc.stdout else ""
        if ready != "READY":
            err = proc.stderr.read()[:240] if proc.stderr else ""
            proc.terminate()
            raise RuntimeError(f"Wake worker failed to start (got {ready!r}): {err}")
        self._proc = proc
        return proc

    def check_wav(self, wav_bytes: bytes) -> tuple[bool, float, str]:
        if not wav_bytes or len(wav_bytes) < 4000:
            return False, 0.0, ""
        tmp_path = ""
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
                tf.write(wav_bytes)
                tmp_path = tf.name
            with self._lock:
                proc = self._ensure_started()
                assert proc.stdin and proc.stdout
                proc.stdin.write(tmp_path + "\n")
                proc.stdin.flush()
                out = proc.stdout.readline().strip()
            if not out.startswith("HIT="):
                return False, 0.0, out[:160]
            parts = dict(item.split("=", 1) for item in out.split("|", 2) if "=" in item)
            hit = parts.get("HIT", "").lower() == "true"
            conf = float(parts.get("CONF", "0") or 0)
            text = parts.get("TEXT", "")
            if not hit and matches_wake_text(text, self.wake_word):
                hit = True
                conf = max(conf, 0.50)
            return hit, conf, text
        except Exception as exc:
            return False, 0.0, f"err:{exc}"
        finally:
            if tmp_path:
                try:
                    Path(tmp_path).unlink(missing_ok=True)
                except OSError:
                    pass

    def close(self) -> None:
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                try:
                    if self._proc.stdin:
                        self._proc.stdin.write("QUIT\n")
                        self._proc.stdin.flush()
                    self._proc.wait(timeout=2)
                except Exception:
                    try:
                        self._proc.terminate()
                    except OSError:
                        pass
            self._proc = None


_shared: LocalWakeDetector | None = None


def check_wav_for_wake(wav_bytes: bytes, wake_word: str = "skydive786") -> tuple[bool, float, str]:
    global _shared
    if _shared is None or _shared.wake_word != wake_word:
        _shared = LocalWakeDetector(wake_word)
    return _shared.check_wav(wav_bytes)
