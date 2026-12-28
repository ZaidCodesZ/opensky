// Native vector SVG doodle, visual map, and OCR word-snap engine for Opensky.
// UMD module: works directly in Electron overlay.html (window.Doodle) and in
// Node main/tests (require("./doodle")).
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.Doodle = api;
})(typeof globalThis !== "undefined" ? globalThis : this, () => {
  const DOODLE_KINDS = [
    "circle",
    "highlight",
    "underline",
    "arrow",
    "bracket",
    "heart",
    "path",
    "mindmap",
    "flowchart",
    "compare",
    "clear",
  ];

  // Safe token-mapped palette (keeps colors harmonized with Opensky tokens.css).
  const COLOR_TOKENS = {
    accent: "var(--color-accent)",
    sky: "var(--color-sky)",
    ice: "var(--color-ice)",
    indigo: "var(--color-indigo)",
    ok: "var(--color-ok)",
    warn: "var(--color-warn)",
    stop: "var(--color-stop)",
    primary: "var(--color-primary)",
  };
  const BRANCH_KEYS = ["sky", "ok", "warn", "ice", "stop", "accent"];
  const SAFE_HEX = /^#[\da-f]{3}(?:[\da-f]{3})?$/i;

  function clamp(v, lo, hi) {
    return Math.max(lo, Math.min(hi, v));
  }

  function resolveColor(color, fallbackKey = "sky") {
    if (typeof color === "string") {
      const c = color.trim().toLowerCase();
      if (Object.hasOwn(COLOR_TOKENS, c)) return COLOR_TOKENS[c];
      if (c === "red" || c === "pink" || c === "rose") return COLOR_TOKENS.stop;
      if (c === "green" || c === "mint") return COLOR_TOKENS.ok;
      if (c === "yellow" || c === "orange" || c === "amber")
        return COLOR_TOKENS.warn;
      if (c === "blue") return COLOR_TOKENS.sky;
      if (c === "cyan" || c === "aqua") return COLOR_TOKENS.ice;
      if (c === "purple" || c === "violet") return COLOR_TOKENS.indigo;
      if (c === "white") return COLOR_TOKENS.primary;
      if (SAFE_HEX.test(c)) return c;
    }
    return COLOR_TOKENS[fallbackKey] || COLOR_TOKENS.sky;
  }

  // Deterministic lightweight RNG so strokes never flicker across frames.
  function seeded(seed) {
    let s = (Math.floor(seed) || 1) >>> 0;
    return () => {
      s = (s * 1664525 + 1013904223) >>> 0;
      return s / 4294967296;
    };
  }

  // Adaptive stroke thickness scaled to physical feature dimensions.
  function smartStrokeWidth(kind, widthPx, heightPx, hint = "auto") {
    if (typeof hint === "number" && Number.isFinite(hint))
      return clamp(hint, 1.5, 9);
    const h = String(hint || "auto")
      .trim()
      .toLowerCase();
    if (h === "thin" || h === "fine" || h === "small") return 2.2;
    if (h === "normal" || h === "medium") return 3.2;
    if (h === "bold" || h === "thick" || h === "marker") return 4.8;

    const dim =
      kind === "underline"
        ? Math.max(12, Math.abs(widthPx) * 0.25)
        : Math.max(12, Math.min(Math.abs(widthPx || 40), Math.abs(heightPx || 40)));
    if (dim < 26) return 2.1;
    if (dim < 48) return 2.7;
    if (dim < 96) return 3.3;
    if (dim < 180) return 4.0;
    return 4.8;
  }

  // Exact OCR phrase/word bounding-box snapper built on Opensky's pointing.js words.
  // Returns { x, y, w, h } in 0..1000 space, or null if no reliable match exists.
  // Disambiguates duplicate words on screen by choosing the closest match to fallback.
  function snapToWordBox(words, targetText, width, height, fallback = null) {
    if (!Array.isArray(words) || !words.length || !width || !height) return null;
    const clean = (s) =>
      String(s || "")
        .toLowerCase()
        .replace(/[^a-z0-9<>=+\-*/]+/g, " ")
        .trim();
    const normTarget = clean(targetText);
    if (!normTarget) return null;
    const tokens = normTarget.split(/\s+/).filter(Boolean);
    if (!tokens.length) return null;

    // Group words into reading-order lines using pointing.js flags (& 2 = end of line).
    const lines = [];
    let current = [];
    for (const word of words) {
      const text = clean(word.text);
      if (text && word.rect) current.push({ ...word, cleanText: text });
      if (word.flags & 2) {
        if (current.length) lines.push(current);
        current = [];
      }
    }
    if (current.length) lines.push(current);

    const candidates = [];
    for (const line of lines) {
      for (let i = 0; i <= line.length - tokens.length; i++) {
        const slice = line.slice(i, i + tokens.length);
        const joined = slice.map((w) => w.cleanText).join(" ");
        const exact = joined === normTarget;
        const loose =
          !exact &&
          slice.every((w, k) => w.cleanText.includes(tokens[k]) || tokens[k].includes(w.cleanText)) &&
          tokens[0].length >= 3;
        if (!exact && !loose) continue;
        const minConf = Math.min(...slice.map((w) => Number(w.confidence ?? 0.8)));
        if (minConf < (exact ? 0.55 : 0.72)) continue;
        const left = Math.min(...slice.map((w) => w.rect.left));
        const top = Math.min(...slice.map((w) => w.rect.top));
        const right = Math.max(...slice.map((w) => w.rect.right));
        const bottom = Math.max(...slice.map((w) => w.rect.bottom));
        const box = {
          x: clamp(Math.round((1000 * left) / width), 0, 999),
          y: clamp(Math.round((1000 * top) / height), 0, 999),
          w: clamp(Math.round((1000 * (right - left)) / width), 4, 1000),
          h: clamp(Math.round((1000 * (bottom - top)) / height), 4, 1000),
          score: (exact ? 10 : 5) + minConf,
        };
        if (box.x + box.w > 1000) box.w = 1000 - box.x;
        if (box.y + box.h > 1000) box.h = 1000 - box.y;
        candidates.push(box);
      }
    }
    if (!candidates.length) return null;
    if (candidates.length === 1) {
      const { x, y, w, h } = candidates[0];
      return { x, y, w, h };
    }
    if (fallback && Number.isFinite(fallback.x) && Number.isFinite(fallback.y)) {
      const fcx = fallback.x + (fallback.w || 0) / 2;
      const fcy = fallback.y + (fallback.h || 0) / 2;
      candidates.sort((a, b) => {
        const da = Math.hypot(a.x + a.w / 2 - fcx, a.y + a.h / 2 - fcy);
        const db = Math.hypot(b.x + b.w / 2 - fcx, b.y + b.h / 2 - fcy);
        return da - db;
      });
      const { x, y, w, h } = candidates[0];
      return { x, y, w, h };
    }
    // Without a position hint, prefer the highest-confidence exact match only if unique.
    candidates.sort((a, b) => b.score - a.score);
    if (candidates[0].score - candidates[1].score < 1) return null;
    const { x, y, w, h } = candidates[0];
    return { x, y, w, h };
  }

  // Smooth cubic Bezier path through points (Catmull-Rom -> cubic Bezier).
  function smoothFreehandPath(points, closed = false) {
    if (!Array.isArray(points) || points.length < 2) return "";
    const pts = points.map((p) =>
      Array.isArray(p) ? { x: +p[0], y: +p[1] } : { x: +p.x, y: +p.y },
    );
    if (pts.length === 2)
      return `M ${pts[0].x.toFixed(1)} ${pts[0].y.toFixed(1)} L ${pts[1].x.toFixed(1)} ${pts[1].y.toFixed(1)}`;
    const ring = closed ? [pts.at(-1), ...pts, pts[0], pts[1]] : [pts[0], ...pts, pts.at(-1)];
    const cmds = [`M ${pts[0].x.toFixed(1)} ${pts[0].y.toFixed(1)}`];
    for (let i = 1; i < ring.length - 2; i++) {
      const p0 = ring[i - 1],
        p1 = ring[i],
        p2 = ring[i + 1],
        p3 = ring[i + 2];
      const c1x = p1.x + (p2.x - p0.x) / 6;
      const c1y = p1.y + (p2.y - p0.y) / 6;
      const c2x = p2.x - (p3.x - p1.x) / 6;
      const c2y = p2.y - (p3.y - p1.y) / 6;
      cmds.push(
        `C ${c1x.toFixed(1)} ${c1y.toFixed(1)} ${c2x.toFixed(1)} ${c2y.toFixed(1)} ${p2.x.toFixed(1)} ${p2.y.toFixed(1)}`,
      );
    }
    if (closed) cmds.push("Z");
    return cmds.join(" ");
  }

  // Smooth Apple-Pencil-style hand-drawn ellipse with subtle organic overshoot loop.
  function organicEllipsePath(cx, cy, rx, ry, seed = 7) {
    const rng = seeded(seed);
    const start = -Math.PI / 2 + (rng() - 0.5) * 0.45;
    const sweep = Math.PI * 2 * 1.08;
    const steps = 16;
    const phase1 = rng() * Math.PI * 2;
    const phase2 = rng() * Math.PI * 2;
    const pts = [];
    for (let i = 0; i <= steps; i++) {
      const t = i / steps;
      const theta = start + t * sweep;
      const wob =
        1 +
        0.028 * Math.sin(2.4 * theta + phase1) +
        0.016 * Math.cos(4.1 * theta + phase2);
      const spiral = 1 + 0.028 * (t - 0.5);
      pts.push({
        x: cx + Math.cos(theta) * rx * wob * spiral,
        y: cy + Math.sin(theta) * ry * wob * spiral,
      });
    }
    return smoothFreehandPath(pts, false);
  }

  // Tapered slight-wave underline that hugs text baselines cleanly.
  function wavyUnderlinePath(x1, y1, x2, y2, amp = 2.0, seed = 11) {
    const rng = seeded(seed);
    const phase = rng() * Math.PI * 2;
    const dx = x2 - x1,
      dy = y2 - y1;
    const len = Math.hypot(dx, dy) || 1;
    const nx = -dy / len,
      ny = dx / len;
    const steps = Math.max(8, Math.min(20, Math.round(len / 18)));
    const pts = [];
    for (let i = 0; i <= steps; i++) {
      const t = i / steps;
      const wave = Math.sin(t * Math.PI * 2.5 + phase) * amp * Math.sin(t * Math.PI);
      pts.push({ x: x1 + dx * t + nx * wave, y: y1 + dy * t + ny * wave });
    }
    return smoothFreehandPath(pts, false);
  }

  // Smooth quadratic Bezier arrow shaft + crisp proportional arrowhead + midpoint.
  function curvedArrowData(x1, y1, x2, y2, curve = null, seed = 13) {
    const dx = x2 - x1,
      dy = y2 - y1;
    const dist = Math.hypot(dx, dy) || 1;
    const nx = -dy / dist,
      ny = dx / dist;
    const sign = seed % 2 === 0 ? 1 : -1;
    const offset =
      typeof curve === "number" && Number.isFinite(curve)
        ? clamp(curve, -1.5, 1.5) * Math.min(60, dist * 0.24)
        : Math.min(28, dist * 0.12) * sign;
    const cpx = (x1 + x2) / 2 + nx * offset;
    const cpy = (y1 + y2) / 2 + ny * offset;
    const shaft = `M ${x1.toFixed(1)} ${y1.toFixed(1)} Q ${cpx.toFixed(1)} ${cpy.toFixed(1)} ${x2.toFixed(1)} ${y2.toFixed(1)}`;
    // Tangent at t = 1 is (x2 - cpx, y2 - cpy)
    const ang = Math.atan2(y2 - cpy, x2 - cpx);
    const headLen = clamp(dist * 0.2, 11, 22);
    const w1x = x2 - headLen * Math.cos(ang - 0.5),
      w1y = y2 - headLen * Math.sin(ang - 0.5);
    const w2x = x2 - headLen * Math.cos(ang + 0.5),
      w2y = y2 - headLen * Math.sin(ang + 0.5);
    const head = `M ${w1x.toFixed(1)} ${w1y.toFixed(1)} L ${x2.toFixed(1)} ${y2.toFixed(1)} L ${w2x.toFixed(1)} ${w2y.toFixed(1)}`;
    // Quadratic midpoint at t = 0.5
    const midX = 0.25 * x1 + 0.5 * cpx + 0.25 * x2;
    const midY = 0.25 * y1 + 0.5 * cpy + 0.25 * y2;
    return { shaft, head, midX, midY, dist };
  }

  // Symmetric SVG curly brace ({ or }).
  function curlyBracePath(x, y1, y2, side = "right") {
    const top = Math.min(y1, y2),
      bot = Math.max(y1, y2);
    const span = Math.max(20, bot - top);
    const sgn = side === "left" ? -1 : 1;
    const bulge = clamp(span * 0.12, 12, 24);
    const mid = (top + bot) / 2;
    const tipX = x + sgn * bulge;
    return [
      `M ${x.toFixed(1)} ${top.toFixed(1)}`,
      `C ${(x + sgn * bulge * 0.85).toFixed(1)} ${top.toFixed(1)} ${(x + sgn * bulge * 0.3).toFixed(1)} ${mid.toFixed(1)} ${tipX.toFixed(1)} ${mid.toFixed(1)}`,
      `C ${(x + sgn * bulge * 0.3).toFixed(1)} ${mid.toFixed(1)} ${(x + sgn * bulge * 0.85).toFixed(1)} ${bot.toFixed(1)} ${x.toFixed(1)} ${bot.toFixed(1)}`,
    ].join(" ");
  }

  // Exact symmetric parametric heart SVG path.
  function heartPath(cx, cy, radius) {
    const sc = Math.max(8, radius) / 16.5;
    const steps = 48;
    const pts = [];
    for (let i = 0; i < steps; i++) {
      const t = (i / steps) * Math.PI * 2;
      const hx = 16 * Math.sin(t) ** 3;
      const hy = -(
        13 * Math.cos(t) -
        5 * Math.cos(2 * t) -
        2 * Math.cos(3 * t) -
        Math.cos(4 * t)
      );
      pts.push({ x: cx + hx * sc, y: cy + (hy - 1) * sc });
    }
    return smoothFreehandPath(pts, true);
  }

  // Lightweight collision nudger for callout/label pills.
  function nudgeRect(rect, occupied, maxW, maxH) {
    const overlaps = (a, b, pad = 4) =>
      !(
        a.left + a.width + pad <= b.left ||
        a.left >= b.left + b.width + pad ||
        a.top + a.height + pad <= b.top ||
        a.top >= b.top + b.height + pad
      );
    if (!occupied.some((o) => overlaps(rect, o))) return rect;
    const step = Math.max(16, Math.round(rect.height * 0.95));
    for (let m = 1; m <= 6; m++) {
      for (const [dx, dy] of [
        [0, -step * m],
        [0, step * m],
        [step * m, 0],
        [-step * m, 0],
      ]) {
        const cand = {
          left: clamp(rect.left + dx, 8, Math.max(8, maxW - rect.width - 8)),
          top: clamp(rect.top + dy, 8, Math.max(8, maxH - rect.height - 8)),
          width: rect.width,
          height: rect.height,
        };
        if (!occupied.some((o) => overlaps(cand, o))) return cand;
      }
    }
    return rect;
  }

  function parseSpec(raw) {
    if (!raw) return {};
    if (typeof raw === "object" && !Array.isArray(raw)) return raw;
    if (typeof raw === "string") {
      try {
        const obj = JSON.parse(raw);
        return obj && typeof obj === "object" && !Array.isArray(obj) ? obj : {};
      } catch {
        return {};
      }
    }
    return {};
  }

  // Validate a single doodle action step inside commands.js (0..1000 coords).
  function validateDoodleStep(s) {
    const kind = String(s.kind || "").trim().toLowerCase();
    if (!DOODLE_KINDS.includes(kind))
      return `Unknown doodle kind. Use one of: ${DOODLE_KINDS.join(", ")}.`;
    if (kind === "clear") return null;

    const spec = parseSpec(s.spec);
    if (kind === "mindmap") {
      if (!spec.root && !s.text) return "mindmap needs spec.root (or text).";
      if (!Array.isArray(spec.branches) || !spec.branches.length)
        return "mindmap needs spec.branches (1 to 8 items).";
      return null;
    }
    if (kind === "flowchart") {
      if (!Array.isArray(spec.steps) || !spec.steps.length)
        return "flowchart needs spec.steps (1 to 6 items).";
      return null;
    }
    if (kind === "compare") {
      if (!Array.isArray(spec.rows) || !spec.rows.length)
        return "compare needs spec.rows ([left, right] pairs).";
      return null;
    }
    if (kind === "path") {
      if (!Array.isArray(spec.points) || spec.points.length < 2)
        return "path needs spec.points with at least 2 [x,y] points (0..1000).";
      return null;
    }
    if (![s.x, s.y].every((n) => Number.isFinite(n) && n >= 0 && n <= 1000))
      return "doodle needs x and y from 0 to 1000.";
    if (["circle", "highlight", "underline", "arrow", "bracket"].includes(kind)) {
      if (
        (s.w != null && (!Number.isFinite(s.w) || s.w < 0 || s.w > 1000)) ||
        (s.h != null && (!Number.isFinite(s.h) || s.h < 0 || s.h > 1000))
      )
        return "doodle w and h must be from 0 to 1000.";
    }
    if (s.dim != null && (!Number.isFinite(s.dim) || s.dim < 0 || s.dim > 0.76))
      return "doodle dim must be from 0 to 0.76.";
    return null;
  }

  return {
    DOODLE_KINDS,
    BRANCH_KEYS,
    resolveColor,
    smartStrokeWidth,
    snapToWordBox,
    smoothFreehandPath,
    organicEllipsePath,
    wavyUnderlinePath,
    curvedArrowData,
    curlyBracePath,
    heartPath,
    nudgeRect,
    parseSpec,
    validateDoodleStep,
  };
});
