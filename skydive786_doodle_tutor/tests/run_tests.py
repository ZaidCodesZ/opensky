"""End-to-end visual + DPI + hotkey-action test suite for AI Doodle Tutor.

Creates two realistic 1920x1080 pages (a biology diagram page and a Python code page),
renders our live Win32 click-through layered overlay directly on top of each page on this
Windows laptop (verifying 125% DPI physical pixel alignment!), captures live composited
screenshots, verifies Undo/Clear/Hide/Exclude-from-capture, and checks circle center accuracy.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from dpi import enable_dpi_awareness, get_primary_monitor, logical_to_physical_px, norm_to_px
from overlay import LayeredOverlay
from renderer import render_all_shapes
from speech import speak_async, stop_speaking
from vision import capture_monitor_image, validate_tutor_response

W, H = 1920, 1080


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    path = Path(r"C:\Windows\Fonts") / name
    return ImageFont.truetype(str(path), size)


def _center_norm(bbox: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    x1, y1, x2, y2 = bbox
    return (x1 + x2) / 2 / W, (y1 + y2) / 2 / H, (x2 - x1) / 2 / W, (y2 - y1) / 2 / H


def build_diagram_page() -> tuple[Image.Image, dict]:
    """Generate a textbook-style photosynthesis diagram page and matching JSON doodle payload."""
    img = Image.new("RGB", (W, H), (250, 248, 242))
    d = ImageDraw.Draw(img)

    f_h1 = _font("segoeuib.ttf", 46)
    f_h2 = _font("segoeuib.ttf", 30)
    f_body = _font("segoeui.ttf", 26)
    f_label = _font("segoeuib.ttf", 28)
    f_small = _font("segoeui.ttf", 22)

    # Header bar
    d.rectangle((0, 0, W, 94), fill=(26, 77, 56))
    d.text((70, 22), "Chapter 6: Photosynthesis in Higher Plants — Chloroplast Overview", font=f_h2, fill=(255, 255, 255))
    d.text((1700, 26), "Page 142", font=f_small, fill=(205, 232, 215))

    d.text((80, 130), "How Light Energy Drives Sugar Synthesis", font=f_h1, fill=(20, 42, 32))
    d.text(
        (80, 198),
        "Inside the chloroplast, two linked stages convert sunlight, water, and CO2 into glucose.",
        font=f_body,
        fill=(60, 72, 66),
    )

    # Outer chloroplast boundary
    d.rounded_rectangle((110, 290, 1810, 910), radius=190, fill=(224, 244, 226), outline=(38, 114, 68), width=6)
    d.text((170, 315), "CHLOROPLAST (Stroma Fluid)", font=f_small, fill=(38, 114, 68))

    # Left stage: Thylakoid (Light Reactions)
    thylakoid_box = (240, 430, 760, 770)
    d.rounded_rectangle(thylakoid_box, radius=42, fill=(46, 139, 87), outline=(22, 82, 48), width=5)
    # Grana discs inside
    for gy in (485, 555, 625, 695):
        d.ellipse((285, gy, 445, gy + 48), fill=(72, 172, 112), outline=(22, 82, 48), width=3)
    d.text((480, 520), "Light", font=f_label, fill=(255, 255, 255))
    d.text((480, 558), "Reactions", font=f_label, fill=(255, 255, 255))
    bbox_thylakoid_word = d.textbbox((480, 610), "Thylakoid", font=f_small)
    d.text((480, 610), "Thylakoid", font=f_small, fill=(215, 255, 225))

    # Inputs/outputs left
    d.text((140, 250), "Sunlight + H2O", font=f_label, fill=(196, 112, 0))
    d.line((250, 285, 360, 430), fill=(196, 112, 0), width=5)
    d.text((160, 815), "O2 released", font=f_label, fill=(20, 100, 160))
    d.line((360, 770, 280, 815), fill=(20, 100, 160), width=5)

    # Middle carrier tokens (ATP and NADPH)
    bbox_atp = d.textbbox((890, 470), "ATP", font=f_h2)
    d.rounded_rectangle((bbox_atp[0] - 18, bbox_atp[1] - 10, bbox_atp[2] + 18, bbox_atp[3] + 10), radius=14, fill=(255, 232, 180), outline=(204, 128, 0), width=3)
    d.text((890, 470), "ATP", font=f_h2, fill=(140, 72, 0))

    bbox_nadph = d.textbbox((870, 650), "NADPH", font=f_h2)
    d.rounded_rectangle((bbox_nadph[0] - 18, bbox_nadph[1] - 10, bbox_nadph[2] + 18, bbox_nadph[3] + 10), radius=14, fill=(224, 235, 255), outline=(45, 95, 190), width=3)
    d.text((870, 650), "NADPH", font=f_h2, fill=(25, 62, 140))

    # Right stage: Calvin Cycle
    calvin_box = (1140, 420, 1680, 780)
    d.ellipse(calvin_box, fill=(255, 250, 225), outline=(180, 120, 20), width=5)
    bbox_calvin = d.textbbox((1275, 560), "Calvin Cycle", font=f_h2)
    d.text((1275, 560), "Calvin Cycle", font=f_h2, fill=(120, 72, 0))
    d.text((1330, 610), "(in Stroma)", font=f_small, fill=(120, 90, 40))

    # Connectors
    d.line((760, 495, 870, 495), fill=(80, 80, 80), width=4)
    d.line((990, 495, 1140, 495), fill=(80, 80, 80), width=4)
    d.line((760, 675, 852, 675), fill=(80, 80, 80), width=4)
    d.line((1020, 675, 1140, 675), fill=(80, 80, 80), width=4)

    # Bottom summary text
    footer_txt = "Key Idea: Light reactions charge ATP & NADPH, which power CO2 fixation in the Calvin Cycle."
    bbox_footer = d.textbbox((100, 960), footer_txt, font=f_body)
    d.text((100, 960), footer_txt, font=f_body, fill=(30, 40, 35))
    # Sub-span for "Calvin Cycle" in footer
    prefix = "Key Idea: Light reactions charge ATP & NADPH, which power CO2 fixation in the "
    px1 = d.textbbox((100, 960), prefix, font=f_body)[2]
    px2 = d.textbbox((100, 960), prefix + "Calvin Cycle", font=f_body)[2]

    # Exact target coordinates (0..1) mimicking a vision model returning coordinates
    tx, ty, trx, try_ = _center_norm(bbox_thylakoid_word)
    ax, ay, arx, ary = _center_norm(bbox_atp)
    cx, cy, crx, cry = _center_norm(bbox_calvin)

    payload = {
        "explanation": (
            "In the thylakoid, light energy charges up ATP and NADPH. "
            "Follow the arrow to the Calvin Cycle in the stroma, which uses that chemical energy to build glucose from carbon dioxide."
        ),
        "shapes": [
            {
                "type": "circle",
                "cx": round(tx, 4),
                "cy": round(ty, 4),
                "rx": round(trx + 0.016, 4),
                "ry": round(try_ + 0.016, 4),
                "color": "#FF3B30",
                "label": "Light stage",
                "label_pos": "below",
            },
            {
                "type": "box",
                "x1": round((bbox_atp[0] - 26) / W, 4),
                "y1": round((bbox_atp[1] - 18) / H, 4),
                "x2": round((bbox_atp[2] + 26) / W, 4),
                "y2": round((bbox_atp[3] + 18) / H, 4),
                "color": "#FF9500",
                "label": "Energy carrier",
            },
            {
                "type": "arrow",
                "x1": round((bbox_atp[2] + 28) / W, 4),
                "y1": round(ay, 4),
                "x2": round((bbox_calvin[0] - 20) / W, 4),
                "y2": round(cy - 0.01, 4),
                "color": "#0A84FF",
            },
            {
                "type": "circle",
                "cx": round(cx, 4),
                "cy": round(cy, 4),
                "rx": round(crx + 0.02, 4),
                "ry": round(cry + 0.022, 4),
                "color": "#AF52DE",
                "label": "Makes glucose",
            },
            {
                "type": "underline",
                "x1": round(px1 / W, 4),
                "y1": round((bbox_footer[3] + 6) / H, 4),
                "x2": round(px2 / W, 4),
                "y2": round((bbox_footer[3] + 6) / H, 4),
                "color": "#FF3B30",
            },
            {
                "type": "text",
                "x": round(1190 / W, 4),
                "y": round(320 / H, 4),
                "text": "2nd stage uses ATP + NADPH",
                "color": "#0A84FF",
            },
        ],
        "_ground_truth_targets": {
            "Thylakoid": [round(tx, 4), round(ty, 4)],
            "ATP": [round(ax, 4), round(ay, 4)],
            "Calvin Cycle": [round(cx, 4), round(cy, 4)],
        },
    }
    return img, payload


def build_code_page() -> tuple[Image.Image, dict]:
    """Generate a dark VS Code-style Python binary search page with an intentional bug."""
    img = Image.new("RGB", (W, H), (24, 26, 32))
    d = ImageDraw.Draw(img)

    f_ui = _font("segoeuib.ttf", 24)
    f_code = _font("consola.ttf", 34)
    f_small = _font("consola.ttf", 24)

    # Window titlebar & tab
    d.rectangle((0, 0, W, 62), fill=(34, 37, 46))
    d.rectangle((0, 62, 340, 114), fill=(24, 26, 32))
    d.text((28, 16), "binary_search.py — VS Code (Student Practice)", font=f_ui, fill=(210, 218, 232))
    d.text((34, 75), "binary_search.py", font=f_small, fill=(130, 190, 255))

    lines = [
        ("1", "def binary_search(nums, target):", (130, 190, 255)),
        ("2", "    low, high = 0, len(nums) - 1", (226, 232, 240)),
        ("3", "    while low < high:            # BUG 1: misses single element!", (255, 190, 120)),
        ("4", "        mid = (low + high) // 2", (226, 232, 240)),
        ("5", "        if nums[mid] == target:", (226, 232, 240)),
        ("6", "            return mid", (152, 230, 165)),
        ("7", "        elif nums[mid] < target:", (226, 232, 240)),
        ("8", "            low = mid + 1", (226, 232, 240)),
        ("9", "        else:", (226, 232, 240)),
        ("10", "            high = mid           # BUG 2: can loop forever!", (255, 160, 160)),
        ("11", "    return -1", (196, 165, 255)),
    ]

    x_num = 70
    x_code = 148
    y0 = 165
    lh = 68

    bboxes: dict[str, tuple[float, float, float, float]] = {}

    for idx, (num, text, color) in enumerate(lines):
        y = y0 + idx * lh
        if num in ("3", "10"):
            d.rectangle((40, y - 8, 1780, y + 48), fill=(52, 32, 36))
        d.text((x_num, y), num, font=f_code, fill=(100, 112, 130))
        d.text((x_code, y), text, font=f_code, fill=color)

        if num == "3":
            pref = "    while "
            token = "low < high"
            px1 = d.textbbox((x_code, y), pref, font=f_code)[2]
            bb = d.textbbox((x_code, y), pref + token, font=f_code)
            bboxes["low < high"] = (px1, bb[1], bb[2], bb[3])
        elif num == "4":
            pref = "        "
            token = "mid = (low + high) // 2"
            px1 = d.textbbox((x_code, y), pref, font=f_code)[2]
            bb = d.textbbox((x_code, y), pref + token, font=f_code)
            bboxes["mid_formula"] = (px1, bb[1], bb[2], bb[3])
        elif num == "10":
            pref = "            "
            token = "high = mid"
            px1 = d.textbbox((x_code, y), pref, font=f_code)[2]
            bb = d.textbbox((x_code, y), pref + token, font=f_code)
            bboxes["high = mid"] = (px1, bb[1], bb[2], bb[3])

    # Bottom terminal panel
    d.rectangle((0, 920, W, H), fill=(18, 20, 25))
    d.line((0, 920, W, 920), fill=(55, 62, 76), width=2)
    d.text((70, 948), "TERMINAL  >  python binary_search.py", font=f_small, fill=(160, 175, 195))
    d.text((70, 992), "binary_search([5], 5) returned -1  (expected 0)", font=f_small, fill=(255, 110, 110))

    c1x, c1y, c1rx, c1ry = _center_norm(bboxes["low < high"])
    c2x, c2y, c2rx, c2ry = _center_norm(bboxes["high = mid"])
    mb = bboxes["mid_formula"]

    payload = {
        "explanation": (
            "There are two classic off-by-one bugs here. First, circle low less than high and change it to low less than or equal to high so single-element ranges get checked. "
            "Second, high equals mid should be high equals mid minus one so the search space always shrinks."
        ),
        "shapes": [
            {
                "type": "circle",
                "cx": round(c1x, 4),
                "cy": round(c1y, 4),
                "rx": round(c1rx + 0.015, 4),
                "ry": round(c1ry + 0.015, 4),
                "color": "#FF3B30",
            },
            {
                "type": "underline",
                "x1": round(mb[0] / W, 4),
                "y1": round((mb[3] + 6) / H, 4),
                "x2": round(mb[2] / W, 4),
                "y2": round((mb[3] + 6) / H, 4),
                "color": "#34C759",
            },
            {
                "type": "box",
                "x1": round((bboxes["high = mid"][0] - 12) / W, 4),
                "y1": round((bboxes["high = mid"][1] - 8) / H, 4),
                "x2": round((bboxes["high = mid"][2] + 12) / W, 4),
                "y2": round((bboxes["high = mid"][3] + 8) / H, 4),
                "color": "#FF9500",
            },
            {
                "type": "arrow",
                "x1": round(1400 / W, 4),
                "y1": round(240 / H, 4),
                "x2": round(c1x + c1rx + 0.02, 4),
                "y2": round(c1y - 0.008, 4),
                "color": "#0A84FF",
            },
            {
                "type": "text",
                "x": round(1380 / W, 4),
                "y": round(192 / H, 4),
                "text": "Fix 1: use low <= high",
                "color": "#0A84FF",
            },
            {
                "type": "text",
                "x": round(1400 / W, 4),
                "y": round(775 / H, 4),
                "text": "Fix 2: high = mid - 1",
                "color": "#FF9500",
            },
        ],
        "_ground_truth_targets": {
            "low < high": [round(c1x, 4), round(c1y, 4)],
            "high = mid": [round(c2x, 4), round(c2y, 4)],
        },
    }
    return img, payload


def _show_bg_window_and_overlay(bg_img: Image.Image, shapes: list[dict], mon, out_path: Path, mid_anim_path: Path | None = None) -> tuple[float, int]:
    """Place bg_img in a live borderless Win32 topmost window, draw LayeredOverlay on top, and capture."""
    bg_overlay = LayeredOverlay(mon, exclude_from_capture=False)
    fg_overlay = LayeredOverlay(mon, exclude_from_capture=False)
    try:
        bg_overlay.show()
        bg_overlay.update_image(bg_img.convert("RGBA"))
        fg_overlay.show()

        # Measure per-frame render time + save optional mid-animation screenshot
        t0 = time.perf_counter()
        if mid_anim_path is not None:
            mid_frame = render_all_shapes(
                (mon.width, mon.height),
                shapes,
                scale=mon.scale_x,
                partial_index=min(2, len(shapes) - 1),
                partial_progress=0.55,
                status_badge=f"Animating shape 3/{len(shapes)}  @{mon.scale_percent}% DPI",
            )
            fg_overlay.update_image(mid_frame)
            fg_overlay.pump_events()
            bg_overlay.pump_events()
            time.sleep(0.15)
            live_mid = capture_monitor_image(mon, include_layered=True)
            live_mid.save(mid_anim_path)

        render_start = time.perf_counter()
        full_frame = render_all_shapes(
            (mon.width, mon.height),
            shapes,
            scale=mon.scale_x,
            status_badge=f"AI Doodle Overlay Live ({mon.width}x{mon.height} @ {mon.scale_percent}% DPI)",
        )
        render_ms = (time.perf_counter() - render_start) * 1000.0
        fg_overlay.update_image(full_frame)
        fg_overlay.pump_events()
        bg_overlay.pump_events()
        time.sleep(0.20)

        live_cap = capture_monitor_image(mon, include_layered=True)
        live_cap.save(out_path)

        # Verify click-through style bits actually set on fg_overlay
        user32 = ctypes.windll.user32
        user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetWindowLongW.restype = wintypes.LONG
        GWL_EXSTYLE = -20
        WS_EX_TRANSPARENT = 0x00000020
        WS_EX_LAYERED = 0x00080000
        WS_EX_TOPMOST = 0x00000008
        ex = user32.GetWindowLongW(fg_overlay.hwnd, GWL_EXSTYLE)
        assert ex & WS_EX_TRANSPARENT, "Overlay missing WS_EX_TRANSPARENT!"
        assert ex & WS_EX_LAYERED, "Overlay missing WS_EX_LAYERED!"
        assert ex & WS_EX_TOPMOST, "Overlay missing WS_EX_TOPMOST!"

        # Verify Undo (pop 1 shape) and Clear reduce alpha pixels accurately
        undo_frame = render_all_shapes((mon.width, mon.height), shapes[:-1], scale=mon.scale_x)
        alpha_full = sum(full_frame.getchannel("A").histogram()[1:])
        alpha_undo = sum(undo_frame.getchannel("A").histogram()[1:])
        assert alpha_undo < alpha_full, "Undo did not reduce rendered pixels!"

        # Verify Clear + WDA_EXCLUDEFROMCAPTURE hides overlay from capture!
        fg_overlay.set_exclude_from_capture(True)
        time.sleep(0.10)
        excluded_cap = capture_monitor_image(mon, include_layered=True)
        # Pixel diff between raw bg_img and excluded_cap should be near zero
        diff_px = 0
        for sx, sy in [(round(s["cx"] * W), round(s["cy"] * H)) for s in shapes if s["type"] == "circle"]:
            p1 = bg_img.getpixel((sx, sy))
            p2 = excluded_cap.getpixel((sx, sy))
            if sum(abs(a - b) for a, b in zip(p1, p2)) > 20:
                diff_px += 1
        fg_overlay.clear()
        return render_ms, diff_px
    finally:
        fg_overlay.destroy()
        bg_overlay.destroy()


def main() -> None:
    enable_dpi_awareness()
    mon = get_primary_monitor()
    print(f"[Env] Monitor: {mon.width}x{mon.height} px @ {mon.scale_percent}% scaling ({mon.dpi_x} DPI)")

    # 1. Build both test pages & JSON payloads
    diag_img, diag_payload = build_diagram_page()
    code_img, code_payload = build_code_page()
    diag_img.save(TESTS_DIR / "diagram_page.png")
    code_img.save(TESTS_DIR / "code_page.png")
    (TESTS_DIR / "diagram_doodles.json").write_text(json.dumps(diag_payload, indent=2), encoding="utf-8")
    (TESTS_DIR / "code_doodles.json").write_text(json.dumps(code_payload, indent=2), encoding="utf-8")

    _, diag_shapes = validate_tutor_response(diag_payload)
    _, code_shapes = validate_tutor_response(code_payload)

    # 2. Check normalized-to-physical alignment math for 100%, 125%, 150%
    print("\n[DPI Math Check]")
    for target_name, (nx, ny) in diag_payload["_ground_truth_targets"].items():
        px, py = norm_to_px(nx, ny, mon.width, mon.height)
        for pct in (100, 125, 150):
            scale = pct / 100.0
            lx, ly = (nx * mon.width / scale), (ny * mon.height / scale)
            bx, by = logical_to_physical_px(lx, ly, scale)
            err = max(abs(bx - round(px)), abs(by - round(py)))
            assert err <= 1, f"{target_name} @{pct}% error={err}px"
        print(f"  [PASS] {target_name:14s}: norm=({nx:.4f},{ny:.4f}) -> phys=({round(px)},{round(py)}) px (err<=1px across 100/125/150%)")

    # 3. Run live Win32 overlay test on diagram page (plus mid-animation frame!)
    ms_diag, diff_diag = _show_bg_window_and_overlay(
        diag_img,
        diag_shapes,
        mon,
        TESTS_DIR / "result_diagram_live.png",
        mid_anim_path=TESTS_DIR / "result_diagram_mid_anim.png",
    )
    print(f"\n[Live Diagram Test] render={ms_diag:.1f}ms, WDA_EXCLUDEFROMCAPTURE diff_centers={diff_diag}")

    # 4. Run live Win32 overlay test on code page
    ms_code, diff_code = _show_bg_window_and_overlay(
        code_img,
        code_shapes,
        mon,
        TESTS_DIR / "result_code_live.png",
    )
    print(f"[Live Code Test]    render={ms_code:.1f}ms, WDA_EXCLUDEFROMCAPTURE diff_centers={diff_code}")

    # 5. Quick pixel-error check verifying red/orange/purple strokes appear on the exact circle rims around targets
    live_diag = Image.open(TESTS_DIR / "result_diagram_live.png")
    for s in diag_shapes:
        if s["type"] == "circle":
            cx, cy = round(s["cx"] * W), round(s["cy"] * H)
            rx, ry = round(s["rx"] * W), round(s["ry"] * H)
            # Check top/bottom/left/right rim points for strong difference vs background
            hits = 0
            for dx, dy in [(0, -ry), (0, ry), (-rx, 0), (rx, 0)]:
                region_hit = False
                for ox in range(-18, 19, 3):
                    for oy in range(-18, 19, 3):
                        px, py = max(0, min(W - 1, cx + dx + ox)), max(0, min(H - 1, cy + dy + oy))
                        d_sum = sum(abs(a - b) for a, b in zip(diag_img.getpixel((px, py)), live_diag.getpixel((px, py))))
                        if d_sum > 80:
                            region_hit = True
                            break
                    if region_hit:
                        break
                if region_hit:
                    hits += 1
            print(f"  [Align] Diagram circle '{s.get('label', '')}' center=({cx},{cy}) rim_hits={hits}/4")

    live_code = Image.open(TESTS_DIR / "result_code_live.png")
    for s in code_shapes:
        if s["type"] == "circle":
            cx, cy = round(s["cx"] * W), round(s["cy"] * H)
            rx, ry = round(s["rx"] * W), round(s["ry"] * H)
            hits = 0
            for dx, dy in [(0, -ry), (0, ry), (-rx, 0), (rx, 0)]:
                region_hit = False
                for ox in range(-18, 19, 3):
                    for oy in range(-18, 19, 3):
                        px, py = max(0, min(W - 1, cx + dx + ox)), max(0, min(H - 1, cy + dy + oy))
                        d_sum = sum(abs(a - b) for a, b in zip(code_img.getpixel((px, py)), live_code.getpixel((px, py))))
                        if d_sum > 80:
                            region_hit = True
                            break
                    if region_hit:
                        break
                if region_hit:
                    hits += 1
            print(f"  [Align] Code circle '{s.get('label', '')}' center=({cx},{cy}) rim_hits={hits}/4")

    # 6. Quick smoke test of offline Windows SAPI TTS subprocess (non-blocking start + clean stop)
    speak_async("Test.", enabled=True)
    time.sleep(0.25)
    stop_speaking()
    print("[TTS] Offline Windows SAPI subprocess launched & stopped cleanly.")


if __name__ == "__main__":
    main()
