"""Live verification of smart pen sizing + AI mindmap, flowchart, compare, bracket, highlight."""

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
from renderer import render_all_shapes, smart_stroke_width
from vision import ask_vision_tutor, capture_monitor_image, load_env


def render_and_capture(page_img: Image.Image, shapes: list[dict], dim: float, badge: str, out_path: Path) -> None:
    mon = get_primary_monitor()
    bg = LayeredOverlay(mon, exclude_from_capture=False)
    fg = LayeredOverlay(mon, exclude_from_capture=False)
    try:
        bg.show()
        bg.update_image(page_img.convert("RGBA"))
        fg.show()
        t0 = time.perf_counter()
        frame = render_all_shapes(
            (mon.width, mon.height), shapes, scale=mon.scale_x,
            backdrop_dim=dim, status_badge=badge,
        )
        print(f"  render={(time.perf_counter()-t0)*1000:.1f}ms dim={dim:.2f} -> {out_path.name}")
        fg.update_image(frame)
        fg.pump_events()
        bg.pump_events()
        time.sleep(0.2)
        capture_monitor_image(mon, include_layered=True).save(out_path)
    finally:
        fg.destroy()
        bg.destroy()


def main() -> None:
    enable_dpi_awareness()
    mon = get_primary_monitor()
    env = load_env()

    # 1. Verify smart adaptive pen sizing math at 125% DPI
    w_small = smart_stroke_width({}, size_hint_px=24, scale=mon.scale_x)
    w_med = smart_stroke_width({}, size_hint_px=95, scale=mon.scale_x)
    w_big = smart_stroke_width({}, size_hint_px=300, scale=mon.scale_x)
    print(f"[SmartPen @{mon.scale_percent}%] tiny={w_small}px | med={w_med}px | big={w_big}px")
    assert w_small < w_med < w_big, "Expected adaptive pen width to scale up with shape size!"

    # 2. Skip re-calling MindMap if already generated just now
    if not (TESTS_DIR / "live_mindmap_photosynthesis.png").exists():
        diag_img = Image.open(TESTS_DIR / "diagram_page.png").convert("RGB")
        t0 = time.perf_counter()
        r_map = ask_vision_tutor(
            diag_img, env,
            question="Ek baar achche se poore photosynthesis topic ka mental map bana ke samjhao, Hinglish me crisp reply do.",
        )
        print(f"\n[Live MindMap] {r_map.model_used} ({time.perf_counter()-t0:.1f}s) dim={r_map.backdrop_dim:.2f}")
        print(f"  shapes : {[s['type'] for s in r_map.shapes]}")
        print(f"  reply  : {r_map.explanation}")
        (TESTS_DIR / "live_mindmap.json").write_text(json.dumps({
            "backdrop_dim": r_map.backdrop_dim, "explanation": r_map.explanation, "shapes": r_map.shapes
        }, indent=2, ensure_ascii=False), encoding="utf-8")
        render_and_capture(
            diag_img, r_map.shapes, r_map.backdrop_dim,
            f"LIVE AI MindMap · {r_map.model_used} · dim={r_map.backdrop_dim:.2f}",
            TESTS_DIR / "live_mindmap_photosynthesis.png",
        )

    # 3. Live AI Flowchart + Compare + Highlight + Smart Bracket test (Binary Search code)
    code_img = Image.open(TESTS_DIR / "code_page.png").convert("RGB")
    t1 = time.perf_counter()
    r_flow = ask_vision_tutor(
        code_img, env,
        question="Show the difference between low < high and low <= high in a compare table, and show a step-by-step flowchart of binary search in clean space.",
    )
    print(f"\n[Live Flow+Compare] {r_flow.model_used} ({time.perf_counter()-t1:.1f}s) dim={r_flow.backdrop_dim:.2f}")
    print(f"  shapes : {[s['type'] for s in r_flow.shapes]}")
    print(f"  reply  : {r_flow.explanation}")
    (TESTS_DIR / "live_flow_compare.json").write_text(json.dumps({
        "backdrop_dim": r_flow.backdrop_dim, "explanation": r_flow.explanation, "shapes": r_flow.shapes
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    render_and_capture(
        code_img, r_flow.shapes, r_flow.backdrop_dim,
        f"LIVE AI Compare+Flow · {r_flow.model_used} · dim={r_flow.backdrop_dim:.2f}",
        TESTS_DIR / "live_compare_flow_code.png",
    )

    # 4. Crisp non-dimmed annotation test (bracket + highlight + fine circle + labeled arrow!)
    ann_shapes = [
        {"type": "highlight", "x1": 0.145, "y1": 0.362, "x2": 0.415, "y2": 0.405, "color": "#FFD60A"},
        {"type": "circle", "cx": 0.226, "cy": 0.295, "rx": 0.068, "ry": 0.025, "color": "#FF3B30", "stroke": "thin"},
        {"type": "bracket", "x": 0.455, "y1": 0.425, "y2": 0.785, "side": "right", "color": "#38BDF8", "label": "Branch logic"},
        {"type": "arrow", "x1": 0.62, "y1": 0.295, "x2": 0.298, "y2": 0.295, "color": "#34D399", "dashed": True, "label": "Change to <="},
        {"type": "box", "x1": 0.195, "y1": 0.715, "x2": 0.315, "y2": 0.760, "color": "#FF9500", "stroke": "thin", "dashed": True},
    ]
    render_and_capture(
        code_img, ann_shapes, 0.0,
        "Smart Pen + Bracket + Highlight + Dashed Arrow (0% dim)",
        TESTS_DIR / "test_smart_annotations.png",
    )


if __name__ == "__main__":
    main()
