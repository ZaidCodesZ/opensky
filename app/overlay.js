// Corner shapes follow the system, as in Opensky's other windows.
if (!/Mac/.test(navigator.platform))
  document.documentElement.classList.add("win");
if (navigator.platform.startsWith("Win"))
  document.documentElement.classList.add("windows");

const SVG_NS = "http://www.w3.org/2000/svg";
let doodleSeed = 1;
let occupiedPills = [];

function overlayPoint({ x, y }, pixel) {
  if (pixel)
    return { x: pixel.x / devicePixelRatio, y: pixel.y / devicePixelRatio };
  return { x: (x * innerWidth) / 1000, y: (y * innerHeight) / 1000 };
}
const place = (el, left, top, width, height) =>
  Object.assign(el.style, {
    left: left + "px",
    top: top + "px",
    width: width + "px",
    height: height + "px",
  });
function add(action) {
  const el = document.createElement("div");
  el.className = "mark " + action;
  document.body.append(el);
  return el;
}
function svgEl(tag, attrs = {}) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
  return el;
}
function ensureBackdrop(dim) {
  if (!dim || dim <= 0.02) return;
  let bd = document.querySelector(".doodle-backdrop");
  if (!bd) {
    bd = document.createElement("div");
    bd.className = "doodle-backdrop";
    document.body.prepend(bd);
  }
  bd.style.opacity = String(Math.min(0.85, Math.max(0.15, dim * 1.15)));
  requestAnimationFrame(() => bd.classList.add("on"));
}
function ensureSvgLayer() {
  let svg = document.querySelector(".doodle-svg");
  if (!svg) {
    svg = svgEl("svg", {
      class: "doodle-svg",
      viewBox: `0 0 ${innerWidth} ${innerHeight}`,
    });
    document.body.append(svg);
  }
  return svg;
}
function animatePath(pathEl, dashed = false) {
  try {
    if (dashed || matchMedia("(prefers-reduced-motion: reduce)").matches)
      return;
    const len = pathEl.getTotalLength();
    if (!Number.isFinite(len) || len <= 1) return;
    pathEl.style.strokeDasharray = String(len);
    pathEl.style.strokeDashoffset = String(len);
    pathEl.classList.add("draw");
  } catch {
    // Graceful no-op in non-SVG environments.
  }
}
function addPill(text, cx, cy, color, extraClass = "", anchorCenter = true) {
  if (!text) return null;
  const el = document.createElement("div");
  el.className = extraClass ? `doodle-pill ${extraClass}` : "doodle-pill";
  el.dir = "auto";
  el.style.borderColor = color;
  el.textContent = text;
  document.body.append(el);
  const w = el.offsetWidth;
  const h = el.offsetHeight;
  const raw = {
    left: Math.max(8, Math.min(innerWidth - w - 8, anchorCenter ? cx - w / 2 : cx)),
    top: Math.max(8, Math.min(innerHeight - h - 8, anchorCenter ? cy - h / 2 : cy)),
    width: w,
    height: h,
  };
  const nudged = Doodle.nudgeRect(raw, occupiedPills, innerWidth, innerHeight);
  occupiedPills.push(nudged);
  el.style.left = nudged.left + "px";
  el.style.top = nudged.top + "px";
  return el;
}
function addCard(title, detail, left, top, width, color, options = {}) {
  const card = document.createElement("div");
  card.className = options.root ? "doodle-card doodle-card-root" : "doodle-card";
  card.style.borderColor = color;
  card.style.left = left + "px";
  card.style.top = top + "px";
  card.style.width = width + "px";
  if (options.badgeNum != null) {
    const head = document.createElement("div");
    head.className = "doodle-step-head";
    const num = document.createElement("div");
    num.className = "doodle-step-num";
    num.style.background = color;
    num.textContent = String(options.badgeNum);
    const t = document.createElement("div");
    t.className = "doodle-card-title";
    t.dir = "auto";
    t.textContent = title || "";
    head.append(num, t);
    card.append(head);
  } else {
    const t = document.createElement("div");
    t.className = "doodle-card-title";
    t.dir = "auto";
    t.textContent = title || "";
    card.append(t);
  }
  if (detail) {
    const d = document.createElement("div");
    d.className = "doodle-card-detail";
    d.dir = "auto";
    d.textContent = detail;
    card.append(d);
  }
  if (Array.isArray(options.items) && options.items.length) {
    const wrap = document.createElement("div");
    wrap.className = "doodle-chips";
    for (const item of options.items.slice(0, 4)) {
      const chip = document.createElement("span");
      chip.className = "doodle-chip";
      chip.textContent = String(item);
      wrap.append(chip);
    }
    card.append(wrap);
  }
  document.body.append(card);
  return card;
}

function renderMindmap(spec, fallbackColor, dim) {
  ensureBackdrop(dim ?? 0.56);
  const svg = ensureSvgLayer();
  const rootColor = Doodle.resolveColor(spec.color || fallbackColor, "sky");
  const branches = (spec.branches || []).slice(0, 8);
  if (!branches.length) return;

  const cx = ((spec.cx ?? 500) * innerWidth) / 1000;
  const cy = ((spec.cy ?? 520) * innerHeight) / 1000;
  const areaW = Math.max(420, ((spec.w ?? 840) * innerWidth) / 1000);
  const areaH = Math.max(260, ((spec.h ?? 660) * innerHeight) / 1000);

  if (spec.title)
    addPill(
      spec.title,
      cx,
      Math.max(52, cy - areaH / 2 - 22),
      rootColor,
      "title",
      true,
    );

  const rootW = Math.min(250, areaW * 0.25);
  const rootCard = addCard(
    spec.root || "Topic",
    spec.subtitle || "",
    cx - rootW / 2,
    cy - 40,
    rootW,
    rootColor,
    { root: true },
  );
  const rootH = rootCard.offsetHeight;
  rootCard.style.top = cy - rootH / 2 + "px";

  const leftCount = Math.floor(branches.length / 2);
  const leftBs = branches.slice(0, leftCount);
  const rightBs = branches.slice(leftCount);
  const cardW = Math.min(265, areaW * 0.29);
  const horizGap = Math.max(44, areaW * 0.08);

  const placeSide = (list, isRight, startIdx) => {
    if (!list.length) return;
    const slotH = areaH / list.length;
    const topY = cy - areaH / 2;
    const xLeft = isRight
      ? Math.min(innerWidth - cardW - 16, cx + rootW / 2 + horizGap)
      : Math.max(16, cx - rootW / 2 - horizGap - cardW);
    for (let j = 0; j < list.length; j++) {
      const b = list[j];
      const idx = startIdx + j;
      const bColor = Doodle.resolveColor(
        b.color,
        Doodle.BRANCH_KEYS[idx % Doodle.BRANCH_KEYS.length],
      );
      const bCy = topY + slotH * (j + 0.5);
      const card = addCard(b.title, b.detail, xLeft, bCy - 45, cardW, bColor, {
        items: b.items,
      });
      const ch = card.offsetHeight;
      const clampedTop = Math.max(16, Math.min(innerHeight - ch - 16, bCy - ch / 2));
      card.style.top = clampedTop + "px";
      const endY = clampedTop + ch / 2;
      const sx = isRight ? cx + rootW / 2 : cx - rootW / 2;
      const ex = isRight ? xLeft : xLeft + cardW;
      const mx = sx + (ex - sx) * 0.52;
      const d = `M ${sx.toFixed(1)} ${cy.toFixed(1)} C ${mx.toFixed(1)} ${cy.toFixed(1)} ${mx.toFixed(1)} ${endY.toFixed(1)} ${ex.toFixed(1)} ${endY.toFixed(1)}`;
      const path = svgEl("path", {
        d,
        class: "doodle-ink",
        stroke: bColor,
        "stroke-width": "3.5",
      });
      svg.append(path);
      animatePath(path);
    }
  };
  placeSide(leftBs, false, 0);
  placeSide(rightBs, true, leftBs.length);
}

function renderFlowchart(spec, fallbackColor, dim) {
  ensureBackdrop(dim ?? 0.45);
  const svg = ensureSvgLayer();
  const accent = Doodle.resolveColor(spec.color || fallbackColor, "sky");
  const steps = (spec.steps || []).slice(0, 6);
  if (!steps.length) return;
  const x0 = ((spec.x ?? 80) * innerWidth) / 1000;
  const y0 = ((spec.y ?? 640) * innerHeight) / 1000;
  const fw = Math.min(innerWidth - x0 - 16, ((spec.w ?? 840) * innerWidth) / 1000);
  const fh = Math.min(innerHeight - y0 - 16, ((spec.h ?? 240) * innerHeight) / 1000);
  const horiz = spec.direction !== "vertical";

  let topY = y0;
  if (spec.title) {
    const pill = addPill(spec.title, x0, y0, accent, "", false);
    if (pill) topY += pill.offsetHeight + 12;
  }
  const hasEdges = steps.slice(0, -1).some((st) => st.edge);
  const gap = horiz ? (hasEdges ? 64 : 38) : 34;
  const cardW = horiz ? Math.max(120, (fw - gap * (steps.length - 1)) / steps.length) : fw;
  const pendingEdges = [];
  const cards = [];

  for (let i = 0; i < steps.length; i++) {
    const st = steps[i];
    const col = Doodle.resolveColor(
      st.color,
      Doodle.BRANCH_KEYS[i % Doodle.BRANCH_KEYS.length],
    );
    const left = horiz ? x0 + i * (cardW + gap) : x0;
    const top = horiz ? topY : topY + i * ((fh - (topY - y0) - gap * (steps.length - 1)) / steps.length + gap);
    const card = addCard(st.title, st.detail, left, top, cardW, col, {
      badgeNum: i + 1,
    });
    cards.push({ card, left, top, w: card.offsetWidth, h: card.offsetHeight, col, edge: st.edge });
  }
  for (let i = 0; i < cards.length - 1; i++) {
    const a = cards[i],
      b = cards[i + 1];
    const sx = horiz ? a.left + a.w + 4 : a.left + a.w / 2;
    const sy = horiz ? a.top + a.h / 2 : a.top + a.h + 4;
    const ex = horiz ? b.left - 4 : b.left + b.w / 2;
    const ey = horiz ? b.top + b.h / 2 : b.top - 4;
    const arr = Doodle.curvedArrowData(sx, sy, ex, ey, 0, i + 1);
    const p1 = svgEl("path", { d: arr.shaft, class: "doodle-ink", stroke: accent, "stroke-width": "3" });
    const p2 = svgEl("path", { d: arr.head, class: "doodle-ink", stroke: accent, "stroke-width": "3" });
    svg.append(p1, p2);
    animatePath(p1);
    if (a.edge) pendingEdges.push({ text: a.edge, x: arr.midX, y: horiz ? arr.midY - 18 : arr.midY, col: a.col });
  }
  // Draw edge pills AFTER arrows and cards so they are always readable on top.
  for (const e of pendingEdges) addPill(e.text, e.x, e.y, e.col, "edge", true);
}

function renderCompare(spec, dim) {
  ensureBackdrop(dim ?? 0.52);
  const x0 = ((spec.x ?? 160) * innerWidth) / 1000;
  const y0 = ((spec.y ?? 200) * innerHeight) / 1000;
  const cw = Math.min(innerWidth - x0 - 16, ((spec.w ?? 680) * innerWidth) / 1000);
  const box = document.createElement("div");
  box.className = "doodle-compare";
  box.style.left = x0 + "px";
  box.style.top = y0 + "px";
  box.style.width = cw + "px";

  if (spec.title) {
    const title = document.createElement("div");
    title.className = "doodle-compare-title";
    title.dir = "auto";
    title.textContent = spec.title;
    box.append(title);
  }
  const grid = document.createElement("div");
  grid.className = "doodle-compare-grid";
  const lh = document.createElement("div");
  lh.className = "doodle-compare-head left";
  lh.style.color = Doodle.resolveColor(spec.left_color, "sky");
  lh.textContent = spec.left_title || "A";
  const rh = document.createElement("div");
  rh.className = "doodle-compare-head";
  rh.style.color = Doodle.resolveColor(spec.right_color, "ok");
  rh.textContent = spec.right_title || "B";
  grid.append(lh, rh);
  for (const row of (spec.rows || []).slice(0, 7)) {
    const lc = document.createElement("div");
    lc.className = "doodle-compare-cell left";
    lc.dir = "auto";
    lc.textContent = String(row[0] ?? "");
    const rc = document.createElement("div");
    rc.className = "doodle-compare-cell";
    rc.dir = "auto";
    rc.textContent = String(row[1] ?? "");
    grid.append(lc, rc);
  }
  box.append(grid);
  document.body.append(box);
}

function renderDoodle(s, pixel) {
  const kind = String(s.kind || "").toLowerCase();
  if (kind === "clear") {
    occupiedPills = [];
    document.body.replaceChildren();
    return;
  }
  const spec = Doodle.parseSpec(s.spec);
  const color = Doodle.resolveColor(s.color, "stop");
  if (kind === "mindmap") return renderMindmap(spec, s.color, s.dim);
  if (kind === "flowchart") return renderFlowchart(spec, s.color, s.dim);
  if (kind === "compare") return renderCompare(spec, s.dim);

  ensureBackdrop(s.dim);
  const svg = ensureSvgLayer();
  const { x, y } = overlayPoint(s, pixel);
  const w = ((s.w || 0) * innerWidth) / 1000;
  const h = ((s.h || 0) * innerHeight) / 1000;
  const sw = Doodle.smartStrokeWidth(kind, w, h, s.stroke);
  const seed = doodleSeed++;

  if (kind === "highlight") {
    const rect = svgEl("rect", {
      x: Math.max(0, x - 3),
      y: Math.max(0, y - 2),
      width: Math.max(10, w + 6),
      height: Math.max(10, h + 4),
      rx: 6,
      fill: Doodle.resolveColor(s.color, "warn"),
      class: "doodle-highlight",
    });
    svg.append(rect);
  } else if (kind === "circle") {
    const rx = Math.max(14, (w || 64) / 2 + 8);
    const ry = Math.max(12, (h || 32) / 2 + 6);
    const cx = w ? x + w / 2 : x;
    const cy = h ? y + h / 2 : y;
    const path = svgEl("path", {
      d: Doodle.organicEllipsePath(cx, cy, rx, ry, seed),
      class: "doodle-ink",
      stroke: color,
      "stroke-width": sw,
      ...(s.dashed ? { "stroke-dasharray": "8 6" } : {}),
    });
    svg.append(path);
    animatePath(path, s.dashed);
    if (s.text) addPill(s.text, cx, cy + ry + 20, color, "", true);
  } else if (kind === "underline") {
    const len = w || 120;
    const uy = h ? y + h + 3 : y;
    const path = svgEl("path", {
      d: Doodle.wavyUnderlinePath(x, uy, x + len, uy, 2.0, seed),
      class: "doodle-ink",
      stroke: Doodle.resolveColor(s.color, "warn"),
      "stroke-width": sw,
    });
    svg.append(path);
    animatePath(path);
    if (s.text) addPill(s.text, x + len / 2, uy + 24, color, "edge", true);
  } else if (kind === "arrow") {
    const ex = x + w;
    const ey = y + h;
    const arr = Doodle.curvedArrowData(x, y, ex, ey, spec.curve, seed);
    const shaft = svgEl("path", {
      d: arr.shaft,
      class: "doodle-ink",
      stroke: Doodle.resolveColor(s.color, "sky"),
      "stroke-width": sw,
      ...(s.dashed ? { "stroke-dasharray": "9 6" } : {}),
    });
    const head = svgEl("path", {
      d: arr.head,
      class: "doodle-ink",
      stroke: Doodle.resolveColor(s.color, "sky"),
      "stroke-width": sw,
    });
    svg.append(shaft, head);
    animatePath(shaft, s.dashed);
    if (s.text) addPill(s.text, arr.midX, arr.midY - 12, Doodle.resolveColor(s.color, "sky"), "edge", true);
  } else if (kind === "bracket") {
    const side = spec.side === "left" ? "left" : "right";
    const spanH = Math.max(24, h || 100);
    const path = svgEl("path", {
      d: Doodle.curlyBracePath(x, y, y + spanH, side),
      class: "doodle-ink",
      stroke: Doodle.resolveColor(s.color, "warn"),
      "stroke-width": sw,
    });
    svg.append(path);
    animatePath(path);
    if (s.text) {
      const lx = side === "left" ? x - 34 : x + 34;
      addPill(s.text, lx, y + spanH / 2, Doodle.resolveColor(s.color, "warn"), "", side === "left");
    }
  } else if (kind === "heart") {
    const radius = Math.max(20, (Math.min(w || 90, h || 90)) / 2);
    const cx = w ? x + w / 2 : x;
    const cy = h ? y + h / 2 : y;
    const path = svgEl("path", {
      d: Doodle.heartPath(cx, cy, radius),
      class: "doodle-ink",
      stroke: color,
      "stroke-width": sw,
      fill: spec.fill === false ? "none" : color,
      "fill-opacity": spec.fill === false ? "0" : "0.28",
    });
    svg.append(path);
    animatePath(path);
    if (s.text) addPill(s.text, cx, cy + radius + 20, color, "edge", true);
  } else if (kind === "path") {
    const pts = (spec.points || []).map(([px, py]) => [
      (px * innerWidth) / 1000,
      (py * innerHeight) / 1000,
    ]);
    const path = svgEl("path", {
      d: Doodle.smoothFreehandPath(pts, !!spec.closed),
      class: "doodle-ink",
      stroke: color,
      "stroke-width": sw,
      fill: spec.closed && spec.fill ? color : "none",
      "fill-opacity": spec.closed && spec.fill ? "0.22" : "0",
      ...(s.dashed ? { "stroke-dasharray": "8 6" } : {}),
    });
    svg.append(path);
    animatePath(path, s.dashed);
    if (s.text && pts.length) addPill(s.text, pts[0][0], pts[0][1] - 18, color, "edge", true);
  }
}

// A box stands a little outside its target, but never off the screen.
function drawBox(el, x, y, w, h) {
  const edge = 4;
  const left = Math.max(edge, x - 10);
  const top = Math.max(edge, y - 10);
  const right = Math.min(innerWidth - edge, x + w + 10);
  const bottom = Math.min(innerHeight - edge, y + h + 10);
  place(el, left, top, Math.max(0, right - left), Math.max(0, bottom - top));
}
function drawLine(el, x, y, w, h) {
  place(el, x, y, w, h);
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("width", "100%");
  svg.setAttribute("height", "100%");
  svg.innerHTML = '<line x2="100%" y2="100%"/>';
  el.append(svg);
}
let peak;
function movePointer(step, pixel) {
  const { x, y } = overlayPoint(step, pixel);
  const at = `translate(${x}px, ${y}px)`;
  if (!peak?.isConnected) {
    peak = document.createElement("div");
    peak.innerHTML =
      '<svg viewBox="12 20 102 80"><path d="M18 87 65 29q4-5 7 1l37 57-38-24z"/></svg>';
    peak.className = "pointer";
    document.body.append(peak);
    peak.style.transform = at + " translate(40px, 60px)";
    void peak.offsetWidth;
  }
  peak.className = step.slow ? "pointer slow" : "pointer";
  peak.style.transform = at;
}
function tapPointer() {
  if (!peak) return;
  peak.classList.remove("tap");
  void peak.offsetWidth;
  peak.classList.add("tap");
}
sky.on("clear", () => {
  occupiedPills = [];
  document.body.replaceChildren();
});
sky.on("mark", (s, pixel) => {
  if (s.action === "doodle") return renderDoodle(s, pixel);
  if (s.action === "pointer") return movePointer(s, pixel);
  if (s.action === "tap") return tapPointer();
  if (s.action === "numbers") {
    occupiedPills = [];
    document.body.replaceChildren();
    for (const [i, { x, y }] of s.points.entries()) {
      const badge = add("number");
      badge.style.left = x + "px";
      badge.style.top = y + "px";
      badge.textContent = String(i + 1);
    }
    return;
  }
  const el = add(s.action);
  const { x, y } = overlayPoint(s, pixel);
  if (s.action === "label") {
    place(el, x, y, 0, 0);
    return placeLabel(el, s, x, y);
  }
  const w = ((s.w || 0) * innerWidth) / 1000;
  const h = ((s.h || 0) * innerHeight) / 1000;
  if (s.action === "line") drawLine(el, x, y, w, h);
  else drawBox(el, x, y, w, h);
  if (s.text) placeCaption(el, s.text);
});
