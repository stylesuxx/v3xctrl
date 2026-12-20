"""
GamepadController does what the name implies:
* Checks for new gampepads regularly
* Updates the list of active gamepads
* Updates the list of active settings
* Notifies observers when the list of gamepads or settings changes

One gamepad can be active at a time, but there can be multiple gamepads
connected. The controller will provide you with the latest input reads from the
active gampad, normalized based on the calibration.

NOTE: Make sure to add observers before starting the GamepadController, otherwise
      you might miss the first update.
"""

import copy
import logging
import threading
from collections.abc import Callable
from enum import StrEnum
from typing import Any

import pygame
from pygame.joystick import JoystickType

from v3xctrl_helper import clamp

logger = logging.getLogger(__name__)


class PropulsionAxis(StrEnum):
    THROTTLE = "throttle"
    BRAKE = "brake"


class GamepadController(threading.Thread):
    REFRESH_INTERVAL_MS = 1000
    # Steering and throttle each need their own axis. Devices with fewer can
    # never finish calibration, e.g. a keyboard's System Control interface that
    # udev tags as a joystick.
    MINIMUM_AXIS_COUNT = 2
    # Normalized distance from rest below which throttle and brake count as released.
    NEUTRAL_THRESHOLD = 0.05

    def __init__(self) -> None:
        super().__init__(daemon=True)
        pygame.joystick.init()

        self._lock = threading.Lock()
        self._gamepads: dict[str, JoystickType] = {}
        self._settings: dict[str, Any] = {}  # Calibration/settings per GUID
        self._observers: list[Callable[[dict[str, JoystickType]], None]] = []

        self._active_guid: str | None = None
        self._active_gamepad: JoystickType | None = None
        self._active_settings: dict[str, Any] | None = None
        # The gamepad whose throttle and brake have been seen at rest since it became active.
        self._armed_gamepad: JoystickType | None = None
        self._warned_not_at_neutral = False

        self._previous_guids: set[str] = set()
        self._previous_skipped_guids: set[str] = set()

        self._stop_event = threading.Event()

    def run(self) -> None:
        while not self._stop_event.is_set():
            try:
                gamepads: dict[str, JoystickType] = {}
                skipped_guids: set[str] = set()
                for i in range(pygame.joystick.get_count()):
                    try:
                        js = pygame.joystick.Joystick(i)
                        guid = js.get_guid()

                        if js.get_numaxes() < self.MINIMUM_AXIS_COUNT:
                            if guid not in self._previous_skipped_guids:
                                logger.debug(
                                    f"Skipping {js.get_name()}: {js.get_numaxes()} axes, "
                                    f"needs {self.MINIMUM_AXIS_COUNT}"
                                )
                            skipped_guids.add(guid)
                            continue

                        if guid not in gamepads:
                            gamepads[guid] = js

                    except pygame.error:
                        continue

                self._previous_skipped_guids = skipped_guids

                guids = set(gamepads.keys())
                if guids != self._previous_guids:
                    logger.info("New gamepad detected")

                    with self._lock:
                        self._gamepads = gamepads
                        self._previous_guids = guids

                        """
                        If the default gamepad (according to setting) is available,
                        use it.
                        """
                        if self._active_guid and gamepads.get(self._active_guid):
                            if not self._active_gamepad or not self._active_settings:
                                self._set_active_unlocked(self._active_guid)
                                logger.info("Found default gamepad")
                        else:
                            """
                            Check if another gamepad for which we have a
                            configuration is available, if so, use the first
                            matching one.
                            """
                            for id in guids:
                                if id in self._settings and (not self._active_gamepad or not self._active_settings):
                                    self._set_active_unlocked(id)
                                    logger.info("Found gamepad with calibration")
                                    break

                        # No known gamepad found (gamepad disconnected)
                        if self._active_guid not in guids:
                            self._active_gamepad = None
                            self._active_settings = None

                        observers = list(self._observers)

                    for cb in observers:
                        cb(gamepads)

                pygame.time.wait(self.REFRESH_INTERVAL_MS)
            except pygame.error:
                break

    def add_observer(self, callback: Callable[[dict[str, JoystickType]], None]) -> None:
        with self._lock:
            self._observers.append(callback)

    def get_gamepads(self) -> dict[str, JoystickType]:
        return self._gamepads

    def get_gamepad(self, guid: str) -> JoystickType:
        return self._gamepads[guid]

    def set_calibration(self, guid: str, settings: dict[str, Any]) -> None:
        """Store a copy, so later edits to the caller's dict stay out of the polling thread."""
        with self._lock:
            self._settings[guid] = copy.deepcopy(settings)
            if guid == self._active_guid:
                self._set_active_unlocked(guid)

    def get_calibrations(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._settings)

    def get_calibration(self, guid: str) -> dict[str, Any]:
        with self._lock:
            calibration: dict[str, Any] = copy.deepcopy(self._settings.get(guid, {}))

        return calibration

    def get_active(self) -> str | None:
        return self._active_guid

    def get_axis_inversion(self) -> dict[str, bool]:
        with self._lock:
            settings = self._active_settings

        if not settings:
            return {}

        result: dict[str, bool] = {}
        for key, cfg in settings.items():
            if key != "buttons":
                result[key] = cfg.get("invert", False)

        return result

    def set_active(self, guid: str) -> None:
        with self._lock:
            self._set_active_unlocked(guid)

    def handle_device_removed(self, instance_id: int) -> None:
        """
        Drop the active gamepad as soon as SDL reports its removal. A device
        that drops and re-enumerates between two polls leaves the GUID list
        unchanged, so the next poll is forced to treat the list as changed and
        bind the new device.
        """
        with self._lock:
            if self._active_gamepad is None or self._active_gamepad.get_instance_id() != instance_id:
                return

            self._active_gamepad = None
            self._active_settings = None
            self._previous_guids = set()

    def read_inputs(self, apply_deadband: bool = True) -> dict[str, float] | None:
        with self._lock:
            js = self._active_gamepad
            settings = self._active_settings

        return self._read_inputs_from(js, settings, apply_deadband)

    def read_drive_inputs(self) -> dict[str, float] | None:
        """
        Inputs for driving. A gamepad that just became active reports throttle
        and brake as 0 until both have been seen at rest, so a controller that
        is plugged in mid-session cannot move the car on its own.
        """
        with self._lock:
            js = self._active_gamepad
            settings = self._active_settings
            is_armed = js is not None and js is self._armed_gamepad

        values = self._read_inputs_from(js, settings, apply_deadband=True)
        if values is None or is_armed:
            return values

        if self._is_at_neutral(values):
            with self._lock:
                if self._active_gamepad is js:
                    self._armed_gamepad = js
            if self._warned_not_at_neutral:
                logger.info("Throttle and brake released, gamepad input enabled")
                self._warned_not_at_neutral = False
            return values

        if not self._warned_not_at_neutral:
            logger.warning("Gamepad throttle or brake is not at rest, holding them at 0 until released")
            self._warned_not_at_neutral = True

        for axis in PropulsionAxis:
            if axis in values:
                values[axis] = 0.0

        return values

    def _is_at_neutral(self, values: dict[str, float]) -> bool:
        return all(abs(values.get(axis, 0.0)) <= self.NEUTRAL_THRESHOLD for axis in PropulsionAxis)

    def _read_inputs_from(
        self, js: JoystickType | None, settings: dict[str, Any] | None, apply_deadband: bool
    ) -> dict[str, float] | None:
        if not js or not js.get_init() or not settings:
            return None

        values: dict[str, float] = {}
        for key, cfg in settings.items():
            if key == "buttons":
                continue

            axis = cfg.get("axis")
            if axis is not None and 0 <= axis < js.get_numaxes():
                try:
                    raw = js.get_axis(axis)
                    normalized = 0.0

                    invert = cfg.get("invert")
                    min_cal = cfg.get("min")
                    max_cal = cfg.get("max")
                    raw = clamp(raw, min_cal, max_cal)

                    center_cal = cfg.get("center", None)
                    if center_cal is not None:
                        normalized = self._remap_centered(raw, (min_cal, center_cal, max_cal), (-1.0, 0.0, 1.0))
                        if invert:
                            normalized = -normalized
                    else:
                        if invert:
                            min_cal, max_cal = max_cal, min_cal

                        normalized = self._remap(raw, (min_cal, max_cal), (0.0, 1.0))

                    if apply_deadband:
                        deadband_pct = cfg.get("deadband", 0) / 100.0

                        if center_cal is not None:
                            # Deadband symmetric around center (0.0)
                            if abs(normalized) < deadband_pct:
                                normalized = 0.0
                            else:
                                sign = 1.0 if normalized > 0 else -1.0
                                normalized = sign * (abs(normalized) - deadband_pct) / (1.0 - deadband_pct)
                        else:
                            # Deadband from start (0.0)
                            if normalized < deadband_pct:
                                normalized = 0.0
                            else:
                                normalized = (normalized - deadband_pct) / (1.0 - deadband_pct)

                    values[key] = normalized
                except pygame.error:
                    continue

        return values

    def get_button_mapping(self, button_name: str) -> Any | None:
        with self._lock:
            settings = self._active_settings

        if not settings:
            return None

        buttons = settings.get("buttons", {})

        return buttons.get(button_name)

    def stop(self) -> None:
        self._stop_event.set()
        if self.is_alive():
            self.join(timeout=2)

    def _set_active_unlocked(self, guid: str) -> None:
        self._active_guid = guid

        js = self._gamepads.get(self._active_guid)
        settings = self._settings.get(self._active_guid)

        self._active_gamepad = None
        self._active_settings = None
        if js and settings:
            self._active_gamepad = js
            self._active_settings = settings

    def _remap_centered(
        self, value: float, calibrated: tuple[float, float, float], normalized: tuple[float, float, float]
    ) -> float:
        in_min, in_center, in_max = calibrated
        out_min, out_center, out_max = normalized
        if value < in_center:
            in_span = in_center - in_min
            out_span = out_center - out_min

            if in_span == 0:
                return 0

            scale = (value - in_min) / in_span

            return out_min + out_span * scale
        else:
            in_span = in_max - in_center
            out_span = out_max - out_center

            if in_span == 0:
                return 0

            scale = (value - in_center) / in_span

            return out_center + scale * out_span

    def _remap(self, value: float, calibrated: tuple[float, float], normalized: tuple[float, float]) -> float:
        in_min, in_max = calibrated
        out_min, out_max = normalized
        in_span = in_max - in_min
        out_span = out_max - out_min

        if in_span == 0:
            return 0

        scale = (value - in_min) / in_span

        return out_min + scale * out_span
