"""Offline Windows speech output (TTS) and optional one-shot speech input (STT).

Uses built-in Windows System.Speech via PowerShell — zero cost, zero extra downloads,
no API keys. Text is passed via stdin (UTF-8) so model output is never interpolated into
a shell command string.
"""

from __future__ import annotations

import subprocess
import threading

_CREATE_NO_WINDOW = 0x08000000

_lock = threading.Lock()
_tts_proc: subprocess.Popen[bytes] | None = None


def stop_speaking() -> None:
    global _tts_proc
    with _lock:
        if _tts_proc is not None and _tts_proc.poll() is None:
            try:
                _tts_proc.terminate()
            except OSError:
                pass
        _tts_proc = None


def speak_async(text: str, enabled: bool = True) -> None:
    """Speak text aloud on Windows using offline SAPI without blocking the overlay."""
    if not enabled:
        return
    clean = (text or "").strip()
    if not clean:
        return
    stop_speaking()

    ps_script = (
        "$ErrorActionPreference='SilentlyContinue';"
        "[Console]::InputEncoding=[System.Text.Encoding]::UTF8;"
        "$t=[Console]::In.ReadToEnd();"
        "if($t){"
        "Add-Type -AssemblyName System.Speech;"
        "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        "$s.Rate=0;"
        "$s.Speak($t);"
        "}"
    )

    def _run() -> None:
        global _tts_proc
        try:
            proc = subprocess.Popen(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=_CREATE_NO_WINDOW,
            )
            with _lock:
                _tts_proc = proc
            if proc.stdin:
                proc.stdin.write(clean.encode("utf-8"))
                proc.stdin.close()
            proc.wait(timeout=120)
        except Exception:
            pass
        finally:
            with _lock:
                if _tts_proc is not None and _tts_proc.poll() is not None:
                    _tts_proc = None

    threading.Thread(target=_run, daemon=True).start()


def listen_once(timeout_sec: int = 8) -> tuple[str, str | None]:
    """Capture one spoken question via Windows built-in System.Speech recognition.

    Returns (transcript, error_message).
    """
    ps_script = (
        "$ErrorActionPreference='Stop';"
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
        "Add-Type -AssemblyName System.Speech;"
        "$r=New-Object System.Speech.Recognition.SpeechRecognitionEngine;"
        "$r.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar));"
        "$r.SetInputToDefaultAudioDevice();"
        f"$r.InitialSilenceTimeout=[TimeSpan]::FromSeconds({int(timeout_sec)});"
        "$r.EndSilenceTimeout=[TimeSpan]::FromSeconds(1.2);"
        "$res=$r.Recognize([TimeSpan]::FromSeconds("
        f"{int(timeout_sec) + 6}));"
        "if($res -and $res.Text){Write-Output $res.Text}"
    )
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec + 12,
            creationflags=_CREATE_NO_WINDOW,
        )
        text = (completed.stdout or "").strip()
        if completed.returncode != 0:
            err = (completed.stderr or "Microphone/Speech Recognition unavailable").strip()
            return "", err.splitlines()[0][:180]
        if not text:
            return "", "No speech detected (try speaking closer or typing)."
        return text, None
    except subprocess.TimeoutExpired:
        return "", "Listening timed out."
    except Exception as exc:
        return "", str(exc)[:180]
