"""Windows Per-Monitor DPI awareness and normalized-to-physical coordinate mapping."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass

# DPI awareness constants
DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)
DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE = ctypes.c_void_p(-3)
PROCESS_PER_MONITOR_DPI_AWARE = 2

MONITOR_DEFAULTTOPRIMARY = 1
MDT_EFFECTIVE_DPI = 0


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", wintypes.DWORD),
    ]


@dataclass(frozen=True)
class MonitorGeometry:
    """Physical pixel geometry and DPI scale of a Windows monitor."""

    left: int
    top: int
    width: int
    height: int
    dpi_x: int
    dpi_y: int

    @property
    def scale_x(self) -> float:
        return self.dpi_x / 96.0

    @property
    def scale_y(self) -> float:
        return self.dpi_y / 96.0

    @property
    def scale_percent(self) -> int:
        return round(self.scale_x * 100)


_dpi_initialized = False


def enable_dpi_awareness() -> str:
    """Enable the highest supported Windows DPI awareness before any GUI/capture calls."""
    global _dpi_initialized
    if _dpi_initialized:
        return "already-set"

    user32 = ctypes.windll.user32
    # 1. Windows 10 1703+: Per-Monitor V2
    try:
        user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetProcessDpiAwarenessContext.restype = wintypes.BOOL
        if user32.SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2):
            _dpi_initialized = True
            return "per-monitor-v2"
        if user32.SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE):
            _dpi_initialized = True
            return "per-monitor-v1"
    except Exception:
        pass

    # 2. Windows 8.1+: shcore SetProcessDpiAwareness
    try:
        shcore = ctypes.windll.shcore
        hr = shcore.SetProcessDpiAwareness(PROCESS_PER_MONITOR_DPI_AWARE)
        if hr in (0, -2147024891):  # S_OK or E_ACCESSDENIED (already set)
            _dpi_initialized = True
            return "shcore-per-monitor"
    except Exception:
        pass

    # 3. Fallback: Vista+ SetProcessDPIAware
    try:
        user32.SetProcessDPIAware()
        _dpi_initialized = True
        return "system-aware"
    except Exception:
        return "unaware"


def get_primary_monitor() -> MonitorGeometry:
    """Return physical pixel bounds and effective DPI of the primary monitor."""
    enable_dpi_awareness()
    user32 = ctypes.windll.user32

    pt = POINT(0, 0)
    user32.MonitorFromPoint.argtypes = [POINT, wintypes.DWORD]
    user32.MonitorFromPoint.restype = wintypes.HMONITOR
    hmon = user32.MonitorFromPoint(pt, MONITOR_DEFAULTTOPRIMARY)

    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)]
    user32.GetMonitorInfoW.restype = wintypes.BOOL
    if not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
        w = user32.GetSystemMetrics(0)
        h = user32.GetSystemMetrics(1)
        return MonitorGeometry(0, 0, w, h, 96, 96)

    dpi_x, dpi_y = 96, 96
    try:
        shcore = ctypes.windll.shcore
        dx = wintypes.UINT()
        dy = wintypes.UINT()
        shcore.GetDpiForMonitor.argtypes = [
            wintypes.HMONITOR,
            ctypes.c_int,
            ctypes.POINTER(wintypes.UINT),
            ctypes.POINTER(wintypes.UINT),
        ]
        shcore.GetDpiForMonitor.restype = ctypes.c_long
        if shcore.GetDpiForMonitor(hmon, MDT_EFFECTIVE_DPI, ctypes.byref(dx), ctypes.byref(dy)) == 0:
            dpi_x, dpi_y = int(dx.value), int(dy.value)
    except Exception:
        hdc = user32.GetDC(None)
        if hdc:
            dpi_x = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)  # LOGPIXELSX
            dpi_y = ctypes.windll.gdi32.GetDeviceCaps(hdc, 90)  # LOGPIXELSY
            user32.ReleaseDC(None, hdc)

    return MonitorGeometry(
        left=int(mi.rcMonitor.left),
        top=int(mi.rcMonitor.top),
        width=int(mi.rcMonitor.right - mi.rcMonitor.left),
        height=int(mi.rcMonitor.bottom - mi.rcMonitor.top),
        dpi_x=dpi_x,
        dpi_y=dpi_y,
    )


def clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def norm_to_px(nx: float, ny: float, width: int, height: int) -> tuple[float, float]:
    """Map normalized image coordinates [0..1] into physical overlay pixel coordinates.

    Because both the BitBlt screen capture and the UpdateLayeredWindow overlay run in
    Per-Monitor DPI V2 physical pixels, the mapping is exact at 100%, 125%, 150%, etc.
    """
    return clamp01(nx) * width, clamp01(ny) * height


def logical_to_physical_px(
    lx: float, ly: float, scale_factor: float
) -> tuple[int, int]:
    """Convert Windows logical (96-DPI-virtualized) coordinates to physical pixels."""
    return round(lx * scale_factor), round(ly * scale_factor)
