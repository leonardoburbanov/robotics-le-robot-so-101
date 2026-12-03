"""Operator input for calibration steps: desktop windows and console, or the web panel."""

from __future__ import annotations

import queue
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

import numpy as np
import pygame

from so101 import see


class Cancelled(Exception):
    """The operator pressed q, closed the window, or cancelled from the panel."""


@dataclass(frozen=True)
class Pick:
    """One operator action: a pixel click, or a key name such as s, w, undo, enter."""

    kind: str
    x: float = 0.0
    y: float = 0.0


class Operator(Protocol):
    """Input port for calibration steps. The implementation decides the medium."""

    def pause(self, message: str) -> None:
        """Show a message and wait until the operator presses Enter."""

    def pick(self, frame_bgr: np.ndarray | None, prompt: str, keys: set[str]) -> Pick:
        """Show an optional photo and wait for one allowed action. q raises Cancelled."""

    def close(self) -> None:
        """Release any window the operator opened."""


_KEYS = {pygame.K_s: "s", pygame.K_w: "w", pygame.K_z: "undo", pygame.K_RETURN: "enter"}


class ConsoleOperator:
    """Desktop operator: a pygame window for photos, the console for text prompts."""

    def __init__(self) -> None:
        self._screen: pygame.Surface | None = None
        self._size: tuple[int, int] | None = None
        self._font: pygame.font.Font | None = None
        self._clock: pygame.time.Clock | None = None

    def pause(self, message: str) -> None:
        """Print the message and wait for Enter in the console."""
        input(f"{message} ")

    def pick(self, frame_bgr: np.ndarray | None, prompt: str, keys: set[str]) -> Pick:
        """Wait for a click or key in the window, or a typed key when there is no photo."""
        if frame_bgr is None:
            return self._console_key(prompt, keys)
        return self._window_pick(frame_bgr, prompt, keys)

    def close(self) -> None:
        """Close the pygame window and release it."""
        if self._font is not None:
            pygame.quit()
            self._screen = None
            self._size = None
            self._font = None
            self._clock = None

    def _console_key(self, prompt: str, keys: set[str]) -> Pick:
        """Read one allowed key from the console. Empty input means Enter."""
        while True:
            cmd = input(f"{prompt} ").strip().lower()
            kind = {"": "enter", "q": "quit"}.get(cmd, cmd)
            if kind == "quit":
                raise Cancelled("calibracion cancelada")
            if kind in keys:
                return Pick(kind)
            print(f"opciones: {', '.join(sorted(keys))} o q")

    def _window_pick(self, frame_bgr: np.ndarray, prompt: str, keys: set[str]) -> Pick:
        """Show the photo in pygame until a click or an allowed key arrives."""
        rgb = np.ascontiguousarray(frame_bgr[:, :, ::-1])
        h, w = rgb.shape[:2]
        if self._font is None:
            pygame.init()
            self._font = pygame.font.SysFont("consolas", 22)
            self._clock = pygame.time.Clock()
        if self._size != (w, h):
            self._screen = pygame.display.set_mode((w, h))
            self._size = (w, h)
        pygame.display.set_caption(prompt)
        pygame.event.clear()
        surface = pygame.image.frombuffer(rgb.tobytes(), (w, h), "RGB")
        while True:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    raise Cancelled("calibracion cancelada")
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_q:
                        raise Cancelled("calibracion cancelada")
                    kind = _KEYS.get(event.key)
                    if kind in keys:
                        return Pick(kind)
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and "click" in keys:
                    return Pick("click", float(event.pos[0]), float(event.pos[1]))
            self._screen.blit(surface, (0, 0))
            self._screen.blit(self._font.render(prompt, True, (255, 255, 0)), (8, 8))
            pygame.display.flip()
            self._clock.tick(30)


class WebOperator:
    """Panel operator: publishes the prompt and photo, then waits for POST /calib/event."""

    def __init__(self, publish: Callable[[dict], None]) -> None:
        self._publish = publish
        self._events: queue.Queue[Pick] = queue.Queue()

    def push(self, pick: Pick) -> None:
        """Called from the HTTP thread with the click or key the operator sent."""
        self._events.put(pick)

    def pause(self, message: str) -> None:
        """Show the message on the panel and wait for its Enter button."""
        self.pick(None, message, {"enter"})

    def pick(self, frame_bgr: np.ndarray | None, prompt: str, keys: set[str]) -> Pick:
        """Publish the prompt and photo, then block until an allowed action arrives."""
        while not self._events.empty():
            self._events.get_nowait()
        photo = see.jpeg_b64(frame_bgr) if frame_bgr is not None else None
        self._publish({"calib": {"prompt": prompt, "keys": sorted(keys), "photo_jpeg": photo}})
        while True:
            pick = self._events.get()
            if pick.kind == "quit":
                raise Cancelled("calibracion cancelada desde el panel")
            if pick.kind in keys:
                return pick

    def close(self) -> None:
        """Nothing to release: the panel owns its own window."""
