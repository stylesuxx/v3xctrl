"""Tests for GpsTrackLogger."""

import itertools
import logging
import math
import xml.etree.ElementTree as ElementTree
from datetime import UTC, datetime

import pytest

import v3xctrl_telemetry.GpsTrackLogger as track_logger_module
from v3xctrl_helper.helper import EARTH_RADIUS_METERS
from v3xctrl_telemetry.dataclasses import GpsFix, GpsFixType, GpsTrackMode, GpsTrackSettings
from v3xctrl_telemetry.GpsTrackLogger import WEEK_MS, GpsTrackLogger

_GPX_NS = "{http://www.topografix.com/GPX/1/1}"
_METERS_PER_DEGREE = EARTH_RADIUS_METERS * math.pi / 180


class _Clock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now


class _Drive:
    """Feeds fixes at a fixed rate, moving north unless told otherwise.

    Doppler speed follows the distance moved, as it would on the vehicle.
    """

    STEP_MS = 250
    STEP_SECONDS = 0.25  # exact in binary, so arm/drop maths never lands a hair short

    def __init__(self, track_logger, clock, itow_ms=100_000_000):
        self.track_logger = track_logger
        self.clock = clock
        self.lat = 52.52
        self.itow_ms = itow_ms

    def feed(self, count, meters_per_fix=5.0, **overrides):
        for _ in range(count):
            self.lat += meters_per_fix / _METERS_PER_DEGREE
            self.itow_ms = (self.itow_ms + self.STEP_MS) % WEEK_MS
            fields = {
                "lat": self.lat,
                "lng": 13.405,
                "ground_speed": meters_per_fix / self.STEP_SECONDS,
                "fix_type": GpsFixType.FIX_3D,
                "satellites": 9,
                "fix_ok": True,
                "position_valid": True,
                "itow_ms": self.itow_ms,
            }
            fields.update(overrides)
            self.clock.now += self.STEP_SECONDS
            self.track_logger.add_fix(GpsFix(**fields))

    def bad(self, count):
        self.feed(count, meters_per_fix=0.0, fix_type=GpsFixType.NO_FIX)


def _tracks(directory):
    return sorted(directory.glob("*.gpx"))


def _segment_sizes(path):
    root = ElementTree.parse(path).getroot()
    return [len(segment) for segment in root.findall(f"{_GPX_NS}trk/{_GPX_NS}trkseg")]


def _point_times(path):
    root = ElementTree.parse(path).getroot()
    return [
        datetime.fromisoformat(element.text)
        for element in root.iterfind(f"{_GPX_NS}trk/{_GPX_NS}trkseg/{_GPX_NS}trkpt/{_GPX_NS}time")
    ]


def _gaps_seconds(path):
    times = _point_times(path)
    return [(later - earlier).total_seconds() for earlier, later in itertools.pairwise(times)]


@pytest.fixture()
def clock(monkeypatch):
    fake = _Clock()
    monkeypatch.setattr(track_logger_module, "time", fake)
    return fake


def _make(tmp_path, clock, mode=GpsTrackMode.ALWAYS, itow_ms=100_000_000, **overrides):
    fields = {"mode": mode, "directory": tmp_path, "interval": 1.0, "min_distance": 1.0}
    fields.update(overrides)
    track_logger = GpsTrackLogger(GpsTrackSettings(**fields))
    return track_logger, _Drive(track_logger, clock, itow_ms)


class TestGate:
    @pytest.mark.parametrize(
        "overrides",
        [
            {"fix_type": GpsFixType.NO_FIX},
            {"fix_type": GpsFixType.FIX_2D},
            {"fix_ok": False},
            {"position_valid": False},
            {"horizontal_accuracy": 25.0},
        ],
    )
    def test_bad_fix_never_produces_a_point(self, tmp_path, clock, overrides):
        track_logger, drive = _make(tmp_path, clock)

        drive.feed(20, **overrides)
        track_logger.close()

        assert _tracks(tmp_path) == []

    def test_few_satellites_are_still_logged(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock)

        drive.feed(5, satellites=3)
        track_logger.close()

        assert _segment_sizes(_tracks(tmp_path)[0]) == [1]

    def test_accuracy_limit_is_inclusive(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock, max_horizontal_accuracy=20.0)

        drive.feed(5, horizontal_accuracy=20.0)
        track_logger.close()

        assert _segment_sizes(_tracks(tmp_path)[0]) == [1]

    def test_zero_accuracy_limit_logs_every_fix(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock, max_horizontal_accuracy=0.0)

        drive.feed(5, horizontal_accuracy=500.0)
        track_logger.close()

        assert _segment_sizes(_tracks(tmp_path)[0]) == [1]


class TestHysteresis:
    def test_arms_after_one_second_of_good_fix(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock)

        drive.feed(5)
        track_logger.close()

        assert _segment_sizes(_tracks(tmp_path)[0]) == [1]

    def test_a_bad_fix_resets_the_arming_count(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock)

        drive.feed(4)
        drive.bad(1)
        drive.feed(4)
        track_logger.close()

        assert _tracks(tmp_path) == []

    def test_short_dropout_does_not_break_the_segment(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock)

        drive.feed(5)
        drive.bad(2)
        drive.feed(8)
        track_logger.close()

        assert _segment_sizes(_tracks(tmp_path)[0]) == [3]

    def test_sustained_dropout_starts_a_new_segment(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock)

        drive.feed(5)
        drive.bad(3)
        drive.feed(5)
        track_logger.close()

        assert _segment_sizes(_tracks(tmp_path)[0]) == [1, 1]

    def test_new_segment_starts_with_a_point_even_when_standing(self, tmp_path, clock):
        """Without this the new segment would wait for the vehicle to move."""
        track_logger, drive = _make(tmp_path, clock)

        drive.feed(5)
        drive.bad(3)
        drive.feed(5, meters_per_fix=0.0)
        track_logger.close()

        assert _segment_sizes(_tracks(tmp_path)[0]) == [1, 1]

    def test_rearming_needs_the_full_second_again(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock)

        drive.feed(5)
        drive.bad(3)
        drive.feed(4)
        track_logger.close()

        assert _segment_sizes(_tracks(tmp_path)[0]) == [1]


class TestDecimation:
    def test_defaults_log_every_fix_even_when_standing(self, tmp_path, clock):
        track_logger = GpsTrackLogger(GpsTrackSettings(mode=GpsTrackMode.ALWAYS, directory=tmp_path))
        drive = _Drive(track_logger, clock)

        drive.feed(5)
        drive.feed(40, meters_per_fix=0.0)
        track_logger.close()

        assert _segment_sizes(_tracks(tmp_path)[0]) == [1 + 40]

    def test_points_are_limited_to_the_interval(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock)

        drive.feed(5)
        drive.feed(20)
        track_logger.close()

        assert _segment_sizes(_tracks(tmp_path)[0]) == [6]

    def test_min_distance_holds_back_a_standing_vehicle(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock)

        drive.feed(5)
        drive.feed(40, meters_per_fix=0.0)
        track_logger.close()

        assert _segment_sizes(_tracks(tmp_path)[0]) == [1]

    def test_standing_vehicle_is_logged_without_min_distance(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock, min_distance=0.0)

        drive.feed(5)
        drive.feed(40, meters_per_fix=0.0)
        track_logger.close()

        # 40 fixes over 10 s, a point every 1 s interval
        assert _segment_sizes(_tracks(tmp_path)[0]) == [1 + 10]

    def test_low_doppler_speed_does_not_hold_back_movement(self, tmp_path, clock):
        """Creeping below 1 km/h is real movement, not a parked vehicle."""
        track_logger, drive = _make(tmp_path, clock)

        drive.feed(5)
        drive.feed(40, meters_per_fix=2.0, ground_speed=0.1)
        track_logger.close()

        assert _segment_sizes(_tracks(tmp_path)[0]) == [1 + 10]

    def test_crawler_at_two_kmh_is_still_logged(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock, interval=0.25, min_distance=0.5)
        crawl = 0.55 * _Drive.STEP_SECONDS  # 0.55 m/s

        drive.feed(5)
        drive.feed(40, meters_per_fix=crawl)
        track_logger.close()

        # 40 fixes over 10 s, a point every 0.5 m crawled
        assert _segment_sizes(_tracks(tmp_path)[0]) == [1 + 10]

    def test_every_fix_is_a_point_when_the_interval_matches_the_rate(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock, interval=0.25, min_distance=0.5)

        drive.feed(5)
        drive.feed(20)
        track_logger.close()

        assert _segment_sizes(_tracks(tmp_path)[0]) == [21]


class TestGpsTime:
    def test_spacing_follows_gps_time_not_the_poll_jitter(self, tmp_path, clock):
        """Drive 1 showed 1.0 s turning into 1.2 s whenever a poll came in a hair early."""
        track_logger, drive = _make(tmp_path, clock)
        drive.feed(5)

        for index in range(20):
            drive.feed(1)
            clock.now += -0.01 if index % 2 else 0.01

        track_logger.close()

        assert _gaps_seconds(_tracks(tmp_path)[0]) == [1.0] * 5

    def test_point_times_are_exact_gps_spacing(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock, interval=0.25)

        drive.feed(5)
        drive.feed(3)
        track_logger.close()

        assert _gaps_seconds(_tracks(tmp_path)[0]) == [0.25, 0.25, 0.25]

    def test_week_rollover_keeps_time_moving_forward(self, tmp_path, clock):
        start = WEEK_MS - 5 * _Drive.STEP_MS - 500
        track_logger, drive = _make(tmp_path, clock, itow_ms=start)

        drive.feed(5)
        drive.feed(8)
        track_logger.close()

        assert _gaps_seconds(_tracks(tmp_path)[0]) == [1.0, 1.0]

    def test_each_file_takes_its_own_clock_reading(self, tmp_path, clock, monkeypatch):
        readings = iter([datetime(2026, 12, 6, 10, 0, tzinfo=UTC), datetime(2026, 12, 6, 11, 0, tzinfo=UTC)])

        class _SteppedDatetime(datetime):
            @classmethod
            def now(cls, tz=None):
                return next(readings)

        monkeypatch.setattr(track_logger_module, "datetime", _SteppedDatetime)
        track_logger, drive = _make(tmp_path, clock, GpsTrackMode.WITH_RECORDING)

        track_logger.set_recording(True)
        drive.feed(5)
        track_logger.set_recording(False)
        track_logger.set_recording(True)
        drive.feed(4)
        track_logger.close()

        # file names within one second sort "-1.gpx" before ".gpx", so compare without order
        assert sorted(_point_times(track) for track in _tracks(tmp_path)) == [
            [datetime(2026, 12, 6, 10, 0, tzinfo=UTC)],
            [datetime(2026, 12, 6, 11, 0, tzinfo=UTC)],
        ]


class TestDisarmLog:
    def test_names_every_reason_of_the_streak(self, tmp_path, clock, caplog):
        _, drive = _make(tmp_path, clock)
        drive.feed(5)

        with caplog.at_level(logging.INFO, logger="v3xctrl_telemetry.GpsTrackLogger"):
            drive.feed(1, meters_per_fix=0.0, fix_ok=False)
            drive.feed(2, meters_per_fix=0.0, fix_type=GpsFixType.FIX_2D)

        [message] = [record.getMessage() for record in caplog.records if "disarmed" in record.getMessage()]
        assert "no 3D fix, outside receiver masks" in message
        assert "position invalid" not in message

    def test_a_good_fix_forgets_the_reasons(self, tmp_path, clock, caplog):
        _, drive = _make(tmp_path, clock)
        drive.feed(5)

        with caplog.at_level(logging.INFO, logger="v3xctrl_telemetry.GpsTrackLogger"):
            drive.feed(1, meters_per_fix=0.0, position_valid=False)
            drive.feed(1)
            drive.bad(3)

        [message] = [record.getMessage() for record in caplog.records if "disarmed" in record.getMessage()]
        assert "position invalid" not in message


class TestModes:
    def test_off_writes_nothing(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock, GpsTrackMode.OFF)

        drive.feed(20)
        track_logger.close()

        assert _tracks(tmp_path) == []

    def test_always_ignores_the_recording_flag(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock)

        drive.feed(5)
        track_logger.set_recording(True)
        track_logger.set_recording(False)
        drive.feed(4)
        track_logger.close()

        assert len(_tracks(tmp_path)) == 1
        assert _segment_sizes(_tracks(tmp_path)[0]) == [2]

    def test_with_recording_waits_for_the_flag(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock, GpsTrackMode.WITH_RECORDING)

        drive.feed(20)
        track_logger.close()

        assert _tracks(tmp_path) == []

    def test_with_recording_is_armed_before_the_flag_arrives(self, tmp_path, clock):
        """A settled fix should not cost another second of track once recording starts."""
        track_logger, drive = _make(tmp_path, clock, GpsTrackMode.WITH_RECORDING)

        drive.feed(10)
        track_logger.set_recording(True)
        drive.feed(1)
        track_logger.close()

        assert _segment_sizes(_tracks(tmp_path)[0]) == [1]

    def test_with_recording_dropout_while_idle_needs_rearming(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock, GpsTrackMode.WITH_RECORDING)

        drive.feed(5)
        drive.bad(3)
        track_logger.set_recording(True)
        drive.feed(4)
        track_logger.close()

        assert _tracks(tmp_path) == []

    def test_with_recording_closes_the_file_when_recording_stops(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock, GpsTrackMode.WITH_RECORDING)

        track_logger.set_recording(True)
        drive.feed(5)
        track_logger.set_recording(False)

        assert _segment_sizes(_tracks(tmp_path)[0]) == [1]

    def test_with_recording_gives_one_file_per_recording(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock, GpsTrackMode.WITH_RECORDING)

        track_logger.set_recording(True)
        drive.feed(5)
        track_logger.set_recording(False)
        track_logger.set_recording(True)
        drive.feed(1)
        track_logger.close()

        tracks = _tracks(tmp_path)
        assert len(tracks) == 2
        assert [_segment_sizes(track) for track in tracks] == [[1], [1]]

    def test_repeated_recording_flag_is_a_noop(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock, GpsTrackMode.WITH_RECORDING)

        track_logger.set_recording(True)
        drive.feed(5)
        track_logger.set_recording(True)
        drive.feed(4)
        track_logger.close()

        assert _segment_sizes(_tracks(tmp_path)[0]) == [2]


class TestClose:
    def test_fix_after_close_creates_no_second_file(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock)

        drive.feed(5)
        track_logger.close()
        drive.feed(10)

        assert len(_tracks(tmp_path)) == 1
        assert _segment_sizes(_tracks(tmp_path)[0]) == [1]

    def test_close_twice_is_safe(self, tmp_path, clock):
        track_logger, drive = _make(tmp_path, clock)

        drive.feed(5)
        track_logger.close()
        track_logger.close()

        assert _segment_sizes(_tracks(tmp_path)[0]) == [1]

    def test_close_without_any_fix_leaves_no_file(self, tmp_path, clock):
        track_logger, _ = _make(tmp_path, clock)

        track_logger.close()

        assert _tracks(tmp_path) == []
