import pygame

from v3xctrl_ui.core.controllers.input.GamepadController import GamepadController
from v3xctrl_ui.core.controllers.input.KeyAxisHandler import KeyAxisHandler
from v3xctrl_ui.core.Settings import Settings


class InputController:
    """Manages keyboard and gamepad input handling."""

    THROTTLE_RANGE = (-1.0, 1.0)
    STEERING_RANGE = (-1.0, 1.0)

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.gamepad_controller = GamepadController()
        self.key_handlers: dict[str, KeyAxisHandler] = {}

        self._setup_gamepad_controller()
        self._setup_key_handlers()

    def read_inputs(self) -> tuple[float, float]:
        """Read current input values. Returns (throttle, steering)."""
        pressed_keys = pygame.key.get_pressed()
        gamepad_inputs = self.gamepad_controller.read_drive_inputs()

        # Start with keyboard inputs
        throttle = self.key_handlers["throttle"].update(pressed_keys)
        steering = self.key_handlers["steering"].update(pressed_keys)

        # Override with gamepad if available
        if gamepad_inputs:
            steering = gamepad_inputs["steering"]
            throttle_input = gamepad_inputs["throttle"]
            brake_input = gamepad_inputs["brake"]
            throttle = throttle_input - brake_input

        return throttle, steering

    def apply_settings(self, settings: Settings) -> None:
        self.settings = settings

        self._configure_gamepad_controller()
        self._setup_key_handlers()

    def shutdown(self) -> None:
        self.gamepad_controller.stop()

    def _setup_gamepad_controller(self) -> None:
        self._configure_gamepad_controller()
        self.gamepad_controller.start()

    def _configure_gamepad_controller(self) -> None:
        for guid, calibration in self.settings.calibrations.by_guid.items():
            self.gamepad_controller.set_calibration(guid, calibration)

        if self.settings.input.guid:
            self.gamepad_controller.set_active(self.settings.input.guid)

    def _setup_key_handlers(self) -> None:
        keyboard = self.settings.controls.keyboard

        self.key_handlers = {
            "throttle": KeyAxisHandler(
                positive=keyboard.throttle_up,
                negative=keyboard.throttle_down,
                min_val=self.THROTTLE_RANGE[0],
                max_val=self.THROTTLE_RANGE[1],
            ),
            "steering": KeyAxisHandler(
                positive=keyboard.steering_right,
                negative=keyboard.steering_left,
                min_val=self.STEERING_RANGE[0],
                max_val=self.STEERING_RANGE[1],
            ),
        }
