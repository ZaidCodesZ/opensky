"""Advanced hand-drawn visual tutor renderer onto a 32-bit RGBA Pillow image.

Features:
- Smart adaptive pen sizing ('auto', 'thin', 'normal', 'bold', or px multiplier) scaled
  to BOTH Windows DPI and physical shape size (fine pen on small words, bold on trunks!).
- Automatic pill collision nudging so labels never pile up on top of each other.
- Rich visual teaching structures:
  * mindmap     (organic curved Bezier concept map with root + color-coded branches & items)
  * flowchart   (numbered horizontal/vertical step cards + arrows + edge labels)
  * compare     (sleek side-by-side T-chart table with auto-wrapped cells)
  * bracket     (smooth curly brace callout for code blocks / paragraphs)
  * highlight   (soft translucent marker swipe that keeps text crisp & readable)
  * arrow       (curved/dashed/solid with midpoint label pills)
  * circle, box, underline, text (sm/md/lg), heart, and Catmull-Rom smooth freehand path
- Optional frosted 'backdrop_dim' (0.0..0.72) when presenting a full-topic map/diagram.
"""

from __future__ import annotations

import math
import os
import random
from functools import lru_cache
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from dpi import clamp01, norm_to_px

HANDWRITTEN_FONT_CANDIDATES = [
    r"C:\Windows\Fonts\Inkfree.ttf",
    r"C:\Windows\Fonts\segoeprb.ttf",
    r"C:\Windows\Fonts\segoepr.ttf",
    r"C:\Windows\Fonts\comicbd.ttf",
    r"C:\Windows\Fonts\comic.ttf",
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
]

BRANCH_PALETTE = ["#38BDF8", "#34D399", "#FBBF24", "#C084FC", "#FB7185", "#60A5FA"]


def hex_to_rgba(color: str, alpha: int = 235) -> tuple[int, int, int, int]:
    c = (color or "#FF3B30").strip().lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    if len(c) != 6:
        return (255, 59, 48, alpha)
    try:
        return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), alpha)
    except ValueError:
        return (255, 59, 48, alpha)


@lru_cache(maxsize=24)
def load_hand_font(size_px: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in HANDWRITTEN_FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, max(11, size_px))
            except OSError:
                continue
    return ImageFont.load_default()


@lru_cache(maxsize=24)
def load_ui_font(size_px: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    cands = (
        (r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\segoeui.ttf")
        if bold
        else (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf")
    )
    for path in cands:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, max(10, size_px))
            except OSError:
                continue
    return ImageFont.load_default()


def smart_stroke_width(
    shape: dict[str, Any],
    size_hint_px: float,
    scale: float,
    min_px: float = 2.0,
    max_px: float = 6.5,
) -> int:
    """Adapt pen width intelligently to shape size, DPI scale, and optional 'stroke' hint."""
    hint = shape.get("stroke", "auto")
    if isinstance(hint, (int, float)):
        raw = float(hint) * scale
        return max(2, min(10, round(raw)))

    h = str(hint or "auto").strip().lower()
    if h in ("thin", "fine", "small"):
        return max(2, round(2.3 * scale))
    if h in ("bold", "thick", "marker"):
        return max(4, round(5.2 * scale))
    if h in ("normal", "medium", "med"):
        return max(3, round(3.4 * scale))

    # Smart auto sizing based on physical feature dimension
    norm = size_hint_px / max(0.75, scale)
    if norm < 28:
        base = 2.2
    elif norm < 55:
        base = 2.8
    elif norm < 110:
        base = 3.5
    elif norm < 220:
        base = 4.2
    else:
        base = 4.8
    return max(round(min_px), min(round(max_px * max(1.0, scale)), round(base * scale)))


def _wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_w: float,
) -> list[str]:
    words = (text or "").split()
    if not words:
        return []
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        cand = f"{cur} {w}"
        bb = draw.textbbox((0, 0), cand, font=font)
        if (bb[2] - bb[0]) <= max_w:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def _subpath(points: list[tuple[float, float]], progress: float) -> list[tuple[float, float]]:
    if len(points) < 2:
        return points
    p = clamp01(progress)
    if p >= 0.999:
        return points
    total_segs = len(points) - 1
    exact = p * total_segs
    idx = int(exact)
    frac = exact - idx
    out = list(points[: idx + 1])
    if idx < total_segs and frac > 0.0:
        x0, y0 = points[idx]
        x1, y1 = points[idx + 1]
        out.append((x0 + (x1 - x0) * frac, y0 + (y1 - y0) * frac))
    return out


def _draw_thick_polyline(
    draw: ImageDraw.ImageDraw,
    pts: list[tuple[float, float]],
    rgba: tuple[int, int, int, int],
    width: int,
    dashed: bool = False,
) -> None:
    if len(pts) < 2:
        return
    if not dashed:
        draw.line(pts, fill=rgba, width=width, joint="curve")
        r = max(1.0, width / 2.0 - 0.5)
        for px, py in (pts[0], pts[-1]):
            draw.ellipse((px - r, py - r, px + r, py + r), fill=rgba)
        return
    # Dashed rendering along polyline segments
    seg: list[tuple[float, float]] = [pts[0]]
    acc = 0.0
    drawing = True
    dash_on = max(8.0, width * 3.4)
    dash_off = max(6.0, width * 2.4)
    for i in range(1, len(pts)):
        x0, y0 = pts[i - 1]
        x1, y1 = pts[i]
        d = math.hypot(x1 - x0, y1 - y0)
        acc += d
        limit = dash_on if drawing else dash_off
        if drawing:
            seg.append((x1, y1))
        if acc >= limit:
            if drawing and len(seg) >= 2:
                draw.line(seg, fill=rgba, width=width, joint="curve")
            seg = [(x1, y1)]
            drawing = not drawing
            acc = 0.0
    if drawing and len(seg) >= 2:
        draw.line(seg, fill=rgba, width=width, joint="curve")


def _bezier_points(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    steps: int = 24,
) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def _catmull_rom(pts: list[tuple[float, float]], samples_per_seg: int = 6) -> list[tuple[float, float]]:
    if len(pts) < 3:
        return pts
    ext = [pts[0]] + list(pts) + [pts[-1]]
    out: list[tuple[float, float]] = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for s in range(samples_per_seg):
            t = s / float(samples_per_seg)
            t2, t3 = t * t, t * t * t
            x = 0.5 * (2 * p1[0] + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * (2 * p1[1] + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    out.append(pts[-1])
    return out


def _ellipse_points(cx: float, cy: float, rx: float, ry: float, rng: random.Random, steps: int = 56) -> list[tuple[float, float]]:
    start_angle = -math.pi / 2 + rng.uniform(-0.35, 0.35)
    sweep = math.tau * 1.07
    phase1 = rng.uniform(0, math.tau)
    phase2 = rng.uniform(0, math.tau)
    pts: list[tuple[float, float]] = []
    for i in range(steps + 1):
        t = i / steps
        theta = start_angle + t * sweep
        wobble = 1.0 + 0.038 * math.sin(2.7 * theta + phase1) + 0.02 * math.cos(5.1 * theta + phase2)
        spiral = 1.0 + 0.025 * (t - 0.5)
        pts.append((cx + math.cos(theta) * rx * wobble * spiral, cy + math.sin(theta) * ry * wobble * spiral))
    return pts


def _heart_points(cx: float, cy: float, radius_px: float, rng: random.Random, steps: int = 84) -> list[tuple[float, float]]:
    sc = radius_px / 16.5
    phase = rng.uniform(0, math.tau)
    pts: list[tuple[float, float]] = []
    for i in range(steps + 1):
        t = (i / steps) * math.tau
        hx = 16.0 * (math.sin(t) ** 3)
        hy = -(13.0 * math.cos(t) - 5.0 * math.cos(2 * t) - 2.0 * math.cos(3 * t) - math.cos(4 * t))
        wobble = 1.0 + 0.016 * math.sin(3.0 * t + phase)
        pts.append((cx + hx * sc * wobble, cy + (hy - 1.2) * sc * wobble))
    return pts


def _wobbly_segment(
    x1: float, y1: float, x2: float, y2: float, rng: random.Random,
    amp: float = 1.6, steps: int = 18, curve_offset: float = 0.0,
) -> list[tuple[float, float]]:
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy)
    if length < 1e-3:
        return [(x1, y1), (x2, y2)]
    nx, ny = -dy / length, dx / length
    phase = rng.uniform(0, math.tau)
    pts: list[tuple[float, float]] = []
    for i in range(steps + 1):
        t = i / steps
        arch = math.sin(math.pi * t) * curve_offset
        wobble = math.sin(t * math.pi * 3.0 + phase) * amp * math.sin(math.pi * t)
        pts.append((x1 + dx * t + nx * (arch + wobble), y1 + dy * t + ny * (arch + wobble)))
    return pts


def _rect_overlaps(a: tuple[int, int, int, int], b: tuple[int, int, int, int], pad: int = 3) -> bool:
    return not (a[2] + pad <= b[0] or a[0] >= b[2] + pad or a[3] + pad <= b[1] or a[1] >= b[3] + pad)


def _nudge_rect(
    rect: tuple[int, int, int, int],
    occupied: list[tuple[int, int, int, int]],
    w: int,
    h: int,
) -> tuple[int, int, int, int]:
    rw, rh = rect[2] - rect[0], rect[3] - rect[1]
    if not any(_rect_overlaps(rect, o) for o in occupied):
        return rect
    step = max(14, round(rh * 0.9))
    for mult in range(1, 7):
        for dx, dy in ((0, -step * mult), (0, step * mult), (step * mult, 0), (-step * mult, 0)):
            nx = max(6, min(w - rw - 6, rect[0] + dx))
            ny = max(6, min(h - rh - 6, rect[1] + dy))
            cand = (nx, ny, nx + rw, ny + rh)
            if not any(_rect_overlaps(cand, o) for o in occupied):
                return cand
    return rect


def _draw_arrow_head(
    draw: ImageDraw.ImageDraw,
    tip: tuple[float, float],
    prev: tuple[float, float],
    rgba: tuple[int, int, int, int],
    width: int,
    head_len: float,
    progress: float = 1.0,
) -> None:
    ang = math.atan2(tip[1] - prev[1], tip[0] - prev[0])
    w1 = (tip[0] - head_len * math.cos(ang - 0.52), tip[1] - head_len * math.sin(ang - 0.52))
    w2 = (tip[0] - head_len * math.cos(ang + 0.52), tip[1] - head_len * math.sin(ang + 0.52))
    sh = (0, 0, 0, 110)
    if progress > 0.0:
        p1 = _subpath([tip, w1], min(1.0, progress * 1.45))
        _draw_thick_polyline(draw, [(x + 1, y + 1) for x, y in p1], sh, width + 1)
        _draw_thick_polyline(draw, p1, rgba, width)
    if progress > 0.32:
        p2 = _subpath([tip, w2], (progress - 0.32) / 0.68)
        _draw_thick_polyline(draw, [(x + 1, y + 1) for x, y in p2], sh, width + 1)
        _draw_thick_polyline(draw, p2, rgba, width)


def _draw_pill_label(
    canvas: Image.Image,
    text: str,
    x: float,
    y: float,
    rgba: tuple[int, int, int, int],
    scale: float,
    progress: float = 1.0,
    anchor_above: bool = False,
    anchor_center: bool = False,
    ui_font: bool = False,
    size_tier: str = "md",
    align_right: bool = False,
    align_bottom: bool = False,
    occupied: list[tuple[int, int, int, int]] | None = None,
) -> tuple[int, int, int, int] | None:
    if not text or progress <= 0.05:
        return None
    alpha_factor = clamp01((progress - 0.05) / 0.45)
    tier_px = {"sm": 15, "md": 19, "lg": 25}.get(size_tier, 19)
    if not ui_font and size_tier == "md":
        tier_px = 20
    font = load_ui_font(round(tier_px * scale), bold=True) if ui_font else load_hand_font(round(tier_px * scale))

    tmp = ImageDraw.Draw(canvas)
    bbox = tmp.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad_x = round((9 if size_tier == "sm" else 11) * scale)
    pad_y = round((4 if size_tier == "sm" else 6) * scale)
    box_w, box_h = tw + 2 * pad_x, th + 2 * pad_y

    w, h = canvas.size
    if anchor_center:
        px, py = x - box_w / 2.0, y - box_h / 2.0
    else:
        px = (x - box_w) if align_right else x
        if align_bottom:
            py = y - box_h
        elif anchor_above:
            py = y - box_h - round(6 * scale)
        else:
            py = y
    px = max(6.0, min(px, w - box_w - 6.0))
    py = max(6.0, min(py, h - box_h - 6.0))

    rect = (round(px), round(py), round(px + box_w), round(py + box_h))
    if occupied is not None:
        rect = _nudge_rect(rect, occupied, w, h)
        occupied.append(rect)

    pill_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(pill_layer)
    pdraw.rounded_rectangle(
        rect,
        radius=round(9 * scale),
        fill=(14, 19, 28, round(240 * alpha_factor)),
        outline=(rgba[0], rgba[1], rgba[2], round(242 * alpha_factor)),
        width=max(2, round(2.0 * scale)),
    )
    pdraw.text(
        (rect[0] + pad_x - bbox[0], rect[1] + pad_y - bbox[1]),
        text, font=font, fill=(248, 250, 252, round(255 * alpha_factor)),
    )
    canvas.alpha_composite(pill_layer)
    return rect


def _draw_card(
    draw: ImageDraw.ImageDraw,
    rect: tuple[float, float, float, float],
    title: str,
    detail: str,
    accent: tuple[int, int, int, int],
    scale: float,
    alpha_f: float,
    title_size: int = 18,
    detail_size: int = 14,
    fill_rgb: tuple[int, int, int] = (17, 23, 34),
    badge_num: str | None = None,
) -> None:
    x1, y1, x2, y2 = rect
    r = round(12 * scale)
    draw.rounded_rectangle(
        (x1 + 2 * scale, y1 + 3 * scale, x2 + 2 * scale, y2 + 3 * scale),
        radius=r, fill=(0, 0, 0, round(95 * alpha_f)),
    )
    draw.rounded_rectangle(
        (x1, y1, x2, y2),
        radius=r,
        fill=(fill_rgb[0], fill_rgb[1], fill_rgb[2], round(242 * alpha_f)),
        outline=(accent[0], accent[1], accent[2], round(240 * alpha_f)),
        width=max(2, round(2.4 * scale)),
    )
    # Soft top accent stripe
    draw.rounded_rectangle(
        (x1 + round(10 * scale), y1 + round(2 * scale), x2 - round(10 * scale), y1 + round(5 * scale)),
        radius=2, fill=(accent[0], accent[1], accent[2], round(190 * alpha_f)),
    )

    f_title = load_ui_font(round(title_size * scale), bold=True)
    f_det = load_ui_font(round(detail_size * scale), bold=False)
    tx_left = x1 + round(12 * scale)
    if badge_num:
        br = round(12 * scale)
        bx, by = x1 + round(14 * scale), y1 + round(16 * scale)
        draw.ellipse((bx, by, bx + br * 2, by + br * 2), fill=(accent[0], accent[1], accent[2], round(240 * alpha_f)))
        fb = load_ui_font(round(13 * scale), bold=True)
        bb = draw.textbbox((0, 0), badge_num, font=fb)
        draw.text(
            (bx + br - (bb[2] - bb[0]) / 2 - bb[0], by + br - (bb[3] - bb[1]) / 2 - bb[1]),
            badge_num, font=fb, fill=(10, 14, 22, round(255 * alpha_f)),
        )
        tx_left = bx + br * 2 + round(9 * scale)

    max_tw = max(40.0, x2 - tx_left - round(10 * scale))
    t_lines = _wrap_text(draw, title, f_title, max_tw)[:2]
    d_lines = _wrap_text(draw, detail, f_det, max(40.0, x2 - x1 - round(22 * scale)))[:3]

    cur_y = y1 + round(12 * scale)
    for ln in t_lines:
        draw.text((tx_left, cur_y), ln, font=f_title, fill=(248, 250, 252, round(255 * alpha_f)))
        cur_y += round((title_size + 5) * scale)
    if d_lines:
        cur_y += round(3 * scale)
        for ln in d_lines:
            if cur_y + round(detail_size * scale) > y2 - round(6 * scale):
                break
            draw.text((x1 + round(12 * scale), cur_y), ln, font=f_det, fill=(203, 213, 225, round(245 * alpha_f)))
            cur_y += round((detail_size + 4) * scale)


# =========================================================== Rich Diagram Renderers
def _render_mindmap(canvas: Image.Image, shape: dict[str, Any], scale: float, progress: float) -> None:
    w, h = canvas.size
    cx, cy = norm_to_px(shape["cx"], shape["cy"], w, h)
    area_w = max(360.0, shape["w"] * w)
    area_h = max(240.0, shape["h"] * h)
    branches: list[dict[str, Any]] = shape["branches"]
    if not branches:
        return

    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    root_col = hex_to_rgba(shape.get("color", "#38BDF8"), 245)

    # Split branches cleanly left / right so text is horizontal and never overlaps
    n = len(branches)
    left_n = n // 2
    left_bs = branches[:left_n]
    right_bs = branches[left_n:]

    root_w = min(area_w * 0.25, round(270 * scale))
    root_h = round(78 * scale)
    root_rect = (cx - root_w / 2, cy - root_h / 2, cx + root_w / 2, cy + root_h / 2)

    card_w = min(area_w * 0.29, round(295 * scale))
    trunk_w = max(3, round(3.8 * scale))
    twig_w = max(2, round(2.3 * scale))

    branch_prog = clamp01((progress - 0.10) / 0.90)
    per_b = 1.0 / max(1, n)

    def place_side(side_bs: list[dict[str, Any]], is_right: bool, start_idx: int) -> None:
        m = len(side_bs)
        if m == 0:
            return
        slot_h = area_h / m
        card_h = min(slot_h * 0.78, round(108 * scale))
        top_y = cy - area_h / 2
        if is_right:
            bx1 = min(w - card_w - round(16 * scale), cx + root_w / 2 + max(round(52 * scale), area_w * 0.085))
        else:
            bx1 = max(round(16 * scale), cx - root_w / 2 - max(round(52 * scale), area_w * 0.085) - card_w)
        bx2 = bx1 + card_w

        for j, b in enumerate(side_bs):
            idx = start_idx + j
            bp = clamp01((branch_prog - idx * per_b * 0.75) / max(0.28, per_b * 1.15))
            if bp <= 0.0:
                continue
            b_cy = top_y + slot_h * (j + 0.5)
            by1 = max(round(18 * scale), b_cy - card_h / 2)
            by2 = min(h - round(18 * scale), by1 + card_h)
            col = hex_to_rgba(b.get("color") or BRANCH_PALETTE[idx % len(BRANCH_PALETTE)], 245)

            # Smooth organic Bezier branch from root edge to branch card edge
            p0 = (root_rect[2] if is_right else root_rect[0], cy)
            p3 = (bx1 if is_right else bx2, (by1 + by2) / 2)
            mid_x = p0[0] + (p3[0] - p0[0]) * 0.52
            curve = _bezier_points(p0, (mid_x, p0[1]), (mid_x, p3[1]), p3, steps=26)
            line_p = clamp01(bp / 0.55)
            _draw_thick_polyline(draw, _subpath(curve, line_p), col, trunk_w)

            # Branch card fades in smoothly once curve reaches it
            card_p = clamp01((bp - 0.30) / 0.45)
            if card_p > 0.02:
                _draw_card(
                    draw, (bx1, by1, bx2, by2),
                    b.get("title", ""), b.get("detail", ""),
                    col, scale, card_p, title_size=16, detail_size=13,
                )

            # Optional tiny sub-chips stacked neatly beside/below card
            items = b.get("items") or []
            if items and bp > 0.65:
                sub_p = clamp01((bp - 0.65) / 0.35)
                f_sub = load_ui_font(round(12 * scale), bold=False)
                sx_cur = bx1 + round(6 * scale)
                sy_cur = by2 + round(6 * scale)
                if sy_cur + round(24 * scale) < h - round(10 * scale):
                    for it in items[:3]:
                        bb = draw.textbbox((0, 0), it, font=f_sub)
                        iw = (bb[2] - bb[0]) + round(14 * scale)
                        ih = round(22 * scale)
                        if sx_cur + iw > bx2 + round(28 * scale):
                            break
                        draw.rounded_rectangle(
                            (sx_cur, sy_cur, sx_cur + iw, sy_cur + ih),
                            radius=round(7 * scale),
                            fill=(22, 30, 44, round(230 * sub_p)),
                            outline=(col[0], col[1], col[2], round(190 * sub_p)),
                            width=max(1, round(1.5 * scale)),
                        )
                        draw.line(
                            [(sx_cur + iw / 2, by2), (sx_cur + iw / 2, sy_cur)],
                            fill=(col[0], col[1], col[2], round(170 * sub_p)), width=twig_w,
                        )
                        draw.text(
                            (sx_cur + round(7 * scale), sy_cur + round(3 * scale)),
                            it, font=f_sub, fill=(226, 232, 240, round(245 * sub_p)),
                        )
                        sx_cur += iw + round(6 * scale)

    # Optional map title in a crisp frosted pill above root so it never clashes with page text
    if shape.get("title"):
        _draw_pill_label(
            canvas, shape["title"], cx,
            max(round(92 * scale), cy - area_h / 2 - round(30 * scale)),
            root_col, scale, progress=clamp01(progress * 2.5),
            anchor_center=True, ui_font=True, size_tier="md",
        )

    place_side(left_bs, False, 0)
    place_side(right_bs, True, len(left_bs))

    # Draw glowing root node on top of branch origins
    rp = clamp01(progress * 3.0)
    _draw_card(
        draw, root_rect, shape["root"], shape.get("subtitle", ""),
        root_col, scale, rp, title_size=20, detail_size=13, fill_rgb=(19, 32, 54),
    )
    canvas.alpha_composite(layer)


def _render_flowchart(canvas: Image.Image, shape: dict[str, Any], scale: float, progress: float) -> None:
    w, h = canvas.size
    x0, y0 = norm_to_px(shape["x"], shape["y"], w, h)
    fw = max(240.0, min(w - x0 - 16.0, shape["w"] * w))
    fh = max(120.0, min(h - y0 - 16.0, shape["h"] * h))
    steps: list[dict[str, Any]] = shape["steps"]
    if not steps:
        return
    horiz = shape.get("direction", "horizontal") != "vertical"
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    accent = hex_to_rgba(shape.get("color", "#38BDF8"), 245)

    n = len(steps)
    title_off = round(42 * scale) if shape.get("title") else 0.0
    if shape.get("title"):
        _draw_pill_label(
            canvas, shape["title"], x0, y0, accent, scale,
            progress=clamp01(progress * 3), ui_font=True, size_tier="sm",
        )

    inner_y = y0 + title_off
    inner_h = max(90.0, fh - title_off)
    has_edges = any(st.get("edge") for st in steps[:-1])
    gap = round(((58 if has_edges else 40) if horiz else 30) * scale)
    if horiz:
        card_w = max(round(120 * scale), (fw - gap * (n - 1)) / n)
        card_h = min(inner_h, round(130 * scale))
    else:
        card_w = fw
        card_h = max(round(60 * scale), (inner_h - gap * (n - 1)) / n)

    arrow_w = max(2, round(3.0 * scale))
    per = 1.0 / n
    pending_edges: list[tuple[str, float, float, tuple[int, int, int, int], float]] = []

    for i, st in enumerate(steps):
        sp = clamp01((progress - i * per * 0.78) / max(0.24, per * 1.15))
        if sp <= 0.0:
            break
        col = hex_to_rgba(st.get("color") or BRANCH_PALETTE[i % len(BRANCH_PALETTE)], 245)
        cx1 = x0 + (i * (card_w + gap) if horiz else 0)
        cy1 = inner_y + (0 if horiz else i * (card_h + gap))
        rect = (cx1, cy1, cx1 + card_w, cy1 + card_h)
        _draw_card(
            draw, rect, st.get("title", f"Step {i+1}"), st.get("detail", ""),
            col, scale, clamp01(sp * 1.8), title_size=15, detail_size=13,
            badge_num=str(i + 1),
        )

        if i < n - 1 and sp > 0.45:
            ap = clamp01((sp - 0.45) / 0.55)
            if horiz:
                p_start = (rect[2] + 3 * scale, (rect[1] + rect[3]) / 2)
                p_end = (rect[2] + gap - 4 * scale, (rect[1] + rect[3]) / 2)
            else:
                p_start = ((rect[0] + rect[2]) / 2, rect[3] + 3 * scale)
                p_end = ((rect[0] + rect[2]) / 2, rect[3] + gap - 4 * scale)
            pts = _subpath([p_start, p_end], ap)
            _draw_thick_polyline(draw, pts, accent, arrow_w)
            if ap > 0.72:
                _draw_arrow_head(draw, p_end, p_start, accent, arrow_w, max(10.0, 14 * scale), (ap - 0.72) / 0.28)
            if st.get("edge") and ap > 0.5:
                mx = (p_start[0] + p_end[0]) / 2
                my = (p_start[1] + p_end[1]) / 2 - (round(22 * scale) if horiz else 0)
                pending_edges.append((st["edge"], mx, my, col, ap))

    # Composite cards + arrows FIRST, then draw edge label pills cleanly on top!
    canvas.alpha_composite(layer)
    for txt, mx, my, col, ap in pending_edges:
        _draw_pill_label(
            canvas, txt, mx, my, col, scale * 0.80,
            progress=ap, anchor_center=True, ui_font=True, size_tier="sm",
        )


def _render_compare(canvas: Image.Image, shape: dict[str, Any], scale: float, progress: float) -> None:
    w, h = canvas.size
    x1, y1 = norm_to_px(shape["x"], shape["y"], w, h)
    cw = max(320.0, min(w - x1 - 16.0, shape["w"] * w))
    ch = max(160.0, min(h - y1 - 16.0, shape["h"] * h))
    x2, y2 = x1 + cw, y1 + ch
    rows: list[list[str]] = shape["rows"]
    if not rows:
        return

    alpha_f = clamp01(progress * 2.2)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    # Outer frosted board
    draw.rounded_rectangle(
        (x1, y1, x2, y2), radius=round(14 * scale),
        fill=(14, 19, 28, round(242 * alpha_f)),
        outline=(100, 116, 139, round(220 * alpha_f)),
        width=max(2, round(2.2 * scale)),
    )
    top_y = y1
    if shape.get("title"):
        ft = load_ui_font(round(19 * scale), bold=True)
        bb = draw.textbbox((0, 0), shape["title"], font=ft)
        draw.text(((x1 + x2 - (bb[2] - bb[0])) / 2, top_y + round(10 * scale)), shape["title"], font=ft, fill=(248, 250, 252, round(255 * alpha_f)))
        top_y += round(42 * scale)

    mid_x = (x1 + x2) / 2
    hdr_h = round(38 * scale)
    lcol = hex_to_rgba(shape.get("left_color", "#38BDF8"), round(240 * alpha_f))
    rcol = hex_to_rgba(shape.get("right_color", "#34D399"), round(240 * alpha_f))

    draw.rectangle((x1 + 2, top_y, mid_x, top_y + hdr_h), fill=(lcol[0], lcol[1], lcol[2], round(55 * alpha_f)))
    draw.rectangle((mid_x, top_y, x2 - 2, top_y + hdr_h), fill=(rcol[0], rcol[1], rcol[2], round(55 * alpha_f)))
    fh = load_ui_font(round(16 * scale), bold=True)
    for txt, ax, col in ((shape.get("left_title", "A"), x1 + round(14 * scale), lcol), (shape.get("right_title", "B"), mid_x + round(14 * scale), rcol)):
        draw.text((ax, top_y + round(9 * scale)), txt, font=fh, fill=col)

    draw.line([(mid_x, top_y), (mid_x, y2 - 2)], fill=(71, 85, 105, round(220 * alpha_f)), width=max(1, round(2 * scale)))
    body_top = top_y + hdr_h
    row_h = (y2 - body_top) / len(rows)
    fr = load_ui_font(round(14 * scale), bold=False)

    for i, (lt, rt) in enumerate(rows):
        rp = clamp01((progress - 0.15 - i * (0.7 / len(rows))) * 2.8)
        if rp <= 0.0:
            break
        ry = body_top + i * row_h
        draw.line([(x1 + 4, ry), (x2 - 4, ry)], fill=(51, 65, 85, round(200 * rp)), width=1)
        for cell_txt, cx in ((lt, x1 + round(14 * scale)), (rt, mid_x + round(14 * scale))):
            lines = _wrap_text(draw, cell_txt, fr, (cw / 2) - round(26 * scale))[:3]
            ly = ry + round(9 * scale)
            for ln in lines:
                draw.text((cx, ly), ln, font=fr, fill=(226, 232, 240, round(250 * rp)))
                ly += round(18 * scale)

    canvas.alpha_composite(layer)


def _render_bracket(canvas: Image.Image, shape: dict[str, Any], scale: float, progress: float, occupied: list[tuple[int, int, int, int]]) -> None:
    w, h = canvas.size
    x, y1 = norm_to_px(shape["x"], shape["y1"], w, h)
    _, y2 = norm_to_px(shape["x"], shape["y2"], w, h)
    if y2 < y1:
        y1, y2 = y2, y1
    span = max(24.0, y2 - y1)
    side_right = shape.get("side", "right") != "left"
    sgn = 1.0 if side_right else -1.0
    bulge = min(22.0 * scale, max(12.0 * scale, span * 0.12))
    mid_y = (y1 + y2) / 2.0
    col = hex_to_rgba(shape.get("color", "#FF9500"), 245)
    wd = smart_stroke_width(shape, span, scale, min_px=2.4, max_px=4.0)

    pts = (
        _bezier_points((x, y1), (x + sgn * bulge * 0.9, y1), (x + sgn * bulge * 0.35, mid_y), (x + sgn * bulge, mid_y), 14)
        + _bezier_points((x + sgn * bulge, mid_y), (x + sgn * bulge * 0.35, mid_y), (x + sgn * bulge * 0.9, y2), (x, y2), 14)[1:]
    )
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    sp = _subpath(pts, progress)
    _draw_thick_polyline(draw, [(px + 1.2, py + 1.2) for px, py in sp], (0, 0, 0, 115), wd + 1)
    _draw_thick_polyline(draw, sp, col, wd)
    canvas.alpha_composite(layer)

    if shape.get("label") and progress > 0.65:
        _draw_pill_label(
            canvas, shape["label"],
            x + sgn * (bulge + round(8 * scale)), mid_y - round(14 * scale),
            col, scale, progress=(progress - 0.65) / 0.35,
            size_tier="sm", align_right=not side_right, occupied=occupied,
        )


# =========================================================== Single Shape Render
def render_shape_onto(
    canvas: Image.Image,
    shape: dict[str, Any],
    seed: int,
    scale: float = 1.0,
    progress: float = 1.0,
    occupied: list[tuple[int, int, int, int]] | None = None,
) -> None:
    w, h = canvas.size
    rng = random.Random(seed)
    stype = shape["type"]

    if stype == "mindmap":
        _render_mindmap(canvas, shape, scale, progress)
        return
    if stype == "flowchart":
        _render_flowchart(canvas, shape, scale, progress)
        return
    if stype == "compare":
        _render_compare(canvas, shape, scale, progress)
        return
    if stype == "bracket":
        _render_bracket(canvas, shape, scale, progress, occupied if occupied is not None else [])
        return

    rgba = hex_to_rgba(shape.get("color", "#FF3B30"), 240)
    shadow_rgba = (0, 0, 0, 115)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    def stroke_with_shadow(pts: list[tuple[float, float]], wd: int, dashed: bool = False) -> None:
        if len(pts) < 2:
            return
        sh = [(x + 1.2 * scale, y + 1.2 * scale) for x, y in pts]
        _draw_thick_polyline(draw, sh, shadow_rgba, wd + 1, dashed=dashed)
        _draw_thick_polyline(draw, pts, rgba, wd, dashed=dashed)

    if stype == "highlight":
        x1, y1 = norm_to_px(shape["x1"], shape["y1"], w, h)
        x2, y2 = norm_to_px(shape["x2"], shape["y2"], w, h)
        if x2 < x1:
            x1, x2 = x2, x1
        if y2 < y1:
            y1, y2 = y2, y1
        end_x = x1 + (x2 - x1) * clamp01(progress)
        hl_col = hex_to_rgba(shape.get("color", "#FFD60A"), 82)
        draw.rounded_rectangle((x1, y1, max(x1 + 4, end_x), y2), radius=max(4, round((y2 - y1) * 0.25)), fill=hl_col)
        canvas.alpha_composite(layer)

    elif stype == "circle":
        cx, cy = norm_to_px(shape["cx"], shape["cy"], w, h)
        rx = max(10.0, shape["rx"] * w)
        ry = max(10.0, shape["ry"] * h)
        wd = smart_stroke_width(shape, min(rx, ry) * 2.0, scale, min_px=2.2, max_px=5.5)
        pts = _ellipse_points(cx, cy, rx, ry, rng)
        stroke_with_shadow(_subpath(pts, progress), wd, dashed=bool(shape.get("dashed", False)))
        canvas.alpha_composite(layer)
        if shape.get("label") and progress > 0.65:
            below = shape.get("label_pos") == "below"
            _draw_pill_label(
                canvas, shape["label"], cx - rx * 0.5,
                cy + ry + round(7 * scale) if below else cy - ry,
                rgba, scale, progress=(progress - 0.65) / 0.35,
                anchor_above=not below, size_tier="sm", occupied=occupied,
            )

    elif stype == "heart":
        cx, cy = norm_to_px(shape["cx"], shape["cy"], w, h)
        radius_px = max(24.0, shape["r"] * min(w, h))
        wd = smart_stroke_width(shape, radius_px * 1.4, scale, min_px=2.8, max_px=6.0)
        pts = _heart_points(cx, cy, radius_px, rng)
        if progress > 0.55 and shape.get("fill", True):
            fa = round(68 * clamp01((progress - 0.55) / 0.45))
            if fa > 0:
                draw.polygon(pts, fill=(rgba[0], rgba[1], rgba[2], fa))
        stroke_with_shadow(_subpath(pts, progress), wd)
        canvas.alpha_composite(layer)
        if shape.get("label") and progress > 0.7:
            below = shape.get("label_pos") == "below"
            _draw_pill_label(
                canvas, shape["label"], cx - radius_px * 0.5,
                cy + radius_px + round(9 * scale) if below else cy - radius_px * 0.95,
                rgba, scale, progress=(progress - 0.7) / 0.3,
                anchor_above=not below, size_tier="sm", occupied=occupied,
            )

    elif stype == "path":
        raw_pts = [norm_to_px(px, py, w, h) for px, py in shape["points"]]
        if len(raw_pts) >= 2:
            if shape.get("closed") and math.hypot(raw_pts[0][0] - raw_pts[-1][0], raw_pts[0][1] - raw_pts[-1][1]) > 4.0:
                raw_pts.append(raw_pts[0])
            xs, ys = [p[0] for p in raw_pts], [p[1] for p in raw_pts]
            span = max(max(xs) - min(xs), max(ys) - min(ys))
            wd = smart_stroke_width(shape, span * 0.65, scale, min_px=2.2, max_px=5.5)
            smooth = _catmull_rom(raw_pts, samples_per_seg=6) if shape.get("smooth", True) else raw_pts
            if shape.get("closed") and shape.get("fill") and progress > 0.55 and len(smooth) >= 3:
                draw.polygon(smooth, fill=(rgba[0], rgba[1], rgba[2], round(50 * clamp01((progress - 0.55) / 0.45))))
            stroke_with_shadow(_subpath(smooth, progress), wd, dashed=bool(shape.get("dashed", False)))
            canvas.alpha_composite(layer)
            if shape.get("label") and progress > 0.7:
                _draw_pill_label(
                    canvas, shape["label"], min(xs),
                    max(ys) + round(8 * scale) if shape.get("label_pos") == "below" else min(ys),
                    rgba, scale, progress=(progress - 0.7) / 0.3,
                    anchor_above=shape.get("label_pos") != "below", size_tier="sm", occupied=occupied,
                )

    elif stype == "box":
        x1, y1 = norm_to_px(shape["x1"], shape["y1"], w, h)
        x2, y2 = norm_to_px(shape["x2"], shape["y2"], w, h)
        if x2 < x1:
            x1, x2 = x2, x1
        if y2 < y1:
            y1, y2 = y2, y1
        wd = smart_stroke_width(shape, min(x2 - x1, y2 - y1) * 1.3, scale, min_px=2.2, max_px=5.2)
        fa = round(32 * clamp01(progress))
        if fa > 0:
            draw.rounded_rectangle((x1, y1, x2, y2), radius=round(6 * scale), fill=(rgba[0], rgba[1], rgba[2], fa))
        amp = 1.6 * scale
        pts = (
            _wobbly_segment(x1, y1, x2, y1, rng, amp=amp, steps=12)
            + _wobbly_segment(x2, y1, x2, y2, rng, amp=amp, steps=12)[1:]
            + _wobbly_segment(x2, y2, x1, y2, rng, amp=amp, steps=12)[1:]
            + _wobbly_segment(x1, y2, x1, y1, rng, amp=amp, steps=12)[1:]
        )
        stroke_with_shadow(_subpath(pts, progress), wd, dashed=bool(shape.get("dashed", False)))
        canvas.alpha_composite(layer)
        if shape.get("label") and progress > 0.65:
            _draw_pill_label(
                canvas, shape["label"], x1, y1, rgba, scale,
                progress=(progress - 0.65) / 0.35, anchor_above=True,
                size_tier="sm", occupied=occupied,
            )

    elif stype == "underline":
        x1, y1 = norm_to_px(shape["x1"], shape["y1"], w, h)
        x2, y2 = norm_to_px(shape["x2"], shape["y2"], w, h)
        wd = smart_stroke_width(shape, abs(x2 - x1) * 0.25, scale, min_px=2.2, max_px=4.5)
        pts = _wobbly_segment(x1, y1, x2, y2, rng, amp=2.0 * scale, steps=22)
        stroke_with_shadow(_subpath(pts, progress), wd)
        canvas.alpha_composite(layer)
        if shape.get("label") and progress > 0.65:
            _draw_pill_label(
                canvas, shape["label"], min(x1, x2), max(y1, y2) + round(7 * scale),
                rgba, scale, progress=(progress - 0.65) / 0.35,
                anchor_above=False, size_tier="sm", occupied=occupied,
            )

    elif stype == "arrow":
        x1, y1 = norm_to_px(shape["x1"], shape["y1"], w, h)
        x2, y2 = norm_to_px(shape["x2"], shape["y2"], w, h)
        dist = math.hypot(x2 - x1, y2 - y1)
        wd = smart_stroke_width(shape, dist * 0.45, scale, min_px=2.4, max_px=4.8)
        curve_amt = shape.get("curve")
        curve = (float(curve_amt) * min(55.0 * scale, dist * 0.22)) if isinstance(curve_amt, (int, float)) else min(24.0 * scale, dist * 0.11) * (1 if seed % 2 == 0 else -1)
        shaft = _wobbly_segment(x1, y1, x2, y2, rng, amp=1.2 * scale, steps=24, curve_offset=curve)
        stroke_with_shadow(_subpath(shaft, clamp01(progress / 0.78)), wd, dashed=bool(shape.get("dashed", False)))
        if progress > 0.72 and len(shaft) >= 3:
            head_len = max(11.0 * scale, min(24.0 * scale, dist * 0.24))
            _draw_arrow_head(draw, (x2, y2), shaft[-3], rgba, wd, head_len, (progress - 0.72) / 0.28)
        canvas.alpha_composite(layer)
        if shape.get("label") and progress > 0.72:
            mid = shaft[len(shaft) // 2]
            _draw_pill_label(
                canvas, shape["label"], mid[0], mid[1] - round(4 * scale),
                rgba, scale, progress=(progress - 0.72) / 0.28,
                anchor_center=True, ui_font=True, size_tier="sm", occupied=occupied,
            )

    elif stype == "text":
        x, y = norm_to_px(shape["x"], shape["y"], w, h)
        _draw_pill_label(
            canvas, shape["text"], x, y, rgba, scale, progress=progress,
            anchor_above=False, size_tier=str(shape.get("size") or "md"),
            occupied=occupied,
        )


def render_all_shapes(
    size: tuple[int, int],
    shapes: list[dict[str, Any]],
    scale: float = 1.0,
    partial_index: int | None = None,
    partial_progress: float = 1.0,
    backdrop_dim: float = 0.0,
    status_badge: str | None = None,
) -> Image.Image:
    """Render optional frosted backdrop dim + all shapes with collision-free labels."""
    dim_alpha = round(max(0.0, min(0.76, float(backdrop_dim or 0.0))) * 255)
    canvas = Image.new("RGBA", size, (8, 12, 20, dim_alpha))
    occupied: list[tuple[int, int, int, int]] = []

    for i, shape in enumerate(shapes):
        if partial_index is not None:
            if i < partial_index:
                prog = 1.0
            elif i == partial_index:
                prog = partial_progress
            else:
                break
        else:
            prog = 1.0
        render_shape_onto(canvas, shape, seed=100 + i * 37, scale=scale, progress=prog, occupied=occupied)

    if status_badge:
        w, h = size
        _draw_pill_label(
            canvas, status_badge, w - round(20 * scale), h - round(20 * scale),
            (56, 189, 248, 255), scale * 0.9, progress=1.0,
            ui_font=True, size_tier="sm", align_right=True, align_bottom=True,
        )
    return canvas
