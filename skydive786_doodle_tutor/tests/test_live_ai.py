"""Real LIVE Gemini API vision + freehand doodle + live Win32 overlay accuracy test."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from dpi import enable_dpi_awareness, get_primary_monitor
from overlay import LayeredOverlay
from renderer import render_all_shapes
from vision import ask_vision_model, capture_monitor_image, load_env


def run_live_case(
    name: str,
    page_path: Path,
    truth_path: Path,
    question: str,
    out_img: Path,
    out_json: Path,
) -> None:
    enable_dpi_awareness()
    mon = get_primary_monitor()
    env = load_env()
    page_img = Image.open(page_path).convert("RGB")
    truth = json.loads(truth_path.read_text(encoding="utf-8")).get("_ground_truth_targets", {})

    t0 = time.perf_counter()
    expl, shapes, model_used = ask_vision_model(page_img, question, env)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    print(f"\n=== LIVE CASE: {name} ===")
    print(f"Model   : {model_used} ({elapsed_ms:.0f} ms)")
    print(f"Reply   : {expl}")
    print(f"Shapes  : {len(shapes)} -> {[s['type'] for s in shapes]}")
    out_json.write_text(
        json.dumps({"model": model_used, "explanation": expl, "shapes": shapes}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    # Measure center distance error against ground-truth target words
    for target, (gx, gy) in truth.items():
        gpx, gpy = gx * mon.width, gy * mon.height
        best = None
        for s in shapes:
            if s["type"] == "circle":
                spx, spy = s["cx"] * mon.width, s["cy"] * mon.height
            elif s["type"] == "box":
                spx, spy = ((s["x1"] + s["x2"]) / 2) * mon.width, ((s["y1"] + s["y2"]) / 2) * mon.height
            else:
                continue
            d = ((spx - gpx) ** 2 + (spy - gpy) ** 2) ** 0.5
            if best is None or d < best[0]:
                best = (d, s["type"], spx, spy)
        if best:
            print(f"  Target '{target:12s}': truth=({gpx:.0f},{gpy:.0f}) best={best[1]}({best[2]:.0f},{best[3]:.0f}) err={best[0]:.1f}px")

    # Render live on top of the actual 125%-scaled Windows screen and capture!
    bg = LayeredOverlay(mon, exclude_from_capture=False)
    fg = LayeredOverlay(mon, exclude_from_capture=False)
    try:
        bg.show()
        bg.update_image(page_img.convert("RGBA"))
        fg.show()
        frame = render_all_shapes(
            (mon.width, mon.height),
            shapes,
            scale=mon.scale_x,
            status_badge=f"LIVE AI: {model_used} ({elapsed_ms/1000:.1f}s) @{mon.scale_percent}% DPI",
        )
        fg.update_image(frame)
        fg.pump_events()
        bg.pump_events()
        time.sleep(0.2)
        cap = capture_monitor_image(mon, include_layered=True)
        cap.save(out_img)
        print(f"Saved   : {out_img.name}")
    finally:
        fg.destroy()
        bg.destroy()


def main() -> None:
    run_live_case(
        "diagram_and_heart",
        TESTS_DIR / "diagram_page.png",
        TESTS_DIR / "diagram_doodles.json",
        "Circle the word 'Thylakoid', draw an arrow from ATP to the Calvin Cycle, circle 'Calvin Cycle', AND draw a nice pink heart shape in the empty space near the top-right below the green header. Give a short Hinglish explanation.",
        TESTS_DIR / "live_ai_diagram_heart.png",
        TESTS_DIR / "live_ai_diagram_heart.json",
    )
    run_live_case(
        "code_and_star",
        TESTS_DIR / "code_page.png",
        TESTS_DIR / "code_doodles.json",
        "Find both bugs in binary_search: circle 'low < high', underline the mid formula on line 4, box 'high = mid' on line 10, and draw a small cute 5-point yellow star using a freehand path in the empty space on the right near line 6.",
        TESTS_DIR / "live_ai_code_star.png",
        TESTS_DIR / "live_ai_code_star.json",
    )


if __name__ == "__main__":
    main()
