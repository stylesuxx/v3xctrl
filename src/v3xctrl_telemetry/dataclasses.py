"""Telemetry dataclasses with serialization support."""

from dataclasses import dataclass, field
from enum import IntEnum, StrEnum
from pathlib import Path


class GpsProtocol(StrEnum):
    UBLOX = "ublox"
    NMEA = "nmea"
    MODEM = "modem"


class GpsTrackMode(StrEnum):
    OFF = "off"
    ALWAYS = "always"
    WITH_RECORDING = "withRecording"


class GpsFixType(IntEnum):
    """UBX-NAV-PVT fix type values, extended with NO_HARDWARE for when GPS is absent."""

    NO_HARDWARE = -1
    NO_FIX = 0
    DEAD_RECKONING = 1
    FIX_2D = 2
    FIX_3D = 3
    GNSS_DEAD_RECKONING = 4


@dataclass
class GstFlags:
    recording: bool = False
    udp_overrun: bool = False

    def to_byte(self) -> int:
        """Pack flags into a single byte."""
        byte = 0
        if self.recording:
            byte |= 1 << 0
        if self.udp_overrun:
            byte |= 1 << 1
        return byte

    def __int__(self) -> int:
        return self.to_byte()

    @classmethod
    def from_byte(cls, byte: int) -> "GstFlags":
        """Parse flags from byte value."""
        return cls(recording=bool(byte & (1 << 0)), udp_overrun=bool(byte & (1 << 1)))


@dataclass
class ServiceFlags:
    video: bool = False
    reverse_shell: bool = False
    debug: bool = False

    def to_byte(self) -> int:
        """Pack flags into a single byte."""
        byte = 0
        if self.video:
            byte |= 1 << 0
        if self.reverse_shell:
            byte |= 1 << 1
        if self.debug:
            byte |= 1 << 2
        return byte

    def __int__(self) -> int:
        return self.to_byte()

    @classmethod
    def from_byte(cls, byte: int) -> "ServiceFlags":
        """Parse flags from byte value."""
        return cls(video=bool(byte & (1 << 0)), reverse_shell=bool(byte & (1 << 1)), debug=bool(byte & (1 << 2)))


@dataclass
class ThrottleFlags:
    undervolt: bool = False
    freq_capped: bool = False
    throttled: bool = False
    soft_temp_limit: bool = False

    def to_nibble(self) -> int:
        """Pack flags into a 4-bit nibble."""
        nibble = 0
        if self.undervolt:
            nibble |= 1 << 0
        if self.freq_capped:
            nibble |= 1 << 1
        if self.throttled:
            nibble |= 1 << 2
        if self.soft_temp_limit:
            nibble |= 1 << 3
        return nibble

    @classmethod
    def from_nibble(cls, nibble: int) -> "ThrottleFlags":
        """Parse flags from 4-bit nibble."""
        return cls(
            undervolt=bool(nibble & (1 << 0)),
            freq_capped=bool(nibble & (1 << 1)),
            throttled=bool(nibble & (1 << 2)),
            soft_temp_limit=bool(nibble & (1 << 3)),
        )


@dataclass
class VideoCoreFlags:
    current: ThrottleFlags = field(default_factory=ThrottleFlags)
    history: ThrottleFlags = field(default_factory=ThrottleFlags)

    def to_byte(self) -> int:
        """Pack flags into a single byte (lower nibble=current, upper=history)."""
        return (self.current.to_nibble() & 0x0F) | ((self.history.to_nibble() & 0x0F) << 4)

    def __int__(self) -> int:
        return self.to_byte()

    @classmethod
    def from_byte(cls, byte: int) -> "VideoCoreFlags":
        """Parse flags from byte value."""
        return cls(
            current=ThrottleFlags.from_nibble(byte & 0x0F), history=ThrottleFlags.from_nibble((byte >> 4) & 0x0F)
        )


# Telemetry payload dataclasses


@dataclass
class SignalInfo:
    """Signal quality information."""

    rsrq: int = -1
    rsrp: int = -1


@dataclass
class CellInfo:
    """Cell tower information."""

    id: str = "?"
    band: str = "?"


@dataclass
class ModemState:
    """Combined modem signal + cell state, produced by one AT session."""

    signal: SignalInfo = field(default_factory=SignalInfo)
    cell: CellInfo = field(default_factory=CellInfo)


@dataclass
class LocationInfo:
    """GPS location information."""

    lat: float = 0.0
    lng: float = 0.0
    fix_type: GpsFixType = GpsFixType.NO_HARDWARE
    speed: float = 0.0  # km/h
    satellites: int = 0


@dataclass
class GpsFix:
    """Everything NAV-PVT tells us about a single fix.

    Deliberately not part of `TelemetryPayload`: this never leaves the Pi, so the wire
    format and the viewers parsing it stay untouched.
    """

    lat: float = 0.0
    lng: float = 0.0
    altitude: float = 0.0  # m above mean sea level
    ground_speed: float = 0.0  # m/s
    heading: float = 0.0  # degrees
    fix_type: GpsFixType = GpsFixType.NO_HARDWARE
    satellites: int = 0
    horizontal_accuracy: float = 0.0  # m
    pdop: float = 0.0
    fix_ok: bool = False  # receiver considers the fix within its configured masks
    position_valid: bool = False  # receiver did not flag lat/lon/height as invalid
    itow_ms: int = 0  # GPS time of week when the fix was taken, rolls over every Sunday


@dataclass
class BatteryInfo:
    """Battery telemetry information."""

    vol: int = 0
    avg: int = 0
    pct: int = 0
    wrn: bool = False
    cur: int = 0  # current in mA


@dataclass
class TelemetryRates:
    """Poll rate in Hz for each telemetry source the collectors drive.

    GPS is absent on purpose: its cadence comes from the rate the module itself is
    programmed with.
    """

    battery: float = 10.0
    gst: float = 10.0
    videocore: float = 1.0
    services: float = 0.2
    modem: float = 1.0


@dataclass
class GpsTrackSettings:
    """GPX track logging, as configured under `telemetry.gps.track`."""

    mode: GpsTrackMode = GpsTrackMode.OFF
    directory: Path = Path("/data/recordings")
    max_horizontal_accuracy: float = 20.0  # m, 0 logs every fix
    interval: float = 1.0  # s
    min_distance: float = 1.0  # m


@dataclass
class TelemetryPayload:
    """Complete telemetry payload."""

    sig: SignalInfo
    cell: CellInfo
    loc: LocationInfo
    bat: BatteryInfo
    svc: int = 0
    vc: int = 0
    gst: int = 0
