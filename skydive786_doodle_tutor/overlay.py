"""Native Win32 transparent, always-on-top, click-through, per-pixel-alpha overlay."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import threading

from PIL import Image

from dpi import MonitorGeometry, POINT, enable_dpi_awareness

# Window styles
WS_POPUP = 0x80000000
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000

SW_HIDE = 0
SW_SHOWNOACTIVATE = 4

HWND_TOPMOST = ctypes.c_void_p(-1)
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001

# Layered window blend constants
ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01

# Display affinity (Windows 10 2004+)
WDA_NONE = 0x00000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011

BI_RGB = 0
DIB_RGB_COLORS = 0

WNDPROC = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
)


class SIZE(ctypes.Structure):
    _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


_class_registered = False
_CLASS_NAME = "DoodleTutorLayeredOverlay"

# Keep a single module-level WNDPROC alive for the whole process so destroying one
# window instance can never invalidate the class window procedure for another.
_user32_cb = ctypes.windll.user32
_user32_cb.DefWindowProcW.argtypes = [
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
]
_user32_cb.DefWindowProcW.restype = ctypes.c_ssize_t


def _shared_wndproc(hwnd: int, msg: int, wparam: int, lparam: int) -> int:
    return _user32_cb.DefWindowProcW(hwnd, msg, wparam, lparam)


_SHARED_WNDPROC = WNDPROC(_shared_wndproc)


class LayeredOverlay:
    """Per-pixel-alpha Win32 overlay covering one monitor at exact physical pixels."""

    def __init__(
        self,
        monitor: MonitorGeometry,
        exclude_from_capture: bool = True,
    ) -> None:
        enable_dpi_awareness()
        self.monitor = monitor
        self.user32 = ctypes.windll.user32
        self.gdi32 = ctypes.windll.gdi32
        self.kernel32 = ctypes.windll.kernel32
        self._lock = threading.Lock()
        self.visible = False

        self.user32.DefWindowProcW.argtypes = [
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
        self.user32.DefWindowProcW.restype = ctypes.c_ssize_t
        self.user32.GetDC.argtypes = [wintypes.HWND]
        self.user32.GetDC.restype = wintypes.HDC
        self.user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        self.user32.ReleaseDC.restype = ctypes.c_int
        self.user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        self.user32.ShowWindow.restype = wintypes.BOOL
        self.user32.SetWindowPos.argtypes = [
            wintypes.HWND,
            wintypes.HWND,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.UINT,
        ]
        self.user32.SetWindowPos.restype = wintypes.BOOL
        self.user32.DestroyWindow.argtypes = [wintypes.HWND]
        self.user32.DestroyWindow.restype = wintypes.BOOL
        self.user32.PeekMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG),
            wintypes.HWND,
            wintypes.UINT,
            wintypes.UINT,
            wintypes.UINT,
        ]
        self.user32.PeekMessageW.restype = wintypes.BOOL
        self.user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
        self.user32.TranslateMessage.restype = wintypes.BOOL
        self.user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
        self.user32.DispatchMessageW.restype = ctypes.c_ssize_t
        self.user32.CreateWindowExW.argtypes = [
            wintypes.DWORD,
            wintypes.LPCWSTR,
            wintypes.LPCWSTR,
            wintypes.DWORD,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.HWND,
            wintypes.HMENU,
            wintypes.HINSTANCE,
            wintypes.LPVOID,
        ]
        self.user32.CreateWindowExW.restype = wintypes.HWND
        self.user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
        self.user32.RegisterClassExW.restype = wintypes.ATOM

        self.gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
        self.gdi32.CreateCompatibleDC.restype = wintypes.HDC
        self.gdi32.DeleteDC.argtypes = [wintypes.HDC]
        self.gdi32.DeleteDC.restype = wintypes.BOOL
        self.gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        self.gdi32.SelectObject.restype = wintypes.HGDIOBJ
        self.gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        self.gdi32.DeleteObject.restype = wintypes.BOOL

        self.kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        self.kernel32.GetModuleHandleW.restype = wintypes.HMODULE

        self._wndproc = _SHARED_WNDPROC
        self.hinst = self.kernel32.GetModuleHandleW(None)
        self._register_class()

        ex_style = (
            WS_EX_LAYERED
            | WS_EX_TRANSPARENT
            | WS_EX_TOPMOST
            | WS_EX_TOOLWINDOW
            | WS_EX_NOACTIVATE
        )
        self.hwnd = self.user32.CreateWindowExW(
            ex_style,
            _CLASS_NAME,
            "Doodle Tutor Overlay",
            WS_POPUP,
            monitor.left,
            monitor.top,
            monitor.width,
            monitor.height,
            None,
            None,
            self.hinst,
            None,
        )
        if not self.hwnd:
            raise RuntimeError(f"CreateWindowExW failed (err={ctypes.GetLastError()})")

        self._hdc_screen = self.user32.GetDC(None)
        self._hdc_mem = self.gdi32.CreateCompatibleDC(self._hdc_screen)
        self._bits_ptr = ctypes.c_void_p()

        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = monitor.width
        bmi.bmiHeader.biHeight = -monitor.height  # top-down
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB

        self.gdi32.CreateDIBSection.argtypes = [
            wintypes.HDC,
            ctypes.POINTER(BITMAPINFO),
            wintypes.UINT,
            ctypes.POINTER(ctypes.c_void_p),
            wintypes.HANDLE,
            wintypes.DWORD,
        ]
        self.gdi32.CreateDIBSection.restype = wintypes.HBITMAP
        self._hbmp = self.gdi32.CreateDIBSection(
            self._hdc_mem,
            ctypes.byref(bmi),
            DIB_RGB_COLORS,
            ctypes.byref(self._bits_ptr),
            None,
            0,
        )
        if not self._hbmp or not self._bits_ptr.value:
            raise RuntimeError("CreateDIBSection failed")
        self._old_bmp = self.gdi32.SelectObject(self._hdc_mem, self._hbmp)

        self._buf_size = monitor.width * monitor.height * 4
        self._blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        self._pt_dst = POINT(monitor.left, monitor.top)
        self._pt_src = POINT(0, 0)
        self._size = SIZE(monitor.width, monitor.height)

        self.user32.UpdateLayeredWindow.argtypes = [
            wintypes.HWND,
            wintypes.HDC,
            ctypes.POINTER(POINT),
            ctypes.POINTER(SIZE),
            wintypes.HDC,
            ctypes.POINTER(POINT),
            wintypes.COLORREF,
            ctypes.POINTER(BLENDFUNCTION),
            wintypes.DWORD,
        ]
        self.user32.UpdateLayeredWindow.restype = wintypes.BOOL

        self.set_exclude_from_capture(exclude_from_capture)
        self.clear()

    def _proc(self, hwnd: int, msg: int, wparam: int, lparam: int) -> int:
        return self.user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _register_class(self) -> None:
        global _class_registered
        if _class_registered:
            return
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc
        wc.hInstance = self.hinst
        wc.lpszClassName = _CLASS_NAME
        atom = self.user32.RegisterClassExW(ctypes.byref(wc))
        if not atom:
            err = ctypes.GetLastError()
            if err != 1410:  # ERROR_CLASS_ALREADY_EXISTS
                raise RuntimeError(f"RegisterClassExW failed (err={err})")
        _class_registered = True

    def set_exclude_from_capture(self, exclude: bool) -> bool:
        try:
            self.user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
            self.user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
            affinity = WDA_EXCLUDEFROMCAPTURE if exclude else WDA_NONE
            return bool(self.user32.SetWindowDisplayAffinity(self.hwnd, affinity))
        except Exception:
            return False

    def show(self) -> None:
        self.user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
        self.user32.SetWindowPos(
            self.hwnd,
            HWND_TOPMOST,
            self.monitor.left,
            self.monitor.top,
            self.monitor.width,
            self.monitor.height,
            SWP_NOACTIVATE | SWP_SHOWWINDOW,
        )
        self.visible = True

    def hide(self) -> None:
        self.user32.ShowWindow(self.hwnd, SW_HIDE)
        self.visible = False

    def update_image(self, rgba_img: Image.Image) -> None:
        if rgba_img.mode != "RGBA":
            rgba_img = rgba_img.convert("RGBA")
        if rgba_img.size != (self.monitor.width, self.monitor.height):
            rgba_img = rgba_img.resize(
                (self.monitor.width, self.monitor.height), Image.BILINEAR
            )
        bgra_bytes = rgba_img.tobytes("raw", "BGRa")
        with self._lock:
            if not self.hwnd:
                return
            ctypes.memmove(self._bits_ptr.value, bgra_bytes, self._buf_size)
            ok = self.user32.UpdateLayeredWindow(
                self.hwnd,
                self._hdc_screen,
                ctypes.byref(self._pt_dst),
                ctypes.byref(self._size),
                self._hdc_mem,
                ctypes.byref(self._pt_src),
                0,
                ctypes.byref(self._blend),
                ULW_ALPHA,
            )
            if not ok:
                raise RuntimeError(f"UpdateLayeredWindow failed (err={ctypes.GetLastError()})")

    def clear(self) -> None:
        with self._lock:
            if not self.hwnd:
                return
            ctypes.memset(self._bits_ptr.value, 0, self._buf_size)
            self.user32.UpdateLayeredWindow(
                self.hwnd,
                self._hdc_screen,
                ctypes.byref(self._pt_dst),
                ctypes.byref(self._size),
                self._hdc_mem,
                ctypes.byref(self._pt_src),
                0,
                ctypes.byref(self._blend),
                ULW_ALPHA,
            )

    def pump_events(self) -> None:
        msg = wintypes.MSG()
        PM_REMOVE = 0x0001
        while self.user32.PeekMessageW(ctypes.byref(msg), self.hwnd, 0, 0, PM_REMOVE):
            self.user32.TranslateMessage(ctypes.byref(msg))
            self.user32.DispatchMessageW(ctypes.byref(msg))

    def destroy(self) -> None:
        try:
            self.hide()
            if self._hdc_mem and self._old_bmp:
                self.gdi32.SelectObject(self._hdc_mem, self._old_bmp)
            if self._hbmp:
                self.gdi32.DeleteObject(self._hbmp)
            if self._hdc_mem:
                self.gdi32.DeleteDC(self._hdc_mem)
            if self._hdc_screen:
                self.user32.ReleaseDC(None, self._hdc_screen)
            if self.hwnd:
                self.user32.DestroyWindow(self.hwnd)
                self.hwnd = None
        except Exception:
            pass
