"""CoreGraphics mouse backend (ctypes) and the mouse error type."""

from __future__ import annotations

import ctypes
from ctypes import util
from typing import Any


class MouseError(Exception):
    def __init__(
        self,
        message: str,
        code: str,
        data: dict[str, Any] | None = None,
    ):
        super().__init__(message)
        self.message = message
        self.code = code
        self.data = data or {}


class CGPoint(ctypes.Structure):
    _fields_ = [
        ("x", ctypes.c_double),
        ("y", ctypes.c_double),
    ]


class CGSize(ctypes.Structure):
    _fields_ = [
        ("width", ctypes.c_double),
        ("height", ctypes.c_double),
    ]


class CGRect(ctypes.Structure):
    _fields_ = [
        ("origin", CGPoint),
        ("size", CGSize),
    ]


class CoreGraphicsMouseBackend:
    kCGHIDEventTap = 0
    kCGEventLeftMouseDown = 1
    kCGEventLeftMouseUp = 2
    kCGEventRightMouseDown = 3
    kCGEventRightMouseUp = 4
    kCGEventMouseMoved = 5
    kCGMouseButtonLeft = 0
    kCGMouseButtonRight = 1
    kCGMouseEventClickState = 1
    kCGScrollEventUnitLine = 1
    kCGNullDirectDisplay = 0

    def __init__(self, core_graphics=None, core_foundation=None):
        self.core_graphics = (
            core_graphics if core_graphics is not None else self._load_framework("CoreGraphics")
        )
        self.core_foundation = (
            core_foundation
            if core_foundation is not None
            else self._load_framework("CoreFoundation")
        )
        self._configure_signatures()

    @staticmethod
    def _load_framework(name: str):
        path = util.find_library(name)

        if path is None:
            raise MouseError(
                f"Le framework macOS {name} est indisponible.",
                "framework_missing",
            )

        return ctypes.CDLL(path)

    def _configure_signatures(self) -> None:
        cg = self.core_graphics

        cg.CGEventCreate.argtypes = [ctypes.c_void_p]
        cg.CGEventCreate.restype = ctypes.c_void_p
        cg.CGEventGetLocation.argtypes = [ctypes.c_void_p]
        cg.CGEventGetLocation.restype = CGPoint
        cg.CGEventCreateMouseEvent.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            CGPoint,
            ctypes.c_uint32,
        ]
        cg.CGEventCreateMouseEvent.restype = ctypes.c_void_p
        cg.CGEventCreateScrollWheelEvent.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_int32,
            ctypes.c_int32,
        ]
        cg.CGEventCreateScrollWheelEvent.restype = ctypes.c_void_p
        cg.CGEventSetIntegerValueField.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_int64,
        ]
        cg.CGEventSetIntegerValueField.restype = None
        cg.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
        cg.CGEventPost.restype = None
        cg.CGGetActiveDisplayList.argtypes = [
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.POINTER(ctypes.c_uint32),
        ]
        cg.CGGetActiveDisplayList.restype = ctypes.c_int32
        cg.CGDisplayBounds.argtypes = [ctypes.c_uint32]
        cg.CGDisplayBounds.restype = CGRect

        self.core_foundation.CFRelease.argtypes = [ctypes.c_void_p]
        self.core_foundation.CFRelease.restype = None

    def get_position(self) -> tuple[int, int]:
        event = self.core_graphics.CGEventCreate(None)

        if not event:
            raise MouseError(
                "Impossible de lire la position de la souris.",
                "core_graphics_error",
            )

        try:
            point = self.core_graphics.CGEventGetLocation(event)
            return round(point.x), round(point.y)
        finally:
            self.core_foundation.CFRelease(event)

    def screens(self) -> list[dict[str, int]]:
        max_displays = 32
        display_ids = (ctypes.c_uint32 * max_displays)()
        display_count = ctypes.c_uint32(0)
        status = self.core_graphics.CGGetActiveDisplayList(
            max_displays,
            display_ids,
            ctypes.byref(display_count),
        )

        if status != 0:
            raise MouseError(
                "Impossible de lire la liste des ecrans.",
                "core_graphics_error",
            )

        screens = []

        for index in range(display_count.value):
            bounds = self.core_graphics.CGDisplayBounds(display_ids[index])
            screens.append(
                {
                    "screen_index": index,
                    "display_id": int(display_ids[index]),
                    "x": round(bounds.origin.x),
                    "y": round(bounds.origin.y),
                    "width": round(bounds.size.width),
                    "height": round(bounds.size.height),
                }
            )

        if not screens:
            raise MouseError("Aucun ecran disponible.", "no_screen")

        return screens

    def move(self, x: int, y: int) -> None:
        event = self._create_mouse_event(
            self.kCGEventMouseMoved,
            x,
            y,
            self.kCGMouseButtonLeft,
        )
        self._post_and_release(event)

    def click(self, button: str = "left", click_count: int = 1) -> None:
        x, y = self.get_position()
        event_types, cg_button = self._button_event_types(button)

        for state in range(1, click_count + 1):
            down = self._create_mouse_event(event_types[0], x, y, cg_button)
            up = self._create_mouse_event(event_types[1], x, y, cg_button)
            self.core_graphics.CGEventSetIntegerValueField(
                down,
                self.kCGMouseEventClickState,
                state,
            )
            self.core_graphics.CGEventSetIntegerValueField(
                up,
                self.kCGMouseEventClickState,
                state,
            )
            self._post_and_release(down)
            self._post_and_release(up)

    def scroll(self, direction: str, amount: int) -> None:
        vertical = 0
        horizontal = 0

        if direction == "up":
            vertical = amount
        elif direction == "down":
            vertical = -amount
        elif direction == "left":
            horizontal = -amount
        elif direction == "right":
            horizontal = amount
        else:
            raise MouseError("Direction de scroll invalide.", "invalid_scroll_direction")

        event = self.core_graphics.CGEventCreateScrollWheelEvent(
            None,
            self.kCGScrollEventUnitLine,
            2,
            vertical,
            horizontal,
        )

        if not event:
            raise MouseError(
                "Impossible de creer l'evenement de scroll.",
                "core_graphics_error",
            )

        self._post_and_release(event)

    def _create_mouse_event(
        self,
        event_type: int,
        x: int,
        y: int,
        button: int,
    ):
        event = self.core_graphics.CGEventCreateMouseEvent(
            None,
            event_type,
            CGPoint(float(x), float(y)),
            button,
        )

        if not event:
            raise MouseError(
                "Impossible de creer l'evenement souris.",
                "core_graphics_error",
            )

        return event

    def _post_and_release(self, event) -> None:
        try:
            self.core_graphics.CGEventPost(self.kCGHIDEventTap, event)
        except PermissionError as error:
            raise MouseError(
                "Permission Accessibility refusee pour la souris.",
                "accessibility_permission_error",
            ) from error
        finally:
            self.core_foundation.CFRelease(event)

    def _button_event_types(self, button: str) -> tuple[tuple[int, int], int]:
        if button == "left":
            return (
                (self.kCGEventLeftMouseDown, self.kCGEventLeftMouseUp),
                self.kCGMouseButtonLeft,
            )

        if button == "right":
            return (
                (self.kCGEventRightMouseDown, self.kCGEventRightMouseUp),
                self.kCGMouseButtonRight,
            )

        raise MouseError("Bouton souris invalide.", "invalid_mouse_button")
