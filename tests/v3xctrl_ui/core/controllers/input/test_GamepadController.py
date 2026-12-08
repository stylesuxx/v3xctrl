# Required before importing pygame, otherwise screen might flicker during tests
import os

os.environ["SDL_VIDEODRIVER"] = "dummy"

import unittest
from unittest.mock import MagicMock, patch

import pygame

from v3xctrl_ui.core.controllers.input.GamepadController import GamepadController


@patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.joystick.init")
class TestGamepadController(unittest.TestCase):
    def setUp(self):
        self.mgr = GamepadController()

    def test_add_observer_and_get_gamepads(self, mock_js_init):
        cb = MagicMock()
        self.mgr.add_observer(cb)
        self.assertIn(cb, self.mgr._observers)
        self.assertEqual(self.mgr.get_gamepads(), {})

    def test_get_gamepad(self, mock_js_init):
        fake_js = MagicMock()
        self.mgr._gamepads["guid1"] = fake_js
        self.assertIs(self.mgr.get_gamepad("guid1"), fake_js)

    def test_calibration_methods(self, mock_js_init):
        self.mgr.set_calibration("g1", {"axis": 0})
        self.assertEqual(self.mgr.get_calibration("g1"), {"axis": 0})
        self.assertIn("g1", self.mgr.get_calibrations())

    def test_set_active_and_unlocked(self, mock_js_init):
        fake_js = MagicMock()
        fake_js.get_init.return_value = False
        self.mgr._gamepads["g1"] = fake_js
        self.mgr._settings["g1"] = {"axis": 0}
        self.mgr.set_active("g1")
        self.assertIs(self.mgr._active_gamepad, fake_js)
        self.assertEqual(self.mgr._active_settings, {"axis": 0})

        self.mgr._set_active_unlocked("g2")
        self.assertIsNone(self.mgr._active_gamepad)

    def test_remap_centered_and_remap(self, mock_js_init):
        self.assertAlmostEqual(self.mgr._remap_centered(5, (0, 5, 10), (-1, 0, 1)), 0)
        self.assertEqual(self.mgr._remap_centered(5, (5, 5, 10), (-1, 0, 1)), 0)

        self.assertAlmostEqual(self.mgr._remap(5, (0, 10), (0, 1)), 0.5)
        self.assertEqual(self.mgr._remap(5, (5, 5), (0, 1)), 0)

    @patch("v3xctrl_ui.core.controllers.input.GamepadController.clamp", side_effect=lambda v, a, b: v)
    def test_read_inputs_with_center_and_invert(self, mock_clamp, mock_js_init):
        js = MagicMock()
        js.get_init.return_value = True
        js.get_numaxes.return_value = 1
        js.get_axis.return_value = 0.5

        self.mgr._active_gamepad = js
        self.mgr._active_settings = {"steering": {"axis": 0, "invert": True, "min": -1.0, "max": 1.0, "center": 0.0}}
        values = self.mgr.read_inputs()
        self.assertIn("steering", values)
        self.assertLessEqual(values["steering"], 0)

    @patch("v3xctrl_ui.core.controllers.input.GamepadController.clamp", side_effect=lambda v, a, b: v)
    def test_read_inputs_without_center(self, mock_clamp, mock_js_init):
        js = MagicMock()
        js.get_init.return_value = True
        js.get_numaxes.return_value = 1
        js.get_axis.return_value = 0.5

        self.mgr._active_gamepad = js
        self.mgr._active_settings = {"throttle": {"axis": 0, "invert": False, "min": 0.0, "max": 1.0}}
        values = self.mgr.read_inputs()
        self.assertIn("throttle", values)

    def test_read_inputs_returns_none_when_inactive(self, mock_js_init):
        self.mgr._active_gamepad = None
        self.assertIsNone(self.mgr.read_inputs())

    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.error", new=Exception)
    def test_read_inputs_handles_pygame_error(self, mock_js_init):
        js = MagicMock()
        js.get_init.return_value = True
        js.get_numaxes.return_value = 1
        js.get_axis.side_effect = Exception("pygame.error")
        self.mgr._active_gamepad = js
        self.mgr._active_settings = {"axis1": {"axis": 0, "invert": False, "min": 0.0, "max": 1.0}}
        self.assertEqual(self.mgr.read_inputs(), {})

    def test_stop_sets_event(self, mock_js_init):
        self.assertFalse(self.mgr._stop_event.is_set())
        self.mgr.stop()
        self.assertTrue(self.mgr._stop_event.is_set())

    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.joystick.get_count", return_value=2)
    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.joystick.Joystick")
    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.time.wait")
    def test_run_detects_new_gamepads(self, mock_wait, mock_joystick_cls, mock_get_count, mock_js_init):
        mock_js1 = MagicMock()
        mock_js1.get_init.return_value = False
        mock_js1.get_guid.return_value = "guid1"
        mock_js1.get_numaxes.return_value = 2

        mock_js2 = MagicMock()
        mock_js2.get_init.return_value = True
        mock_js2.get_guid.return_value = "guid2"
        mock_js2.get_numaxes.return_value = 2

        mock_joystick_cls.side_effect = [mock_js1, mock_js2]

        observer = MagicMock()
        self.mgr.add_observer(observer)

        # Stop after first iteration
        def stop_after_first(*args):
            self.mgr.stop()

        mock_wait.side_effect = stop_after_first

        self.mgr.run()

        observer.assert_called_once()
        gamepads = observer.call_args[0][0]
        self.assertIn("guid1", gamepads)
        self.assertIn("guid2", gamepads)

    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.joystick.get_count", return_value=1)
    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.joystick.Joystick")
    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.time.wait")
    def test_run_handles_pygame_error(self, mock_wait, mock_joystick_cls, mock_get_count, mock_js_init):
        mock_joystick_cls.side_effect = pygame.error("Joystick error")

        observer = MagicMock()
        self.mgr.add_observer(observer)

        # Set previous_guids to something different to force observer call
        self.mgr._previous_guids = {"some_old_guid"}

        def stop_after_first(*args):
            self.mgr.stop()

        mock_wait.side_effect = stop_after_first

        self.mgr.run()

        # Observer should be called with empty dict since pygame.error occurred
        observer.assert_called_once_with({})

    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.joystick.get_count", return_value=1)
    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.joystick.Joystick")
    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.time.wait")
    def test_run_rebinds_active_gamepad(self, mock_wait, mock_joystick_cls, mock_get_count, mock_js_init):
        mock_js = MagicMock()
        mock_js.get_init.return_value = True
        mock_js.get_guid.return_value = "guid1"
        mock_js.get_numaxes.return_value = 2
        mock_joystick_cls.return_value = mock_js

        # Set up initial state with active gamepad
        self.mgr._active_guid = "guid1"
        self.mgr._active_gamepad = None  # Force rebind
        self.mgr._active_settings = None
        self.mgr._settings["guid1"] = {"axis": 0}

        def stop_after_first(*args):
            self.mgr.stop()

        mock_wait.side_effect = stop_after_first

        self.mgr.run()

        self.assertEqual(self.mgr._active_gamepad, mock_js)
        self.assertEqual(self.mgr._active_settings, {"axis": 0})

    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.joystick.get_count", return_value=0)
    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.time.wait")
    def test_run_clears_active_when_gamepad_removed(self, mock_wait, mock_get_count, mock_js_init):
        # Set up initial state with active gamepad
        self.mgr._active_guid = "guid1"
        self.mgr._active_gamepad = MagicMock()
        self.mgr._active_settings = {"axis": 0}
        self.mgr._previous_guids = {"guid1"}

        def stop_after_first(*args):
            self.mgr.stop()

        mock_wait.side_effect = stop_after_first

        self.mgr.run()

        self.assertIsNone(self.mgr._active_gamepad)
        self.assertIsNone(self.mgr._active_settings)

    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.joystick.get_count", return_value=1)
    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.joystick.Joystick")
    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.time.wait")
    def test_run_no_observer_call_when_no_changes(self, mock_wait, mock_joystick_cls, mock_get_count, mock_js_init):
        mock_js = MagicMock()
        mock_js.get_init.return_value = True
        mock_js.get_guid.return_value = "guid1"
        mock_js.get_numaxes.return_value = 2
        mock_joystick_cls.return_value = mock_js

        # Set previous guids to match current
        self.mgr._previous_guids = {"guid1"}

        observer = MagicMock()
        self.mgr.add_observer(observer)

        iteration_count = 0

        def stop_after_second(*args):
            nonlocal iteration_count
            iteration_count += 1
            if iteration_count >= 2:
                self.mgr.stop()

        mock_wait.side_effect = stop_after_second

        self.mgr.run()

        # Observer should not be called since no changes occurred
        observer.assert_not_called()

    def _run_once_with_axis_counts(self, axis_counts: list[int]) -> dict:
        joysticks = []
        for index, axis_count in enumerate(axis_counts):
            joystick = MagicMock()
            joystick.get_guid.return_value = f"guid{index}"
            joystick.get_numaxes.return_value = axis_count
            joysticks.append(joystick)

        observer = MagicMock()
        self.mgr.add_observer(observer)
        self.mgr._previous_guids = {"force_observer_call"}

        with (
            patch(
                "v3xctrl_ui.core.controllers.input.GamepadController.pygame.joystick.get_count",
                return_value=len(joysticks),
            ),
            patch(
                "v3xctrl_ui.core.controllers.input.GamepadController.pygame.joystick.Joystick",
                side_effect=joysticks,
            ),
            patch(
                "v3xctrl_ui.core.controllers.input.GamepadController.pygame.time.wait",
                side_effect=lambda *args: self.mgr.stop(),
            ),
        ):
            self.mgr.run()

        observer.assert_called_once()
        return observer.call_args[0][0]

    def test_run_skips_device_without_axes(self, mock_js_init):
        self.assertEqual(self._run_once_with_axis_counts([0]), {})

    def test_run_skips_device_with_one_axis(self, mock_js_init):
        self.assertEqual(self._run_once_with_axis_counts([1]), {})

    def test_run_lists_device_with_two_axes(self, mock_js_init):
        self.assertEqual(list(self._run_once_with_axis_counts([2])), ["guid0"])

    def test_run_keeps_gamepad_next_to_skipped_device(self, mock_js_init):
        self.assertEqual(list(self._run_once_with_axis_counts([1, 4])), ["guid1"])

    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.joystick.get_count", return_value=1)
    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.joystick.Joystick")
    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.time.wait")
    def test_run_reports_skipped_device_once(self, mock_wait, mock_joystick_cls, mock_get_count, mock_js_init):
        joystick = MagicMock()
        joystick.get_guid.return_value = "keyboard"
        joystick.get_numaxes.return_value = 1
        mock_joystick_cls.return_value = joystick

        iteration_count = 0

        def stop_after_third(*args):
            nonlocal iteration_count
            iteration_count += 1
            if iteration_count >= 3:
                self.mgr.stop()

        mock_wait.side_effect = stop_after_third

        with self.assertLogs("v3xctrl_ui.core.controllers.input.GamepadController", level="DEBUG") as captured:
            self.mgr.run()

        skip_messages = [line for line in captured.output if "Skipping" in line]
        self.assertEqual(len(skip_messages), 1)

    def test_get_gamepad_returns_specific_gamepad(self, mock_js_init):
        mock_js = MagicMock()
        self.mgr._gamepads["guid1"] = mock_js
        self.assertEqual(self.mgr.get_gamepad("guid1"), mock_js)

    def test_get_calibration_returns_empty_for_missing_guid(self, mock_js_init):
        self.assertEqual(self.mgr.get_calibration("nonexistent"), {})

    def test_set_active_unlocked_no_gamepad(self, mock_js_init):
        self.mgr._set_active_unlocked("nonexistent")
        self.assertEqual(self.mgr._active_guid, "nonexistent")
        self.assertIsNone(self.mgr._active_gamepad)
        self.assertIsNone(self.mgr._active_settings)

    def test_set_active_unlocked_no_settings(self, mock_js_init):
        mock_js = MagicMock()
        mock_js.get_init.return_value = True
        self.mgr._gamepads["guid1"] = mock_js

        self.mgr._set_active_unlocked("guid1")
        self.assertEqual(self.mgr._active_guid, "guid1")
        self.assertIsNone(self.mgr._active_gamepad)
        self.assertIsNone(self.mgr._active_settings)

    def test_set_active_unlocked_initializes_gamepad(self, mock_js_init):
        mock_js = MagicMock()
        mock_js.get_init.return_value = False
        self.mgr._gamepads["guid1"] = mock_js
        self.mgr._settings["guid1"] = {"axis": 0}

        self.mgr._set_active_unlocked("guid1")

        self.assertEqual(self.mgr._active_gamepad, mock_js)
        self.assertEqual(self.mgr._active_settings, {"axis": 0})

    def test_read_inputs_gamepad_not_initialized(self, mock_js_init):
        js = MagicMock()
        js.get_init.return_value = False
        self.mgr._active_gamepad = js
        self.mgr._active_settings = {"axis": 0}

        self.assertIsNone(self.mgr.read_inputs())

    def test_read_inputs_axis_out_of_range(self, mock_js_init):
        js = MagicMock()
        js.get_init.return_value = True
        js.get_numaxes.return_value = 2

        self.mgr._active_gamepad = js
        self.mgr._active_settings = {"invalid_axis": {"axis": 5, "invert": False, "min": 0.0, "max": 1.0}}

        values = self.mgr.read_inputs()
        self.assertEqual(values, {})

    def test_read_inputs_no_axis_config(self, mock_js_init):
        js = MagicMock()
        js.get_init.return_value = True
        js.get_numaxes.return_value = 2

        self.mgr._active_gamepad = js
        self.mgr._active_settings = {"no_axis": {"invert": False, "min": 0.0, "max": 1.0}}

        values = self.mgr.read_inputs()
        self.assertEqual(values, {})

    @patch("v3xctrl_ui.core.controllers.input.GamepadController.clamp", side_effect=lambda v, a, b: v)
    def test_read_inputs_with_invert_no_center(self, mock_clamp, mock_js_init):
        js = MagicMock()
        js.get_init.return_value = True
        js.get_numaxes.return_value = 1
        js.get_axis.return_value = 0.3

        self.mgr._active_gamepad = js
        self.mgr._active_settings = {"throttle": {"axis": 0, "invert": True, "min": 0.0, "max": 1.0}}

        values = self.mgr.read_inputs()
        # Should use swapped min/max for inverted axis
        self.assertIn("throttle", values)

    def test_remap_centered_value_above_center(self, mock_js_init):
        # Test the else branch in _remap_centered
        result = self.mgr._remap_centered(7, (0, 5, 10), (-1, 0, 1))
        self.assertAlmostEqual(result, 0.4)

    def test_remap_centered_zero_span_above_center(self, mock_js_init):
        # Test zero span in upper range
        result = self.mgr._remap_centered(10, (0, 5, 5), (-1, 0, 1))
        self.assertEqual(result, 0)


if __name__ == "__main__":
    unittest.main()


@patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.joystick.init")
class TestCalibrationOwnership(unittest.TestCase):
    def setUp(self):
        self.controller = GamepadController()

    def test_editing_a_returned_calibration_does_not_change_the_controller(self, mock_js_init):
        self.controller.set_calibration("g1", {"steering": {"invert": False}})

        returned = self.controller.get_calibration("g1")
        returned["steering"]["invert"] = True

        self.assertFalse(self.controller.get_calibration("g1")["steering"]["invert"])

    def test_editing_the_stored_dict_after_set_does_not_change_the_controller(self, mock_js_init):
        settings = {"steering": {"invert": False}}
        self.controller.set_calibration("g1", settings)

        settings["steering"]["invert"] = True

        self.assertFalse(self.controller.get_calibration("g1")["steering"]["invert"])

    def test_get_calibrations_is_a_copy(self, mock_js_init):
        self.controller.set_calibration("g1", {"steering": {"invert": False}})

        self.controller.get_calibrations()["g1"]["steering"]["invert"] = True

        self.assertFalse(self.controller.get_calibration("g1")["steering"]["invert"])

    def test_set_calibration_for_the_active_gamepad_is_used_by_read_inputs(self, mock_js_init):
        fake_js = MagicMock()
        fake_js.get_init.return_value = True
        fake_js.get_numaxes.return_value = 2
        fake_js.get_axis.return_value = 0.5
        self.controller._gamepads["g1"] = fake_js
        axis = {"axis": 0, "min": -1.0, "max": 1.0, "center": 0.0, "invert": False, "deadband": 0}
        self.controller.set_calibration("g1", {"steering": dict(axis), "throttle": dict(axis)})
        self.controller.set_active("g1")

        before = self.controller.read_inputs(apply_deadband=False)
        self.controller.set_calibration("g1", {"steering": dict(axis, invert=True), "throttle": dict(axis)})
        after = self.controller.read_inputs(apply_deadband=False)

        self.assertIsNotNone(before)
        self.assertIsNotNone(after)
        self.assertAlmostEqual(after["steering"], -before["steering"])


class FakeJoystick:
    """Six-axis pad with Xbox layout: triggers on axes 2 (brake) and 5 (throttle), resting at -1."""

    def __init__(self, guid: str = "pad", instance_id: int = 0) -> None:
        self.guid = guid
        self.instance_id = instance_id
        self.axes = [0.0, 0.0, -1.0, 0.0, 0.0, -1.0]

    def get_instance_id(self) -> int:
        return self.instance_id

    def get_init(self) -> bool:
        return True

    def get_guid(self) -> str:
        return self.guid

    def get_numaxes(self) -> int:
        return len(self.axes)

    def get_axis(self, index: int) -> float:
        return self.axes[index]


TRIGGER_CALIBRATION = {
    "steering": {"axis": 0, "min": -1.0, "max": 1.0, "center": 0.0, "invert": False, "deadband": 0},
    "throttle": {"axis": 5, "min": -1.0, "max": 1.0, "invert": False, "deadband": 0},
    "brake": {"axis": 2, "min": -1.0, "max": 1.0, "invert": False, "deadband": 0},
}
BRAKE_AXIS = 2
THROTTLE_AXIS = 5


@patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.joystick.init")
class TestArmOnNeutral(unittest.TestCase):
    def setUp(self):
        self.controller = GamepadController()
        self.controller.set_calibration("pad", TRIGGER_CALIBRATION)

    def _activate(self, joystick: FakeJoystick) -> None:
        self.controller._gamepads = {joystick.guid: joystick}
        self.controller.set_active(joystick.guid)

    def test_brake_held_at_activation_reads_zero(self, mock_js_init):
        joystick = FakeJoystick()
        joystick.axes[BRAKE_AXIS] = 1.0
        self._activate(joystick)

        values = self.controller.read_drive_inputs()

        self.assertEqual(values["brake"], 0.0)
        self.assertEqual(values["throttle"], 0.0)

    def test_inputs_pass_through_after_release(self, mock_js_init):
        joystick = FakeJoystick()
        joystick.axes[BRAKE_AXIS] = 1.0
        self._activate(joystick)
        self.controller.read_drive_inputs()

        joystick.axes[BRAKE_AXIS] = -1.0
        self.controller.read_drive_inputs()
        joystick.axes[BRAKE_AXIS] = 1.0

        self.assertAlmostEqual(self.controller.read_drive_inputs()["brake"], 1.0)

    def test_gamepad_at_rest_is_armed_immediately(self, mock_js_init):
        joystick = FakeJoystick()
        self._activate(joystick)
        self.controller.read_drive_inputs()

        joystick.axes[THROTTLE_AXIS] = 1.0

        self.assertAlmostEqual(self.controller.read_drive_inputs()["throttle"], 1.0)

    def test_steering_passes_through_while_held(self, mock_js_init):
        joystick = FakeJoystick()
        joystick.axes[THROTTLE_AXIS] = 1.0
        joystick.axes[0] = 0.5
        self._activate(joystick)

        values = self.controller.read_drive_inputs()

        self.assertEqual(values["throttle"], 0.0)
        self.assertAlmostEqual(values["steering"], 0.5)

    def test_replugged_gamepad_must_return_to_rest_again(self, mock_js_init):
        first = FakeJoystick()
        self._activate(first)
        self.controller.read_drive_inputs()

        replugged = FakeJoystick()
        replugged.axes[BRAKE_AXIS] = 1.0
        self._activate(replugged)

        self.assertEqual(self.controller.read_drive_inputs()["brake"], 0.0)

    def test_recalibrating_armed_gamepad_keeps_it_armed(self, mock_js_init):
        joystick = FakeJoystick()
        self._activate(joystick)
        self.controller.read_drive_inputs()

        self.controller.set_calibration("pad", TRIGGER_CALIBRATION)
        joystick.axes[THROTTLE_AXIS] = 1.0

        self.assertAlmostEqual(self.controller.read_drive_inputs()["throttle"], 1.0)

    def test_read_inputs_is_unguarded_for_calibration_display(self, mock_js_init):
        joystick = FakeJoystick()
        joystick.axes[BRAKE_AXIS] = 1.0
        self._activate(joystick)

        self.assertAlmostEqual(self.controller.read_inputs(apply_deadband=False)["brake"], 1.0)

    def test_warns_once_while_held_and_reports_release(self, mock_js_init):
        joystick = FakeJoystick()
        joystick.axes[BRAKE_AXIS] = 1.0
        self._activate(joystick)
        logger_name = "v3xctrl_ui.core.controllers.input.GamepadController"

        with self.assertLogs(logger_name, level="INFO") as captured:
            for _ in range(3):
                self.controller.read_drive_inputs()
            joystick.axes[BRAKE_AXIS] = -1.0
            self.controller.read_drive_inputs()
            self.controller.read_drive_inputs()

        warnings = [line for line in captured.output if line.startswith("WARNING")]
        infos = [line for line in captured.output if line.startswith("INFO")]
        self.assertEqual(len(warnings), 1)
        self.assertEqual(len(infos), 1)

    def test_no_active_gamepad_returns_none(self, mock_js_init):
        self.assertIsNone(self.controller.read_drive_inputs())


@patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.joystick.init")
class TestDeviceRemoval(unittest.TestCase):
    def setUp(self):
        self.controller = GamepadController()
        self.controller.set_calibration("pad", TRIGGER_CALIBRATION)
        self.joystick = FakeJoystick(instance_id=4)
        self.controller._gamepads = {"pad": self.joystick}
        self.controller._previous_guids = {"pad"}
        self.controller.set_active("pad")

    def test_removing_active_gamepad_stops_its_input(self, mock_js_init):
        self.controller.handle_device_removed(4)

        self.assertIsNone(self.controller.read_inputs())
        self.assertIsNone(self.controller.read_drive_inputs())

    def test_removing_active_gamepad_keeps_it_as_the_preferred_guid(self, mock_js_init):
        self.controller.handle_device_removed(4)

        self.assertEqual(self.controller.get_active(), "pad")

    def test_removing_another_device_keeps_active_gamepad(self, mock_js_init):
        self.controller.handle_device_removed(9)

        self.assertIsNotNone(self.controller.read_inputs())

    def test_removal_without_active_gamepad_is_ignored(self, mock_js_init):
        controller = GamepadController()

        controller.handle_device_removed(4)

        self.assertIsNone(controller.read_inputs())

    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.joystick.get_count", return_value=1)
    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.joystick.Joystick")
    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.time.wait")
    def test_device_back_before_next_poll_is_rebound(self, mock_wait, mock_joystick_cls, mock_get_count, mock_js_init):
        reenumerated = FakeJoystick(instance_id=5)
        mock_joystick_cls.return_value = reenumerated
        mock_wait.side_effect = lambda *args: self.controller.stop()

        self.controller.handle_device_removed(4)
        self.controller.run()

        self.assertIs(self.controller._active_gamepad, reenumerated)

    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.joystick.get_count", return_value=1)
    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.joystick.Joystick")
    @patch("v3xctrl_ui.core.controllers.input.GamepadController.pygame.time.wait")
    def test_reenumerated_device_must_return_to_rest(self, mock_wait, mock_joystick_cls, mock_get_count, mock_js_init):
        self.controller.read_drive_inputs()
        reenumerated = FakeJoystick(instance_id=5)
        reenumerated.axes[BRAKE_AXIS] = 1.0
        mock_joystick_cls.return_value = reenumerated
        mock_wait.side_effect = lambda *args: self.controller.stop()

        self.controller.handle_device_removed(4)
        self.controller.run()

        self.assertEqual(self.controller.read_drive_inputs()["brake"], 0.0)
