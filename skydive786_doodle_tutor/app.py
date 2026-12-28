"""Silent, crisp ChatGPT-Skydive-style Windows assistant triggered by 'skydive786'.

- NO voice / NO TTS output — writes crisp on-screen replies + animated doodles!
- Listens locally to BOTH your microphone AND PC internal speaker audio (WASAPI loopback)
  with ZERO cloud API calls while idle.
- Acts ONLY when you say "skydive786" (Stage 1: offline System.Speech wake gate;
  Stage 2: Gemini smart 'should_act' check so chatting with another AI never confuses it).
- Screen is captured ONCE per triggered turn — never continuously!
"""

from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import json
import queue
import threading
import time
import tkinter as tk
from typing import Any

import PIL

from audio_hub import DualAudioHub
from dpi import enable_dpi_awareness, get_primary_monitor, logical_to_physical_px, norm_to_px
from overlay import LayeredOverlay
from renderer import render_all_shapes
from vision import (
    APP_DIR,
    TutorResult,
    ask_vision_tutor,
    capture_monitor_image,
    load_env,
    validate_tutor_response,
)
from wakeword import LocalWakeDetector

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
VK_SPACE = 0x20
WDA_EXCLUDEFROMCAPTURE = 0x00000011

HK_TALK = 1
HK_TYPE = 2
HK_CLEAR = 3
HK_UNDO = 4
HK_HIDE = 5
HK_QUIT = 6
HK_LISTEN = 7
HK_MAP = 8

HOTKEYS = [
    (HK_LISTEN, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, ord("L"), "Ctrl+Shift+L (Toggle skydive786 listening)"),
    (HK_TALK, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, VK_SPACE, "Ctrl+Shift+Space (Manual Talk / Send)"),
    (HK_MAP, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, ord("M"), "Ctrl+Shift+M (Auto Mind Map of screen)"),
    (HK_TYPE, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, ord("D"), "Ctrl+Shift+D (Type question)"),
    (HK_CLEAR, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, ord("C"), "Ctrl+Shift+C (Clear doodles & card)"),
    (HK_UNDO, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, ord("Z"), "Ctrl+Shift+Z (Undo last shape)"),
    (HK_HIDE, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, ord("H"), "Ctrl+Shift+H (Hide/Show overlay)"),
    (HK_QUIT, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, ord("Q"), "Ctrl+Shift+Q (Quit)"),
]


def _exclude_tk_from_capture(win: tk.Misc) -> None:
    try:
        win.update_idletasks()
        u32 = ctypes.windll.user32
        u32.GetParent.argtypes = [wintypes.HWND]
        u32.GetParent.restype = wintypes.HWND
        u32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
        u32.SetWindowDisplayAffinity.restype = wintypes.BOOL
        hwnd = u32.GetParent(win.winfo_id()) or win.winfo_id()
        u32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)
    except Exception:
        pass


class Skydive786App:
    def __init__(self) -> None:
        self.dpi_mode = enable_dpi_awareness()
        self.monitor = get_primary_monitor()
        self.env = load_env()

        self.wake_word = (self.env.get("WAKE_WORD") or "skydive786").strip()
        self.pc_audio_enabled = (self.env.get("PC_AUDIO_ENABLED") or "true").strip().lower() != "false"
        self.listen_enabled = (self.env.get("AUTO_LISTEN_ON_START") or "true").strip().lower() != "false"
        self.anim_ms = max(120, int(self.env.get("ANIMATION_MS") or 380))

        self.overlay = LayeredOverlay(self.monitor, exclude_from_capture=True)
        self.overlay.show()

        self._state_lock = threading.Lock()
        self._cancel_event = threading.Event()
        self._ui_queue: queue.Queue[tuple[str, Any]] = queue.Queue()

        self.shapes: list[dict[str, Any]] = []
        self.history: list[dict[str, str]] = []
        self.backdrop_dim: float = 0.0
        self.hidden = False
        self.ptt_active = False
        self.thinking = False
        self.shutting_down = False
        self._hotkey_thread_id: int | None = None

        self.wake_detector = LocalWakeDetector(self.wake_word)
        self.audio = DualAudioHub(
            pc_audio_enabled=self.pc_audio_enabled,
            level_cb=lambda ml, pl, sp: self._ui_queue.put(("levels", (ml, pl, sp))),
        )
        self.audio.start()
        self.audio.set_wake_listening(self.listen_enabled)

        self._build_pill_ui()
        self._build_reply_card()
        self._start_hotkey_thread()
        self._start_wake_loop()

    # ------------------------------------------------------------ Floating UI
    def _build_pill_ui(self) -> None:
        self.root = tk.Tk()
        self.root.title("skydive786")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", 0.94)
        self.root.configure(bg="#0F131B")

        s = max(1.0, self.monitor.scale_x * 0.90)
        self._pill_w = round(655 * s)
        self._pill_h = round(64 * s)
        x = max(12, (self.monitor.width - self._pill_w) // 2)
        y = round(14 * self.monitor.scale_x)
        self.root.geometry(f"{self._pill_w}x{self._pill_h}+{x}+{y}")
        _exclude_tk_from_capture(self.root)

        outer = tk.Frame(self.root, bg="#0F131B", highlightbackground="#29354B", highlightthickness=1)
        outer.pack(fill="both", expand=True)

        row = tk.Frame(outer, bg="#0F131B")
        row.pack(fill="x", padx=8, pady=(6, 2))

        drag = tk.Label(row, text="⋮⋮", bg="#0F131B", fg="#64748B", font=("Segoe UI", 10, "bold"), cursor="fleur")
        drag.pack(side="left", padx=(2, 6))
        self._bind_drag(drag)

        self.listen_btn = tk.Button(
            row,
            text=f"● {self.wake_word}: {'ON' if self.listen_enabled else 'OFF'}",
            command=self.toggle_listen,
            bg="#15803D" if self.listen_enabled else "#334155",
            fg="#FFFFFF",
            activebackground="#166534",
            relief="flat", font=("Segoe UI", 8, "bold"), padx=9, pady=3, cursor="hand2",
        )
        self.listen_btn.pack(side="left", padx=2)

        self.talk_btn = tk.Button(
            row, text="Talk", command=self.toggle_talk,
            bg="#232C3D", fg="#E2E8F0", activebackground="#E53E3E",
            relief="flat", font=("Segoe UI", 8, "bold"), padx=8, pady=3, cursor="hand2",
        )
        self.talk_btn.pack(side="left", padx=2)

        tk.Button(
            row, text="Type", command=self.open_type_popup,
            bg="#232C3D", fg="#E2E8F0", activebackground="#334155",
            relief="flat", font=("Segoe UI", 8), padx=7, pady=3, cursor="hand2",
        ).pack(side="left", padx=2)

        tk.Button(
            row, text="Map", command=self.trigger_auto_map,
            bg="#1D4ED8", fg="#FFFFFF", activebackground="#1E40AF",
            relief="flat", font=("Segoe UI", 8, "bold"), padx=8, pady=3, cursor="hand2",
        ).pack(side="left", padx=2)

        self.dim_btn = tk.Button(
            row, text="Dim", command=self.toggle_dim,
            bg="#232C3D", fg="#CBD5E1", activebackground="#334155",
            relief="flat", font=("Segoe UI", 8), padx=7, pady=3, cursor="hand2",
        )
        self.dim_btn.pack(side="left", padx=2)

        tk.Button(
            row, text="Undo", command=self.handle_undo,
            bg="#232C3D", fg="#CBD5E1", activebackground="#334155",
            relief="flat", font=("Segoe UI", 8), padx=7, pady=3, cursor="hand2",
        ).pack(side="left", padx=2)

        tk.Button(
            row, text="Clear", command=self.handle_clear,
            bg="#232C3D", fg="#CBD5E1", activebackground="#334155",
            relief="flat", font=("Segoe UI", 8), padx=7, pady=3, cursor="hand2",
        ).pack(side="left", padx=2)

        self.hide_btn = tk.Button(
            row, text="Hide", command=self.handle_hide_toggle,
            bg="#232C3D", fg="#CBD5E1", activebackground="#334155",
            relief="flat", font=("Segoe UI", 8), padx=7, pady=3, cursor="hand2",
        )
        self.hide_btn.pack(side="left", padx=2)

        tk.Button(
            row, text="×", command=self.quit,
            bg="#0F131B", fg="#94A3B8", activebackground="#7F1D1D", activeforeground="#FFFFFF",
            relief="flat", font=("Segoe UI", 10, "bold"), padx=6, pady=0, cursor="hand2",
        ).pack(side="right")

        # Dual silent level meters: M (Mic) and P (PC Internal Loopback)
        meters = tk.Frame(row, bg="#0F131B")
        meters.pack(side="right", padx=(4, 6))
        tk.Label(meters, text="M", bg="#0F131B", fg="#64748B", font=("Segoe UI", 7, "bold")).grid(row=0, column=0, padx=(0, 2))
        self.mic_cv = tk.Canvas(meters, width=38, height=6, bg="#1E2636", highlightthickness=0)
        self.mic_cv.grid(row=0, column=1)
        self.mic_bar = self.mic_cv.create_rectangle(0, 0, 0, 6, fill="#22C55E", width=0)

        tk.Label(meters, text="P", bg="#0F131B", fg="#64748B", font=("Segoe UI", 7, "bold")).grid(row=1, column=0, padx=(0, 2))
        self.pc_cv = tk.Canvas(meters, width=38, height=6, bg="#1E2636", highlightthickness=0)
        self.pc_cv.grid(row=1, column=1)
        self.pc_bar = self.pc_cv.create_rectangle(0, 0, 0, 6, fill="#38BDF8", width=0)

        self.status_var = tk.StringVar(
            value=f"Silent mode · Say \"{self.wake_word} ...\" (0 API calls idle)"
        )
        status_lbl = tk.Label(
            outer, textvariable=self.status_var,
            bg="#0F131B", fg="#94A3B8", font=("Segoe UI", 8), anchor="w",
        )
        status_lbl.pack(fill="x", padx=12, pady=(0, 4))
        self._bind_drag(status_lbl)
        self._bind_drag(outer)
        self.root.protocol("WM_DELETE_WINDOW", self.quit)

    def _build_reply_card(self) -> None:
        """Crisp ChatGPT-Skydive-style written reply card (silent — no voice!)."""
        self.card = tk.Toplevel(self.root)
        self.card.overrideredirect(True)
        self.card.attributes("-topmost", True)
        self.card.attributes("-alpha", 0.96)
        self.card.configure(bg="#111620")
        self.card.withdraw()
        _exclude_tk_from_capture(self.card)

        frame = tk.Frame(
            self.card, bg="#111620",
            highlightbackground="#38BDF8", highlightthickness=1,
        )
        frame.pack(fill="both", expand=True)

        header = tk.Frame(frame, bg="#111620")
        header.pack(fill="x", padx=10, pady=(7, 2))
        self.card_you_var = tk.StringVar(value="")
        tk.Label(
            header, textvariable=self.card_you_var,
            bg="#111620", fg="#7DD3FC", font=("Segoe UI", 8, "bold"),
            anchor="w", justify="left",
        ).pack(side="left", fill="x", expand=True)
        tk.Button(
            header, text="×", command=self.card.withdraw,
            bg="#111620", fg="#64748B", activebackground="#1E293B",
            relief="flat", font=("Segoe UI", 9, "bold"), padx=4, pady=0, cursor="hand2",
        ).pack(side="right")

        self.card_body_var = tk.StringVar(value="")
        self.card_body_lbl = tk.Label(
            frame, textvariable=self.card_body_var,
            bg="#111620", fg="#F8FAFC", font=("Segoe UI", 10),
            justify="left", anchor="w", wraplength=round(520 * max(1.0, self.monitor.scale_x * 0.9)),
        )
        self.card_body_lbl.pack(fill="x", padx=12, pady=(0, 10))

    def _show_reply_card(self, you_text: str, reply_text: str, model_used: str = "") -> None:
        if not reply_text:
            return
        tag = f"You: {you_text[:68]}" if you_text else "skydive786"
        if model_used:
            tag = f"{tag}  ·  {model_used}"
        self.card_you_var.set(tag)
        self.card_body_var.set(reply_text)
        self.card.update_idletasks()
        cw = max(round(360 * self.monitor.scale_x * 0.9), min(self._pill_w, self.card.winfo_reqwidth() + 8))
        ch = self.card.winfo_reqheight() + 4
        cx = max(12, self.root.winfo_x() + (self._pill_w - cw) // 2)
        cy = self.root.winfo_y() + self._pill_h + 6
        self.card.geometry(f"{cw}x{ch}+{cx}+{cy}")
        self.card.deiconify()
        self.card.attributes("-topmost", True)

    def _bind_drag(self, widget: tk.Widget) -> None:
        def start(e: Any) -> None:
            self._drag_ox = e.x_root - self.root.winfo_x()
            self._drag_oy = e.y_root - self.root.winfo_y()

        def move(e: Any) -> None:
            nx = e.x_root - self._drag_ox
            ny = e.y_root - self._drag_oy
            self.root.geometry(f"+{nx}+{ny}")
            if self.card.winfo_viewable():
                cw = self.card.winfo_width()
                self.card.geometry(f"+{nx + (self._pill_w - cw) // 2}+{ny + self._pill_h + 6}")

        widget.bind("<ButtonPress-1>", start)
        widget.bind("<B1-Motion>", move)

    # ------------------------------------------------------------- Hotkey Pump
    def _start_hotkey_thread(self) -> None:
        def pump() -> None:
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
            user32.RegisterHotKey.restype = wintypes.BOOL
            user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
            user32.UnregisterHotKey.restype = wintypes.BOOL
            user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
            user32.GetMessageW.restype = wintypes.BOOL
            self._hotkey_thread_id = kernel32.GetCurrentThreadId()

            registered: list[int] = []
            for hk_id, mods, vk, label in HOTKEYS:
                if user32.RegisterHotKey(None, hk_id, mods, vk):
                    registered.append(hk_id)
                    print(f"  [OK] {label}")
                else:
                    print(f"  [WARN] Could not register {label}")
            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY:
                    self._ui_queue.put(("hotkey", msg.wParam))
            for hk_id in registered:
                user32.UnregisterHotKey(None, hk_id)

        threading.Thread(target=pump, daemon=True).start()

    # ------------------------------------------------- Local Wake-Word Worker
    def _start_wake_loop(self) -> None:
        def loop() -> None:
            while not self.shutting_down:
                try:
                    wav = self.audio.utterance_queue.get(timeout=0.35)
                except queue.Empty:
                    continue
                if not self.listen_enabled or self.thinking or self.ptt_active:
                    continue
                # Stage 1: 100% LOCAL offline check (0 API calls!)
                hit, conf, dbg = self.wake_detector.check_wav(wav)
                if not hit:
                    if dbg and "dict:0.0" not in dbg and "dict:0.1" not in dbg:
                        print(f"[Ignored locally] ({dbg[:72]})")
                    continue
                print(f"[Wake!] '{self.wake_word}' detected locally (conf={conf:.2f}) -> verifying with Gemini...")
                self._ui_queue.put(("status", f"Heard \"{self.wake_word}\" — checking & doodling..."))
                pc_wav = self.audio.get_recent_pc_audio_wav(seconds=18.0) if self.pc_audio_enabled else None
                self._execute_turn(audio_wav=wav, pc_audio_wav=pc_wav, enforce_wake_gate=True)

        threading.Thread(target=loop, daemon=True).start()

    def _poll_ui_queue(self) -> None:
        if self.shutting_down:
            return
        try:
            while True:
                kind, payload = self._ui_queue.get_nowait()
                if kind == "hotkey":
                    if payload == HK_LISTEN:
                        self.toggle_listen()
                    elif payload == HK_TALK:
                        self.toggle_talk()
                    elif payload == HK_MAP:
                        self.trigger_auto_map()
                    elif payload == HK_TYPE:
                        self.open_type_popup()
                    elif payload == HK_CLEAR:
                        self.handle_clear()
                    elif payload == HK_UNDO:
                        self.handle_undo()
                    elif payload == HK_HIDE:
                        self.handle_hide_toggle()
                    elif payload == HK_QUIT:
                        self.quit()
                        return
                elif kind == "status":
                    self.status_var.set(str(payload)[:90])
                elif kind == "levels":
                    ml, pl, sp = payload
                    self.mic_cv.coords(self.mic_bar, 0, 0, round(38 * ml), 6)
                    self.mic_cv.itemconfig(self.mic_bar, fill="#EF4444" if sp else "#22C55E")
                    self.pc_cv.coords(self.pc_bar, 0, 0, round(38 * pl), 6)
                elif kind == "reply_card":
                    you_t, rep_t, mdl = payload
                    self._show_reply_card(you_t, rep_t, mdl)
        except queue.Empty:
            pass
        self.root.after(40, self._poll_ui_queue)

    # ------------------------------------------------------------ Canvas Logic
    def _refresh_overlay(self) -> None:
        with self._state_lock:
            if self.hidden:
                return
            snapshot = list(self.shapes)
            dim = self.backdrop_dim
        self.overlay.update_image(
            render_all_shapes(
                (self.monitor.width, self.monitor.height),
                snapshot,
                scale=self.monitor.scale_x,
                backdrop_dim=dim,
            )
        )

    def _capture_clean_screen(self) -> Any:
        was_vis = not self.hidden
        self.overlay.hide()
        time.sleep(0.05)
        img = capture_monitor_image(self.monitor, include_layered=False)
        if was_vis:
            self.overlay.show()
            self._refresh_overlay()
        return img

    def _execute_turn(
        self,
        question: str = "",
        audio_wav: bytes | None = None,
        pc_audio_wav: bytes | None = None,
        enforce_wake_gate: bool = False,
    ) -> None:
        if self.thinking:
            return
        self.thinking = True
        self._cancel_event.clear()
        try:
            self.env = load_env()
            self.anim_ms = max(120, int(self.env.get("ANIMATION_MS") or 380))
            screenshot = self._capture_clean_screen()
            res: TutorResult = ask_vision_tutor(
                screenshot,
                self.env,
                question=question,
                audio_wav=audio_wav,
                pc_audio_wav=pc_audio_wav,
                history=self.history,
                enforce_wake_gate=enforce_wake_gate,
            )
            if self._cancel_event.is_set():
                return

            if not res.should_act:
                print(f"[SmartGate] Stayed silent (not addressed to {self.wake_word}): {res.transcript!r}")
                self._ui_queue.put(("status", f"Silent · Say \"{self.wake_word} ...\" (0 API calls idle)"))
                return

            if res.transcript:
                print(f"[You] {res.transcript}")
            print(f"[{res.model_used}] drew {len(res.shapes)} shape(s) | clear={res.clear_previous} | pc_ctx={bool(pc_audio_wav)}")
            if res.explanation:
                print(f"[skydive786] {res.explanation}\n")

            summary = ", ".join(s["type"] for s in res.shapes) or "none"
            self.history.append({"q": res.transcript or question, "a": res.explanation, "shapes": summary})
            if len(self.history) > 8:
                self.history = self.history[-8:]

            with self._state_lock:
                if res.clear_previous:
                    self.shapes.clear()
                    self.backdrop_dim = res.backdrop_dim
                else:
                    self.backdrop_dim = max(self.backdrop_dim, res.backdrop_dim)
                base_idx = len(self.shapes)
                self.shapes.extend(res.shapes)
                cur_dim = self.backdrop_dim
                self.hidden = False
            self.overlay.show()

            # Crisp written card only — NO voice / NO TTS!
            self._ui_queue.put(("reply_card", (res.transcript or question, res.explanation, res.model_used)))
            self._ui_queue.put(("status", f"Active · Say \"{self.wake_word} ...\" anytime [M:Map | C:Clear]"))

            fps_sleep = 1.0 / 30.0
            for i, sh in enumerate(res.shapes):
                if self._cancel_event.is_set():
                    break
                shape_idx = base_idx + i
                dur = 1150.0 if sh["type"] in ("mindmap", "flowchart", "compare") else float(self.anim_ms)
                t0 = time.perf_counter()
                while not self._cancel_event.is_set():
                    prog = min(1.0, (time.perf_counter() - t0) * 1000.0 / dur)
                    with self._state_lock:
                        if self.hidden:
                            break
                        snapshot = list(self.shapes)
                        dim_now = self.backdrop_dim
                    self.overlay.update_image(
                        render_all_shapes(
                            (self.monitor.width, self.monitor.height),
                            snapshot, scale=self.monitor.scale_x,
                            partial_index=shape_idx, partial_progress=prog,
                            backdrop_dim=dim_now * (0.25 + 0.75 * prog) if (i == 0 and dim_now > 0) else dim_now,
                        )
                    )
                    if prog >= 1.0:
                        break
                    time.sleep(fps_sleep)
            if not self._cancel_event.is_set():
                self._refresh_overlay()
        except Exception as exc:
            msg = str(exc)
            print(f"[Error] {msg}")
            self._ui_queue.put(("reply_card", ("Error", msg[:180], "")))
            self._ui_queue.put(("status", f"Error: {msg[:70]}"))
        finally:
            self.thinking = False

    # --------------------------------------------------------------- Controls
    def toggle_listen(self) -> None:
        self.listen_enabled = not self.listen_enabled
        self.audio.set_wake_listening(self.listen_enabled)
        if self.listen_enabled:
            self.listen_btn.config(text=f"● {self.wake_word}: ON", bg="#15803D")
            self.status_var.set(f"Silent mode · Say \"{self.wake_word} ...\" (0 API calls idle)")
        else:
            self.listen_btn.config(text=f"● {self.wake_word}: OFF", bg="#334155")
            self.status_var.set("Wake listening paused. Use Talk or Type anytime.")

    def toggle_talk(self) -> None:
        if not self.ptt_active:
            self.ptt_active = True
            self.audio.begin_manual_talk()
            self.talk_btn.config(text="■ Send", bg="#E53E3E", fg="#FFFFFF")
            self.status_var.set("Recording mic... click Send or press Ctrl+Shift+Space.")
        else:
            self.ptt_active = False
            wav = self.audio.end_manual_talk()
            self.talk_btn.config(text="Talk", bg="#232C3D", fg="#E2E8F0")
            if not wav:
                self.status_var.set(f"Too short — say \"{self.wake_word} ...\" or hold Talk longer.")
                return
            pc_wav = self.audio.get_recent_pc_audio_wav(seconds=18.0) if self.pc_audio_enabled else None
            self.status_var.set("Thinking & doodling...")
            threading.Thread(
                target=self._execute_turn,
                kwargs={"audio_wav": wav, "pc_audio_wav": pc_wav, "enforce_wake_gate": False},
                daemon=True,
            ).start()

    def open_type_popup(self) -> None:
        win = tk.Toplevel(self.root)
        win.title(f"Ask {self.wake_word}")
        win.attributes("-topmost", True)
        win.configure(bg="#111620")
        win.resizable(False, False)
        w = round(500 * max(1.0, self.monitor.scale_x * 0.9))
        h = round(104 * max(1.0, self.monitor.scale_x * 0.9))
        x = max(12, self.root.winfo_x() + (self._pill_w - w) // 2)
        y = self.root.winfo_y() + self._pill_h + 6
        win.geometry(f"{w}x{h}+{x}+{y}")

        var = tk.StringVar()
        entry = tk.Entry(
            win, textvariable=var, bg="#1F2937", fg="#FFFFFF",
            insertbackground="#FFFFFF", relief="flat", font=("Segoe UI", 10),
        )
        entry.pack(fill="x", padx=12, pady=(14, 8), ipady=6)
        entry.focus_force()

        row = tk.Frame(win, bg="#111620")
        row.pack(fill="x", padx=12, pady=(0, 8))
        tk.Label(row, text="Silent written reply + doodles (EN / HI / Hinglish)", bg="#111620", fg="#94A3B8", font=("Segoe UI", 8)).pack(side="left")

        def send(e: Any = None) -> None:
            q = var.get().strip()
            win.destroy()
            if q:
                pc_wav = self.audio.get_recent_pc_audio_wav(seconds=18.0) if self.pc_audio_enabled else None
                threading.Thread(
                    target=self._execute_turn,
                    kwargs={"question": q, "pc_audio_wav": pc_wav, "enforce_wake_gate": False},
                    daemon=True,
                ).start()

        tk.Button(row, text="Doodle!", command=send, bg="#0284C7", fg="#FFFFFF", relief="flat", padx=12, pady=2).pack(side="right")
        win.bind("<Return>", send)
        win.bind("<Escape>", lambda e: win.destroy())

    def trigger_auto_map(self) -> None:
        """One-click visual Mind Map / Concept Map of whatever topic is on screen."""
        self.status_var.set("Building visual mind map of screen...")
        q = (
            "Create a super clear, well-organized mindmap (or flowchart if this is a step-by-step process) "
            "explaining the entire topic on screen so I understand it instantly, with frosted backdrop_dim=0.55 "
            "and clear_previous=true. Match the simplest crisp Hinglish/English."
        )
        threading.Thread(
            target=self._execute_turn,
            kwargs={"question": q, "enforce_wake_gate": False},
            daemon=True,
        ).start()

    def toggle_dim(self) -> None:
        with self._state_lock:
            self.backdrop_dim = 0.0 if self.backdrop_dim > 0.1 else 0.52
            d = self.backdrop_dim
        self.dim_btn.config(bg="#334155" if d > 0.1 else "#232C3D", text="Undim" if d > 0.1 else "Dim")
        self._refresh_overlay()

    def handle_clear(self) -> None:
        self._cancel_event.set()
        with self._state_lock:
            self.shapes.clear()
            self.backdrop_dim = 0.0
        self.dim_btn.config(bg="#232C3D", text="Dim")
        self.overlay.clear()
        self.card.withdraw()
        self.status_var.set(f"Cleared · Say \"{self.wake_word} ...\"")
        print("[Action] Cleared doodles and reply card.")

    def handle_undo(self) -> None:
        self._cancel_event.set()
        with self._state_lock:
            if not self.shapes:
                return
            removed = self.shapes.pop()
            left = len(self.shapes)
        self._refresh_overlay()
        self.status_var.set(f"Undid {removed['type']} ({left} left).")

    def handle_hide_toggle(self) -> None:
        with self._state_lock:
            self.hidden = not self.hidden
            is_hidden = self.hidden
        if is_hidden:
            self.overlay.hide()
            self.card.withdraw()
            self.hide_btn.config(text="Show")
        else:
            self.overlay.show()
            self._refresh_overlay()
            self.hide_btn.config(text="Hide")

    def quit(self) -> None:
        if self.shutting_down:
            return
        self.shutting_down = True
        self._cancel_event.set()
        self.audio.stop()
        self.wake_detector.close()
        if self._hotkey_thread_id:
            try:
                u32 = ctypes.windll.user32
                u32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
                u32.PostThreadMessageW.restype = wintypes.BOOL
                u32.PostThreadMessageW(self._hotkey_thread_id, WM_QUIT, 0, 0)
            except Exception:
                pass
        self.overlay.destroy()
        try:
            self.root.destroy()
        except Exception:
            pass

    def run(self) -> None:
        print("==================================================")
        print(f"  {self.wake_word} — Silent Skydive-Style Doodle Companion")
        print("==================================================")
        print(f"DPI mode   : {self.dpi_mode} ({self.monitor.width}x{self.monitor.height} @ {self.monitor.scale_percent}%)")
        print(f"Wake word  : '{self.wake_word}' (local offline gate -> Gemini smart check)")
        print(f"Voice out  : OFF (crisp written reply card + doodles only)")
        print(f"Mic input  : {'OK — ' + self.audio.mic_name if self.audio.mic_ok else 'Unavailable'}")
        print(f"PC audio   : {'OK — ' + self.audio.pc_name if self.audio.pc_ok else 'Disabled / Unavailable'}")
        print(f"Model      : {self.env.get('GEMINI_MODEL') or 'gemini-4-hydrogen'} (fallbacks: {self.env.get('GEMINI_FALLBACK_MODELS') or 'gemini-3.7-flash,gemini-3.5-flash-lite'})")
        print("Privacy    : Idle wake-word checks run 100% locally. Screen captured ONCE per trigger.\n")

        self.root.after(40, self._poll_ui_queue)
        self.root.mainloop()


def run_check_env() -> None:
    mode = enable_dpi_awareness()
    mon = get_primary_monitor()
    env = load_env()
    print(f"DPI mode: {mode} | {mon.width}x{mon.height} @ {mon.scale_percent}%")
    print(f"Wake word: {env.get('WAKE_WORD') or 'skydive786'}")
    print(f"TTS aloud: {env.get('TTS_ENABLED') or 'false'}")
    print(f"PC audio enabled: {env.get('PC_AUDIO_ENABLED') or 'true'}")
    print(f"Model: {env.get('GEMINI_MODEL') or 'gemini-4-hydrogen'}")
    print(f"GEMINI_API_KEY set: {bool(env.get('GEMINI_API_KEY'))}")


def run_unit_checks() -> None:
    for scale, pw, ph in [(1.0, 1920, 1080), (1.25, 1920, 1080), (1.5, 1920, 1080)]:
        px, py = norm_to_px(0.3125, 0.4444, pw, ph)
        bx, by = logical_to_physical_px(0.3125 * pw / scale, 0.4444 * ph / scale, scale)
        assert abs(bx - round(px)) <= 1 and abs(by - round(py)) <= 1
    _, shapes = validate_tutor_response({
        "shapes": [
            {"type": "circle", "cx": 420, "cy": 350, "rx": 55, "ry": 25},
            {"type": "heart", "cx": 0.8, "cy": 0.3, "r": 0.08},
            {"type": "path", "points": [[0.1, 0.8], [0.2, 0.7], [0.3, 0.8]]},
        ]
    })
    assert len(shapes) == 3
    print("[PASS] DPI math & shape validation passed.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Silent skydive786 doodle companion")
    parser.add_argument("--check-env", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.check_env:
        run_check_env()
    elif args.self_test:
        run_unit_checks()
    else:
        Skydive786App().run()


if __name__ == "__main__":
    main()
