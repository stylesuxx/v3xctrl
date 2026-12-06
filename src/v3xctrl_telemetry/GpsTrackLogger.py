import logging
import threading
import time
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from v3xctrl_helper import haversine_meters
from v3xctrl_telemetry.dataclasses import GpsFix, GpsFixType, GpsTrackMode, GpsTrackSettings
from v3xctrl_telemetry.GpxWriter import GpxWriter

logger = logging.getLogger(__name__)

WEEK_MS = 7 * 24 * 60 * 60 * 1000  # iTOW starts over every Sunday


class FixRejection(StrEnum):
    NO_3D_FIX = "no 3D fix"
    OUTSIDE_RECEIVER_MASKS = "outside receiver masks"
    POSITION_INVALID = "position invalid"
    TOO_FEW_SATELLITES = "too few satellites"


class GpsTrackLogger:
    """Decides which fixes are good enough to become track points.

    Point spacing and timestamps run on the receiver's iTOW, which is exact where the moment a
    fix is polled jitters by up to one GPS period. Arming and dropping run on the monotonic clock
    instead, since they also time bad fixes, whose iTOW may not be trustworthy yet.

    Called from three threads - GPS collector, gst collector and the shutdown path - so every
    public method takes the same lock.
    """

    ARM_SECONDS = 1.0  # settled fix needed first, keeps the cold-start wander out
    DROP_SECONDS = 0.5  # a single bad fix must not tear the track
    HEARTBEAT_MS = 15_000  # a parked vehicle still shows up in the timeline
    PARKED_SPEED = 0.3  # m/s, below a crawler at 2 km/h (0.55 m/s)

    def __init__(self, settings: GpsTrackSettings) -> None:
        self._settings = settings
        self._interval_ms = round(settings.interval * 1000)

        self._lock = threading.Lock()
        self._writer: GpxWriter | None = None
        self._recording = False
        self._closed = False

        self._armed = False
        self._good_since: float | None = None
        self._bad_since: float | None = None
        self._bad_reasons: set[FixRejection] = set()
        self._last_point: GpsFix | None = None
        self._anchor_time: datetime | None = None
        self._anchor_itow = 0

    def set_recording(self, recording: bool) -> None:
        with self._lock:
            if recording == self._recording:
                return

            self._recording = recording
            if not recording and self._settings.mode is GpsTrackMode.WITH_RECORDING:
                self._close_writer()

    def add_fix(self, fix: GpsFix) -> None:
        with self._lock:
            if self._closed:
                return

            now = time.monotonic()
            rejections = self._rejections(fix)
            if rejections:
                self._good_since = None
                if self._bad_since is None:
                    self._bad_since = now

                self._bad_reasons.update(rejections)
                if self._armed and now - self._bad_since >= self.DROP_SECONDS:
                    self._armed = False
                    logger.info(
                        "GPS track: disarmed after %.1fs of bad fix (%s) - %d satellites, pDOP %.1f, hAcc %.1fm",
                        now - self._bad_since,
                        ", ".join(reason for reason in FixRejection if reason in self._bad_reasons),
                        fix.satellites,
                        fix.pdop,
                        fix.horizontal_accuracy,
                    )
                    if self._writer is not None:
                        self._writer.break_segment()

                return

            self._bad_since = None
            self._bad_reasons.clear()
            if self._good_since is None:
                self._good_since = now

            if not self._armed and now - self._good_since >= self.ARM_SECONDS:
                self._armed = True
                self._last_point = None
                logger.info("GPS track: armed (%d satellites)", fix.satellites)

            if not self._armed or not self._is_active() or not self._is_due(fix):
                return

            if self._writer is None:
                self._writer = GpxWriter(self._settings.directory)

            self._writer.add_point(fix, self._timestamp(fix))
            self._last_point = fix

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._close_writer()

    def _rejections(self, fix: GpsFix) -> list[FixRejection]:
        failed = {
            FixRejection.NO_3D_FIX: fix.fix_type < GpsFixType.FIX_3D,
            FixRejection.OUTSIDE_RECEIVER_MASKS: not fix.fix_ok,
            FixRejection.POSITION_INVALID: not fix.position_valid,
            FixRejection.TOO_FEW_SATELLITES: fix.satellites < self._settings.min_satellites,
        }

        return [reason for reason, is_failed in failed.items() if is_failed]

    def _is_active(self) -> bool:
        match self._settings.mode:
            case GpsTrackMode.OFF:
                return False
            case GpsTrackMode.ALWAYS:
                return True
            case GpsTrackMode.WITH_RECORDING:
                return self._recording

    def _is_due(self, fix: GpsFix) -> bool:
        last = self._last_point
        if last is None:
            return True

        elapsed_ms = (fix.itow_ms - last.itow_ms) % WEEK_MS
        if elapsed_ms < self._interval_ms:
            return False

        if elapsed_ms >= self.HEARTBEAT_MS:
            return True

        # Doppler speed rather than distance, since a parked fix wanders by metres
        if fix.ground_speed < self.PARKED_SPEED:
            return False

        return haversine_meters(last.lat, last.lng, fix.lat, fix.lng) >= self._settings.min_distance

    def _timestamp(self, fix: GpsFix) -> datetime:
        # one Pi clock reading per file keeps the GPX on the same clock as the .ts beside it
        if self._anchor_time is None:
            self._anchor_time = datetime.now(UTC)
            self._anchor_itow = fix.itow_ms

        return self._anchor_time + timedelta(milliseconds=(fix.itow_ms - self._anchor_itow) % WEEK_MS)

    def _close_writer(self) -> None:
        if self._writer is None:
            return

        self._writer.close()
        self._writer = None
        self._last_point = None
        self._anchor_time = None
