"""One scale factor for GRACy's windows on high-DPI displays (#108). Python 3.7, stdlib only.

GRACy's windows place every widget at fixed pixels. Raising Linux's display scaling raises the
desktop's font DPI (Xft.dpi), which Qt follows for text only, so text outgrows its boxes.
"""

import ctypes
import ctypes.util
import math
import os
import warnings


def parse_xft_dpi(resources):
    """The Xft.dpi value in an X resource string (as `xrdb -query` prints it), or None."""
    for line in (resources or "").splitlines():
        name, _, value = line.partition(":")
        if name.strip() == "Xft.dpi":
            return _positive(value.strip())
    return None


def read_xft_dpi(display=None):
    """The desktop's Xft.dpi, read from the X server through libX11, or None if there isn't one.

    display: an X display name such as ":0"; None means $DISPLAY. libX11 is already present on any
    machine that can show GRACy's windows (Qt and Tk use it).
    """
    try:
        x11 = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
    except OSError:
        return None
    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x11.XResourceManagerString.restype = ctypes.c_char_p
    x11.XResourceManagerString.argtypes = [ctypes.c_void_p]
    x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
    dpy = x11.XOpenDisplay(display.encode() if display else None)
    if not dpy:
        return None
    try:
        resources = x11.XResourceManagerString(dpy)   # copied into a bytes object here
    finally:
        x11.XCloseDisplay(dpy)
    return parse_xft_dpi(resources.decode("utf-8", "replace") if resources else None)


def _positive(value):
    """value as a positive finite float, or None."""
    try:
        number = float(value)
    except ValueError:
        return None
    return number if number > 0 and math.isfinite(number) else None


def scale_factor(environ, xft_dpi):
    """The factor to scale GRACy's windows by."""
    if "GRACY_SCALE" in environ:
        override = _positive(environ["GRACY_SCALE"])
        if override is not None:
            return override
        warnings.warn("GRACY_SCALE=%r is not a positive number; ignoring it" % environ["GRACY_SCALE"])
    if _positive(environ.get("QT_SCALE_FACTOR", "")) is not None:
        return _positive(environ["QT_SCALE_FACTOR"])
    dpi = xft_dpi()
    if dpi is None:
        return 1.0
    return max(dpi / 96.0, 1.0)   # a desktop below 96 dpi doesn't shrink GRACy (maintainer, #108)


def apply_qt_scaling(environ=None, xft_dpi=read_xft_dpi):
    """Set Qt to scale everything by the factor, before the module creates its QApplication.

    environ: the environment to set (default: this process's, os.environ).

    Qt's font DPI is held at 96 so text is scaled once, by the factor, not again by Xft.dpi.
    """
    if environ is None:
        environ = os.environ
    factor = scale_factor(environ, xft_dpi)
    environ["QT_SCALE_FACTOR"] = "%g" % factor
    environ.setdefault("QT_FONT_DPI", "96")
    return factor
