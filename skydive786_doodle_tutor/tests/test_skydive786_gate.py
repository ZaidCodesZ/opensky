"""Verify DualAudioHub (Mic + WASAPI Loopback) and Stage-2 skydive786 smart gate."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from audio_hub import DualAudioHub
from vision import ask_vision_tutor, load_env


def synth(text: str, fname: str) -> bytes:
    p = TESTS_DIR / fname
    safe = text.replace("'", "''")
    ps = (
        "Add-Type -AssemblyName System.Speech;"
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        f"$s.SetOutputToWaveFile('{p.resolve()}');"
        f"$s.Speak('{safe}');"
        "$s.Dispose();"
    )
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], check=True)
    b = p.read_bytes()
    p.unlink(missing_ok=True)
    return b


def main() -> None:
    # 1. DualAudioHub live hardware check (Mic + WASAPI Loopback)
    hub = DualAudioHub(pc_audio_enabled=True)
    hub.start()
    time.sleep(0.9)
    print(f"[DualAudio] mic_ok={hub.mic_ok} ({hub.mic_name})")
    print(f"[DualAudio] pc_ok ={hub.pc_ok} ({hub.pc_name})")
    hub.stop()
    assert hub.mic_ok and hub.pc_ok, "Expected both Mic and PC loopback to open!"

    env = load_env()
    img = Image.open(TESTS_DIR / "diagram_page.png").convert("RGB")

    # 2. PC context + Mic trigger ('circle what she just mentioned')
    pc_wav = synth("Look at the green rectangle. The Thylakoid is where light reactions happen.", "_pc_ctx.wav")
    mic_wav = synth("Skydive seven eight six, circle the part the speaker just mentioned.", "_mic_ctx.wav")
    t0 = time.perf_counter()
    r1 = ask_vision_tutor(img, env, audio_wav=mic_wav, pc_audio_wav=pc_wav, enforce_wake_gate=True)
    print(f"\n[Case A: PC+Mic] act={r1.should_act} {time.perf_counter()-t0:.1f}s model={r1.model_used}")
    print(f"  transcript : {r1.transcript}")
    print(f"  crisp reply: {r1.explanation}")
    print(f"  shapes     : {[(s['type'], round(s.get('cx', 0), 3), round(s.get('cy', 0), 3)) for s in r1.shapes]}")
    assert r1.should_act and any(s["type"] == "circle" for s in r1.shapes), "Case A failed!"

    # 3. Talking to another AI -> MUST stay silent!
    other_wav = synth("Hey ChatGPT, can you explain photosynthesis to me?", "_other_ai.wav")
    t1 = time.perf_counter()
    r2 = ask_vision_tutor(img, env, audio_wav=other_wav, enforce_wake_gate=True)
    print(f"\n[Case B: Other AI] act={r2.should_act} {time.perf_counter()-t1:.1f}s model={r2.model_used}")
    print(f"  transcript : {r2.transcript}")
    print(f"  shapes     : {r2.shapes}")
    assert not r2.should_act and len(r2.shapes) == 0, "Case B should have stayed silent!"
    print("\n[PASS] Dual audio + PC context understanding + smart ignore filter verified!")


if __name__ == "__main__":
    main()
