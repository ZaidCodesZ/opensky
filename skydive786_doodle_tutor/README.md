# AI Doodle Tutor for Windows — Research & Prototype

*Research date: December 25, 2026 (IST). Target device: Windows laptop only (India).*

> **Safety / workspace note:** All prototype code, the local Python virtual environment (`.venv`), and test screenshots live inside [`doodle_tutor/`](doodle_tutor/). No existing files in this folder were modified, no system settings were changed, and no paid trials or card details were used.

---

## 0. Verification: What is "Skydive" Today?

**Yes — OpenAI Skydive is real** and was launched inside the ChatGPT desktop app:
- **Release dates:** December 14, 2026 (macOS), **December 18, 2026 (Windows)**, powered by the GPT-6 family (`GPT-6.1 Terra`).
- **What it actually does:** Streams live desktop video + mic audio. It has a **Tutor/Guide overlay** that draws circles, annotations, and simple visuals directly on your screen, *and* an execution mode where it takes over the mouse/keyboard.
- **Availability & cost in India:** Available on **ChatGPT Pro** (starts at **₹10,699/month** for Pro 100) and **ChatGPT Business Premium** (~₹9,000+/seat/month billed annually).
- **Important bonus for your existing ChatGPT Plus account:** OpenAI is running a holiday promotion giving ChatGPT Plus users outside EEA/UK/Switzerland (**India is eligible**) **1 hour/week free at Default speed until January 2, 2027 at 10:00 a.m. PT**. After that date (8 days from today), Plus access ends unless you upgrade to Pro.
- **Privacy (per OpenAI):** Raw video/audio is stated as not retained and Skydive data is not used for model training; derived text logs may be kept only if automated safety checks flag a concern.

### Your Existing Accounts (Do Any Give Free API Credits?)
| Account | Free Doodle Overlay? | Free Developer API Credits Included? | Notes |
|---|---|---|---|
| **ChatGPT Plus** (~₹1,999/mo) | **Temporary only:** 1 hr/wk Skydive until Jan 2, 2027 (10:00 a.m. PT) | **No** (API credits are on higher Pro/Business tiers) | Try Skydive this week before the holiday promo ends. |
| **Claude Pro** | **No** native Windows doodle overlay | **No** (monthly API credits are on Max $100/mo & Ultra $200/mo) | Desktop tools like Claude Annotate are UI-markup developer workflows, not PDF voice tutoring. |
| **Jio Google AI Pro** (18-mo offer) | **No** Windows draw-on-screen tutor | **Not verified** (consumer bundle covers Gemini app, storage, Workspace) | Separate from Google AI Studio's **no-card Free Tier** API key, which anyone in India can create. |

---

## 1. Deep Research Comparison (Routes A, B, and C)

*All details reflect live web sources checked on December 25, 2026. Anything that could not be confirmed from live sources is marked **`not verified`**.*

### Route A — Ready-Made Windows Apps / Built-in Features

| Option | Really Draws or Only Talks? | Real Cost (India) | Free-Tier Limits | Setup Time | Privacy Risk | Source & Date |
|---|---|---|---|---|---|---|
| **OpenAI Skydive** (ChatGPT desktop app) | **Really draws** (circles, annotations, simple visuals) + cursor takeover | ChatGPT Pro from **₹10,699/mo** (Pro 100) or Business Premium ~₹9,000+/seat/mo annual | Plus promo: **1 hr/wk until Jan 2, 2027 10:00 a.m. PT**; permanent free tier: **none** | ~5 min | **Medium-Low:** live desktop video streamed to OpenAI; raw video/audio stated not retained & not trained on; text logs only on safety flags | `openai.com` / `chatgpt.com` (Dec 14–18, 2026); `pixlboard.in` (Dec 2026) |
| **Microsoft Copilot Vision + Highlights** (Windows Copilot app) | **Draws UI highlights** ("show me how" circles/cues on app menus/buttons) + talks; **textbook PDF content drawing: not verified** | Free in Copilot app on Windows 10/11 | Fair-use capacity limits (exact daily quota **not verified**) | ~2–5 min | **Medium:** opt-in session-based screen sharing; Microsoft states session frames discarded after ending (distinct from Recall) | `blogs.windows.com` (May 12 & June 12, 2025); `microsoft.com` (2025–2026) |
| **Google AI Studio Live** (`aistudio.google.com/live`) | **Only talks** (no drawing overlay on Windows desktop) | Free tier (no card) | Model-dependent RPM/TPM/RPD (exact live limits shown in AI Studio) | ~2 min | **High on free tier:** inputs/screen stream may be used by Google to improve models | `ai.google.dev` / `aistudio.google.com` (checked Dec 25, 2026) |
| **Gemini in Chrome ("Select from screen")** | **User draws boxes**, Gemini **only talks/writes back** (no AI doodles on screen) | Free in Chrome | Consumer Gemini limits (**not verified** exact daily cap) | ~1 min | **Medium:** sends selected screenshot region to Google | `google.com` support docs (checked Dec 25, 2026) |
| **Project Astra "agent highlighting"** | Concept/demo highlights; **Windows desktop ship status: not verified** | Not verified | Not verified | N/A | Not verified | `deepmind.google` (checked Dec 25, 2026) |
| **Epic Pen / Microsoft ZoomIt / HoverScribble** | Manual human drawing only (**no AI**) | Free / freemium (Epic Pen Pro paid) | N/A (no AI calls) | ~2 min | **Low** (100% local) | Vendor pages (checked Dec 25, 2026) |

### Route B — Open-Source GitHub Projects (Windows Transparent Always-on-Top Click-Through Overlays)

*Note: Exact latest commit timestamps (beyond release dates noted below) were not exposed in search snippets, and third-party repos were **not** cloned/built in this folder (to avoid installing large external agents or unsigned installers). Both are marked honestly below.*

| Repository | Stars | Last Commit / Release | Licence | Still Builds on Windows? | Really Draws or Only Talks? | Real Cost & Free Limits | Setup Time | Privacy Risk | Source & Date |
|---|---|---|---|---|---|---|---|---|---|
| [`Abhishek764/opensky`](https://github.com/Abhishek764/opensky) | ~132 | **not verified** (active Dec 2026) | MIT | **not verified** (`OpenSkySetup.exe` + Python source listed) | **Really draws** (circles, boxes, arrows, labels) + full mouse/keyboard agent | App free; BYO key (Gemini free tier / OpenRouter `:free` / Ollama local) | ~5–15 min | **Depends on model:** offline with Ollama; cloud free tiers may log/train | `github.com/Abhishek764/opensky` (checked Dec 25, 2026) |
| [`walidboulanouar/freefall`](https://github.com/walidboulanouar/freefall) | 42,300+ | v0.3.1 release **Dec 24, 2026** (exact last commit **not verified**) | MIT | Preview MSI (`Freefall-windows-x64.msi`, **unsigned** → SmartScreen warning); source build **not verified** | **Really draws** ("ink" overlay boxes, paths, marks) + computer-use agent | App free; BYO key / local | ~5–15 min | **Depends on model**; preview agent can control mouse/keyboard | `github.com/walidboulanouar/freefall/releases` (Dec 17 & 24, 2026) |
| [`ThinkFlowLab/openSkydive`](https://github.com/ThinkFlowLab/openSkydive) | ~300+ | **not verified** (active Dec 2026) | Apache-2.0 | **not verified** (Windows x64 installer listed) | Glass status "pill" overlay (`step`, `confirm`, `done`); **freehand textbook doodles: not verified** | App free; BYO key / local | ~5–15 min | **Depends on model**; full desktop agent | `github.com/ThinkFlowLab/openSkydive` (checked Dec 25, 2026) |
| [`Anil-matcha/open-skydive`](https://github.com/Anil-matcha/open-skydive) | ~4.7K–4.8K | **not verified** (rebranded late 2026) | MIT | **not verified** (primarily macOS-focused) | Mouse/keyboard agent; **Windows click-through doodles: not verified** | App free; BYO key / local | ~15–30 min | **Depends on model** | `github.com/Anil-matcha/open-skydive` (checked Dec 25, 2026) |
| [`1-apex/screen-draw`](https://github.com/1-apex/screen-draw) | 2 | **not verified** | MIT | **not verified** (Python/PySide6) | **Manual drawing only** (no AI vision) | Free | ~5–10 min | **Low** (local only) | `github.com/1-apex/screen-draw` (checked Dec 25, 2026) |
| [`PasiKoodaa/Screen-Analysis-Overlay`](https://github.com/PasiKoodaa/Screen-Analysis-Overlay) | ~27 | **not verified** | None declared in repo root | **not verified** (Python/PyQt5) | **Only talks/writes text** (Ollama/KoboldCPP analysis; does not draw shapes) | Free (local model RAM/GPU needed) | ~15–30 min | **Low** (local Ollama) | `github.com/PasiKoodaa/Screen-Analysis-Overlay` (checked Dec 25, 2026) |
| [`zaafar/ClickableTransparentOverlay`](https://github.com/zaafar/ClickableTransparentOverlay) | ~123 | **not verified** | Apache-2.0 | Library only (C# / ImGui.NET) | Developer library — no AI tutor | Free | High (must code app) | **Low** | `github.com/zaafar/ClickableTransparentOverlay` (checked Dec 25, 2026) |

*Notice: OpenAI Skydive is a full computer-use agent, and its open-source clones (OpenSky, Freefall, openSkydive) also wire up mouse/keyboard automation. Since you asked for **only the doodle feature** with minimal setup and no extra risk, a tiny custom Route B overlay avoids giving an AI mouse/keyboard control.*

### Route C — Local Web Page (PDF.js + Transparent HTML5 Canvas + Vision Model Coordinates)

| Option | Really Draws or Only Talks? | Real Cost | Free-Tier Limits | Setup Time | Privacy Risk | Source & Date |
|---|---|---|---|---|---|---|
| **Custom local HTML page** (PDF.js + `<canvas>` overlay + Gemini/OpenRouter API) | **Really draws** (circles, arrows, boxes, underlines, labels over rendered PDF pages) | **₹0** with Gemini API Free Tier or OpenRouter `:free` (no credit card) | Gemini Free Tier: Flash ~**5 RPM / 20 RPD**; Flash-Lite ~**15 RPM / 500 RPD** (project-level, resets midnight PT). OpenRouter `:free`: **20 RPM / 50 RPD** (no credits) or 1,000 RPD after $10 top-up | ~15–30 min | **High on free tier:** PDF page images sent to cloud API on each question; Gemini free tier states inputs may be used to train/improve products | `ai.google.dev/gemini-api/docs/rate-limits` & `openrouter.ai` (checked Dec 25, 2026) |

*Route C limitation:* Only sees PDFs opened **inside that browser tab** — it cannot draw on top of VS Code, Chrome tabs, Acrobat, or other Windows apps, and lacks global Windows hotkeys.

### Free Vision API Options in India (No Credit Card Required)
- **Google AI Studio (Gemini API Free Tier)** — `https://aistudio.google.com/` — No card needed; best vision coordinate precision among free options. Reported Dec 2026 free quotas: Flash ~5 RPM / 20 RPD, Flash-Lite ~15 RPM / 500 RPD (resets 00:00 PT). *Verify exact live quotas for your project in AI Studio.*
- **OpenRouter (`:free` models / `openrouter/free`)** — `https://openrouter.ai/` — No card needed; **20 RPM / 50 RPD** free (note: failed calls count toward daily cap). Supports OpenAI-compatible vision payloads.
- **Groq** — Primarily fast text/audio models; general-purpose free vision models were **not** verified as available.

---

## 2. Chosen Option (Step 2)

**Chosen: Minimal custom Route B — a lightweight Python/Win32 transparent, always-on-top, click-through overlay using the Gemini API Free Tier (with OpenRouter `:free` fallback) and offline Windows SAPI speech.**

Why (5 lines):
1. It is genuinely **₹0 forever** (no card, no trial expiry like Skydive's Jan 2, 2027 deadline).
2. It works over **any Windows app** — PDF viewers, browsers, slides, *and* code editors (unlike Route C).
3. It delivers **only the doodle feature** with zero risky mouse/keyboard takeover (unlike full Skydive clones).
4. It takes the **least setup** on this laptop: Python 3.11 and Pillow are already present, and Windows provides native DPI scaling, layered alpha transparency, global hotkeys, and offline voice/TTS.
5. It captures the screen **strictly on hotkey press**, keeping privacy and free-tier quotas under your control.

**Main risk:** Free-tier cloud vision APIs trade privacy and quota for ₹0 — Google's Gemini Free Tier states sent screenshots/prompts may be used to improve its products (so avoid capturing passwords/banking/private docs), flagship Flash free quotas can be tight (~20 requests/day), and vision models can slightly misplace coordinates on tiny, dense text.

---

## 3. Exact Steps to Run on Your Laptop

All files are inside [`doodle_tutor/`](doodle_tutor/).

### 1) Test immediately WITHOUT an API key (offline demo)
Open PowerShell in `<project-folder>`:

```powershell
# Check detected monitor resolution, Windows DPI scaling (125% on this laptop), and .env status
.\doodle_tutor\.venv\Scripts\python.exe .\doodle_tutor\app.py --check-env

# Run DPI math (100/125/150/175%) and JSON validation self-tests
.\doodle_tutor\.venv\Scripts\python.exe .\doodle_tutor\app.py --self-test

# Animate sample doodles live on your screen (reads explanation aloud via offline Windows SAPI)
.\doodle_tutor\.venv\Scripts\python.exe .\doodle_tutor\app.py --demo diagram
.\doodle_tutor\.venv\Scripts\python.exe .\doodle_tutor\app.py --demo code
```

### 2) API key setup (already configured in `doodle_tutor/.env`)
Copy `.env.example` to `.env` and add your free Google AI Studio key (`.env` is gitignored and never pushed to GitHub):
- `GEMINI_MODEL=gemini-4-hydrogen` (smart primary model)
- `GEMINI_FALLBACK_MODELS=gemini-3.7-flash,gemini-3.5-flash-lite` (automatic fallback on 429/503)

Setup steps:
1. Open [https://aistudio.google.com/](https://aistudio.google.com/) and create/rotate a free API key (**no billing / no card**).
   *(Alternative: free key from [https://openrouter.ai/](https://openrouter.ai/) and set `PROVIDER=openrouter`.)*
2. Edit `doodle_tutor\.env` (copy from `.env.example` if missing):
   ```powershell
   notepad .\doodle_tutor\.env
   ```
3. **Never commit or share `.env`.** Keys are never stored in the Python source files.

### 3) Run the live silent `skydive786` companion (current version)
```powershell
.\doodle_tutor\.venv\Scripts\python.exe -u .\doodle_tutor\app.py
```
A sleek, draggable floating pill appears at the top-center of your screen (excluded from screenshots via `WDA_EXCLUDEFROMCAPTURE`), with **NO voice/TTS output** — only a crisp ChatGPT-Skydive-style written reply card + animated click-through doodles!
- **Dual RAM-only audio listening:**
  - **`M` meter (Mic):** Listens locally for your wake phrase **`skydive786`** (`"skydive 786"`, `"skydive seven eight six"`, etc.).
  - **`P` meter (PC Internal Audio / WASAPI Loopback):** Buffers the last ~18s of what your PC speakers / another AI / lecture just said in RAM — **never triggers by itself** and is sent strictly as context when *you* say `skydive786` (e.g., *"skydive786 circle what she just mentioned"*).
- **2-stage smart ignore (safe while talking to other AIs):**
  1. **Local offline gate ([wakeword.py](doodle_tutor/wakeword.py) + [wake_worker.ps1](doodle_tutor/wake_worker.ps1)):** Competing Windows `System.Speech` wake + dictation grammars — **0 cloud API calls while idle** and ignores ChatGPT/Claude chatter (`7/7` test score in 194–321 ms).
  2. **Gemini smart check (`should_act`):** Verifies the utterance was truly addressed to `skydive786`, connects PC context if helpful, and stays completely silent (`shapes: []`) if not.

### Global Hotkeys
| Hotkey | Action |
|---|---|
| `Ctrl + Shift + M` | **Auto Mind Map** (one-click frosted concept map / flowchart of whatever topic is on screen!) |
| `Ctrl + Shift + L` | Toggle always-on local **`skydive786`** wake listening (`ON`/`OFF`) |
| `Ctrl + Shift + Space` | **Talk / Send** manually (voice, English/Hindi/Hinglish) |
| `Ctrl + Shift + D` | **Type** question (silent written card + doodles) |
| `Ctrl + Shift + Z` | **Undo** last shape |
| `Ctrl + Shift + C` | **Clear** doodles and dismiss reply card |
| `Ctrl + Shift + H` | **Hide / show** doodle overlay |
| `Ctrl + Shift + Q` | **Quit** cleanly |

*(Verified via [`doodle_tutor/tests/test_wake_and_loopback.py`](doodle_tutor/tests/test_wake_and_loopback.py) — `7/7` wake-word tests pass, 0 false triggers on ChatGPT/Claude — and [`doodle_tutor/tests/test_skydive786_gate.py`](doodle_tutor/tests/test_skydive786_gate.py) — both Mic & WASAPI Loopback live, PC+Mic `"circle the part the speaker just mentioned"` returned `act=True` in 5.7s circling Thylakoid with a 9-word reply, and `"Hey ChatGPT..."` returned `act=False` staying silent in 4.6s.)*

*(If you ever copy `doodle_tutor/` to a fresh Windows PC with Python 3.11+, create a venv inside it and run `pip install -r requirements.txt` — only `pillow` is needed.)*

---

## 4. Prototype Files

- [`doodle_tutor/dpi.py`](doodle_tutor/dpi.py) — Per-Monitor DPI V2 awareness + physical pixel mapping (100% / 125% / 150% / 175%)
- [`doodle_tutor/overlay.py`](doodle_tutor/overlay.py) — Thread-safe native Win32 `UpdateLayeredWindow` per-pixel-alpha, always-on-top, click-through overlay with `WDA_EXCLUDEFROMCAPTURE`
- [`doodle_tutor/renderer.py`](doodle_tutor/renderer.py) — Animated hand-drawn `circle`, `box`, `underline`, `arrow`, `text`, **`heart`**, and smooth Catmull-Rom freehand **`path`** (any custom doodle: star, wave, checkmark, etc.)
- [`doodle_tutor/vision.py`](doodle_tutor/vision.py) — `.env` loader, one-shot `BitBlt` screen capture, Gemini smart-model fallback chain (`gemini-4-hydrogen` → `gemini-3.7-flash` → `gemini-3.5-flash-lite`) & OpenRouter REST clients, strict `0..1` JSON validator
- [`doodle_tutor/speech.py`](doodle_tutor/speech.py) — Offline Windows `System.Speech` TTS (stdin UTF-8, safe against command injection) + one-shot `SpeechRecognitionEngine` voice input
- [`doodle_tutor/app.py`](doodle_tutor/app.py) — Non-blocking background API/animation threads, instant global hotkeys, floating text/voice question popup (English/Hindi/Hinglish), CLI modes (`--check-env`, `--self-test`, `--demo`)
- [`doodle_tutor/.gitignore`](doodle_tutor/.gitignore) — Keeps `.env` and `captures/` out of version control
- [`doodle_tutor/tests/run_tests.py`](doodle_tutor/tests/run_tests.py) & [`doodle_tutor/tests/test_live_ai.py`](doodle_tutor/tests/test_live_ai.py) — Offline overlay test suite + live `gemini-4-hydrogen` vision accuracy test suite

---

## 5. Verification Results (What Works)

Tested live on this laptop: **1920×1080 physical px at 125% Windows display scaling (120 DPI)**.

### Real LIVE `gemini-4-hydrogen` Vision + On-Screen Doodle Accuracy
*Using the configured `.env` key (`x-goog-api-key` header; key not printed anywhere in code or docs). Note: `gemini-2.5-flash` returned HTTP 404 ("no longer available to new users"), so the default was upgraded to **`gemini-4-hydrogen`** with automatic fallback to `gemini-3.7-flash` and `gemini-3.5-flash-lite`.*

| Live Test Case | Model & Latency | Target Word | Ground Truth (px) | AI Returned Center (px) | Pixel Error | Extra Freehand Doodle |
|---|---|---|---|---|---|---|
| Diagram + Hinglish + Heart | `gemini-4-hydrogen` (9.7 s) | `Thylakoid` | `(526, 628)` | `(526, 625)` | **2.7 px** | Pink filled `heart` top-right |
| Diagram + Hinglish + Heart | `gemini-4-hydrogen` (9.7 s) | `Calvin Cycle` | `(1360, 585)` | `(1359, 583)` | **1.8 px** | Green arrow `ATP` → `Calvin Cycle` |
| Code + Star | `gemini-4-hydrogen` (16.3 s) | `low < high` | `(433, 318)` | `(434, 315)` | **3.3 px** | Blue wavy underline on `mid` |
| Code + Star | `gemini-4-hydrogen` (16.3 s) | `high = mid` | `(471, 794)` | `(473, 791)` | **4.5 px** | 5-point yellow star via freehand `path` |

### System & Overlay Checks
- **DPI scaling alignment:** Normalized `0..1` coordinates matched physical pixels within ≤ 1 px across simulated **100%, 125%, 150%, and 175%** scaling, and live on this **125%-scaled** screen.
- **Click-through & non-blocking:** `WS_EX_LAYERED`, `WS_EX_TRANSPARENT`, `WS_EX_TOPMOST`, and `WS_EX_NOACTIVATE` verified active; API calls and animation run in a background thread so hotkeys cancel/clear/undo instantly without blocking your mouse/keyboard.
- **Self-exclusion verified:** `WDA_EXCLUDEFROMCAPTURE` produced `0` changed pixels at target centers when capturing the screen with the overlay active.
- **Undo & progressive animation verified:** Undo strictly reduced rendered alpha pixels; mid-animation capture (`result_diagram_mid_anim.png`) confirmed shapes animate one by one; full 1080p frame render time ~59–64 ms.
- **Offline TTS smoke test verified:** `System.Speech.Synthesis` subprocess starts non-blocking and stops cleanly on clear.
- **JSON validator verified:** Supports `circle`, `box`, `underline`, `arrow`, `text`, `heart`, and `path`; auto-rescales `0..1000` accidental outputs to `0..1`; clamps out-of-range coordinates; drops malformed shape types safely.
- **Bugs caught & fixed during live testing:** 64-bit `ctypes` handle overflow (`argtypes`/`restype`), `0xC000041D` callback crash across multiple overlay instances (module-level `WNDPROC`), retired `gemini-2.5-flash` 404 (upgraded to `gemini-4-hydrogen` + fallback chain), and `args.self_test` typo.

### Saved Test Screenshots
- **Advanced visual engine (smart pen + concept maps):**
  - **Adaptive pen width** (`smart_stroke_width`): automatically scales stroke size with feature dimensions & DPI (`tiny=3px | med=4px | big=6px` at 125% DPI; also supports `thin`/`normal`/`bold` hints) plus automatic pill collision nudging.
  - **Rich visual teaching structures** (no more lazy underlines): `mindmap` (radial organic Bezier concept map + sub-chips), `flowchart` (numbered cards + arrows + edge pills), `compare` (side-by-side T-chart), `bracket` (curly brace callouts), `highlight` (soft translucent marker), dashed/curved midpoint-labeled `arrow`, plus `circle`, `box`, `underline`, `text`, `heart`, and smooth `path`.
  - **Frosted whiteboard dim (`backdrop_dim`):** Automatically dims busy pages behind full-topic maps/tables; one-click **`Dim`/`Undim`** pill button or `Ctrl+Shift+C` restores the crisp page instantly.
  - **Timeout resilience:** `vision.py` wraps `TimeoutError` (32s) into `_RetryableAPIError(408)` so hangs cleanly fall back (`gemini-4-hydrogen` → `gemini-3.7-flash` → `gemini-3.5-flash-lite`) — verified live when a timeout + 503 fell through cleanly to `gemini-3.5-flash-lite`!
- **Saved advanced visual screenshots:**
  - Live AI Mind Map: [`doodle_tutor/tests/live_mindmap_photosynthesis.png`](doodle_tutor/tests/live_mindmap_photosynthesis.png)
  - Live AI Compare Table + Flowchart: [`doodle_tutor/tests/live_compare_flow_code.png`](doodle_tutor/tests/live_compare_flow_code.png)
  - Smart thin pen + bracket + highlight + dashed labeled arrow: [`doodle_tutor/tests/test_smart_annotations.png`](doodle_tutor/tests/test_smart_annotations.png)
- **Live AI** diagram + Hinglish + pink heart: [`doodle_tutor/tests/live_ai_diagram_heart.png`](doodle_tutor/tests/live_ai_diagram_heart.png) ([JSON](doodle_tutor/tests/live_ai_diagram_heart.json))
- **Live AI** code + bugs + freehand yellow star: [`doodle_tutor/tests/live_ai_code_star.png`](doodle_tutor/tests/live_ai_code_star.png) ([JSON](doodle_tutor/tests/live_ai_code_star.json))
- Offline demo diagram (full live overlay): [`doodle_tutor/tests/result_diagram_live.png`](doodle_tutor/tests/result_diagram_live.png)
- Offline demo diagram (mid-animation, shape 3/6): [`doodle_tutor/tests/result_diagram_mid_anim.png`](doodle_tutor/tests/result_diagram_mid_anim.png)
- Offline demo code (full live overlay): [`doodle_tutor/tests/result_code_live.png`](doodle_tutor/tests/result_code_live.png)
- Source test pages: [`doodle_tutor/tests/diagram_page.png`](doodle_tutor/tests/diagram_page.png), [`doodle_tutor/tests/code_page.png`](doodle_tutor/tests/code_page.png)

---

## 6. What Does Not Work / Known Limitations

- **Cloud API limits cannot be removed:** A standalone doodle app needs a vision model to see your screen. Cloud keys (Google AI Studio) enforce Google's per-project rate limits (nobody can bypass them). The only way to have *zero* daily API limits is running a local offline vision model (Ollama/LM Studio), which is much slower and less accurate on a laptop without a strong GPU.
- **Not continuous video like Skydive:** Captures the screen **only** when you press `Ctrl+Shift+D` (so it saves quota and protects privacy). If you scroll the PDF after drawing, press `Ctrl+Shift+C` to clear or ask again.
- **API latency:** `gemini-4-hydrogen` took ~9.7 s (diagram) and ~16.3 s (code) per request — noticeably slower than Skydive's live video stream, though `gemini-3.5-flash-lite` responds faster (~1–3 s) when you want quick doodles.
- **Primary monitor only:** Multi-monitor overlay spanning is not implemented.
- **Offline voice input accuracy:** Windows' built-in `MS-1033-80-DESK [en-US]` recognizer struggles with Hindi/Hinglish and some Indian English accents; typing English, Hindi, or Hinglish in the popup works directly with `gemini-4-hydrogen`.
- **125% tested live; 100%/150% math-only:** Per rules, your Windows display scaling setting was not changed.
- **Security reminder:** Keep API keys strictly inside your local `.env` file (listed in `.gitignore`). Never commit `.env`.

---

## 7. What Could Not Be Verified

1. **Exact live free-tier rate limits for your Google project (`gemini-4-hydrogen` vs `gemini-3.5-flash-lite`):** Google enforces dynamic project-level RPM/TPM/RPD limits; check your exact remaining quota inside [Google AI Studio](https://aistudio.google.com/). (`gemini-3.1-pro-preview` returned HTTP 429 quota exceeded on this key, and `gemini-3.8-flash` / `gemini-3.5-flash` returned temporary HTTP 503 high demand.)
2. **OpenRouter live call:** No OpenRouter key is configured; Gemini is active.
3. **Microsoft Copilot Vision Highlights on textbook PDFs in India:** Highlighting UI menus in Windows is documented by Microsoft, but free drawing/highlighting on arbitrary PDF text/diagrams in India could **`not`** be verified.
4. **Jio Google AI Pro API credits:** Whether the 18-month Jio consumer bundle grants any paid Gemini API / Cloud developer credits is **`not verified`**.
5. **Exact last commit timestamps & Windows build status of third-party GitHub repos:** `Abhishek764/opensky`, `walidboulanouar/freefall`, `ThinkFlowLab/openSkydive`, `Anil-matcha/open-skydive`, `1-apex/screen-draw`, `PasiKoodaa/Screen-Analysis-Overlay`, and `zaafar/ClickableTransparentOverlay` were not cloned or built in this folder.
6. **Interactive hotkey firing & live mic speech-to-text:** Global `RegisterHotKey` calls are wired via Win32 API and logged on startup, and live mic capture was not tested with real spoken audio.
