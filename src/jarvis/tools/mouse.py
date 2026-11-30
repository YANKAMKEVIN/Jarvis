from __future__ import annotations

from ctypes import util  # noqa: F401  (tests patch mouse.util.find_library)
from dataclasses import dataclass
from typing import Any

from jarvis.tools.lazy import LazyBackend
from jarvis.tools.mouse_backend import (
    CGPoint as CGPoint,
    CGRect as CGRect,
    CGSize as CGSize,
    CoreGraphicsMouseBackend as CoreGraphicsMouseBackend,
    MouseError as MouseError,
)

MAX_SCROLL_AMOUNT = 10
MOUSE_POSITION_TOLERANCE_POINTS = 2

SCROLL_DIRECTIONS = {"up", "down", "left", "right"}


@dataclass
class MouseTools:
    backend: Any | None = None
    max_scroll_amount: int = MAX_SCROLL_AMOUNT
    tolerance_points: int = MOUSE_POSITION_TOLERANCE_POINTS

    def __post_init__(self) -> None:
        if self.backend is None:
            self.backend = LazyBackend(CoreGraphicsMouseBackend)

    def get_position(self) -> dict[str, Any]:
        x, y = self.backend.get_position()
        screen = self._screen_for_point(x, y)

        return {
            "x": x,
            "y": y,
            "screen_index": screen.get("screen_index") if screen else None,
        }

    def move(self, x: int, y: int) -> dict[str, Any]:
        target_x, target_y = self.validate_coordinates(x, y)
        before = self.get_position()

        self.backend.move(target_x, target_y)
        after = self.get_position()
        confirmed = self._point_matches(after["x"], after["y"], target_x, target_y)

        return {
            "command_executed": True,
            "state_confirmed": confirmed,
            "previous_x": before["x"],
            "previous_y": before["y"],
            "target_x": target_x,
            "target_y": target_y,
            "x": after["x"],
            "y": after["y"],
            "screen_index": after.get("screen_index"),
        }

    def click(self) -> dict[str, Any]:
        position = self.get_position()
        self.backend.click(button="left", click_count=1)

        return {
            "command_executed": True,
            "state_confirmed": False,
            "button": "left",
            "click_count": 1,
            **position,
        }

    def double_click(self) -> dict[str, Any]:
        position = self.get_position()
        self.backend.click(button="left", click_count=2)

        return {
            "command_executed": True,
            "state_confirmed": False,
            "button": "left",
            "click_count": 2,
            **position,
        }

    def right_click(self) -> dict[str, Any]:
        position = self.get_position()
        self.backend.click(button="right", click_count=1)

        return {
            "command_executed": True,
            "state_confirmed": False,
            "button": "right",
            "click_count": 1,
            **position,
        }

    def scroll(self, direction: str, amount: int = 3) -> dict[str, Any]:
        normalized_direction = self.validate_scroll_direction(direction)
        normalized_amount = self.validate_scroll_amount(amount)
        position = self.get_position()

        self.backend.scroll(normalized_direction, normalized_amount)

        return {
            "command_executed": True,
            "state_confirmed": False,
            "direction": normalized_direction,
            "amount": normalized_amount,
            **position,
        }

    def validate_coordinates(self, x: int, y: int) -> tuple[int, int]:
        if not self._is_strict_int(x) or not self._is_strict_int(y):
            raise MouseError(
                "Les coordonnees souris doivent etre des entiers.",
                "invalid_coordinates",
            )

        if self._screen_for_point(x, y) is None:
            raise MouseError(
                "Les coordonnees souris sont hors de tous les ecrans disponibles.",
                "coordinates_out_of_bounds",
                {"x": x, "y": y},
            )

        return x, y

    @staticmethod
    def validate_scroll_direction(direction: str) -> str:
        if not isinstance(direction, str):
            raise MouseError("Direction de scroll invalide.", "invalid_scroll_direction")

        normalized = direction.strip().lower()

        if normalized not in SCROLL_DIRECTIONS:
            raise MouseError("Direction de scroll invalide.", "invalid_scroll_direction")

        return normalized

    def validate_scroll_amount(self, amount: int) -> int:
        if not self._is_strict_int(amount):
            raise MouseError("Quantite de scroll invalide.", "invalid_scroll_amount")

        if not 1 <= amount <= self.max_scroll_amount:
            raise MouseError(
                f"La quantite de scroll doit etre comprise entre 1 et {self.max_scroll_amount}.",
                "scroll_amount_out_of_bounds",
                {"amount": amount, "max_amount": self.max_scroll_amount},
            )

        return amount

    def _screen_for_point(self, x: int, y: int) -> dict[str, int] | None:
        for screen in self.backend.screens():
            if (
                screen["x"] <= x < screen["x"] + screen["width"]
                and screen["y"] <= y < screen["y"] + screen["height"]
            ):
                return screen

        return None

    def _point_matches(
        self,
        observed_x: int,
        observed_y: int,
        target_x: int,
        target_y: int,
    ) -> bool:
        return (
            abs(observed_x - target_x) <= self.tolerance_points
            and abs(observed_y - target_y) <= self.tolerance_points
        )

    @staticmethod
    def _is_strict_int(value: Any) -> bool:
        return isinstance(value, int) and not isinstance(value, bool)
