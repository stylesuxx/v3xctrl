package com.v3xctrl.viewer.control

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.roundToInt
import kotlin.math.roundToLong
import kotlin.math.sin

/**
 * Every value the OSD displays, for one moment of a simulated session.
 * Signal values use the raw encodings the streamer sends.
 */
data class SimulatedTelemetry(
    val isVideoBlank: Boolean,
    val isControlTimedOut: Boolean,
    val fps: Int,
    val isUdpOverrun: Boolean,
    val isRecording: Boolean,
    val latencyMs: Long,
    val batteryVoltage: Int,
    val batteryAvgVoltage: Int,
    val batteryPercent: Int,
    val batteryCurrent: Int,
    val batteryWarning: Boolean,
    val signalRsrp: Int,
    val signalRsrq: Int,
    val signalBand: String,
    val signalCellId: Int,
    val gpsFixType: GpsFixType,
    val gpsSpeedKmh: Double,
    val gpsSatellites: Int,
    val gpsLatitude: Double,
    val gpsLongitude: Double
)

/**
 * A looping scenario that walks every OSD element through its states, so a
 * UI change can be checked without a relay, streamer or car.
 *
 * Timeline per loop, in seconds:
 * - GPS: 0-8 no fix, 8-13 2D, 13-44 3D and moving, 44-48 GNSS+DR, 48-52 dead reckoning, 52-60 3D
 * - latency: 15-25 acceptable, 25-32 poor, good otherwise
 * - recording: 20-40
 * - frame drops: one second out of every twelve, starting at second 6
 * - control signal lost: 54-56, video signal lost: 56-58
 * - battery drains from 100 % to 0 % over the loop, signal sweeps strong to weak and back
 */
object SimulationScenario {
    const val LOOP_MS = 60_000L

    private const val CELL_COUNT = 3
    private const val CELL_EMPTY_MILLIVOLTS = 3300
    private const val CELL_MILLIVOLTS_PER_PERCENT = 9
    private const val BATTERY_WARNING_PERCENT = 10

    private const val RSRP_STRONG_DBM = -75
    private const val RSRP_WEAK_DBM = -125
    private const val RSRQ_STRONG_DB = -4
    private const val RSRQ_WEAK_DB = -20

    private const val HOME_LATITUDE = 47.0707
    private const val HOME_LONGITUDE = 15.4395
    private const val ROUTE_RADIUS_DEGREES = 0.002
    private const val MAX_SPEED_KMH = 60.0

    fun valuesAt(elapsedMs: Long): SimulatedTelemetry {
        val loopMs = Math.floorMod(elapsedMs, LOOP_MS)
        val second = loopMs / 1000.0
        val progress = loopMs.toDouble() / LOOP_MS

        val batteryPercent = (100 * (1 - progress)).roundToInt()
        val cellMillivolts = CELL_EMPTY_MILLIVOLTS + batteryPercent * CELL_MILLIVOLTS_PER_PERCENT

        val isUdpOverrun = (second % 12.0) in 6.0..<7.0
        val gpsFixType = gpsFixTypeAt(second)
        val isMoving = gpsFixType == GpsFixType.FIX_3D && second in 13.0..<44.0
        val routeAngle = 2 * PI * progress

        val isFirstHalf = progress < 0.5

        return SimulatedTelemetry(
            isVideoBlank = second in 56.0..<58.0,
            isControlTimedOut = second in 54.0..<56.0,
            fps = if (isUdpOverrun) 18 else 30,
            isUdpOverrun = isUdpOverrun,
            isRecording = second in 20.0..<40.0,
            latencyMs = latencyAt(second),
            batteryVoltage = cellMillivolts * CELL_COUNT,
            batteryAvgVoltage = cellMillivolts,
            batteryPercent = batteryPercent,
            batteryCurrent = (1200 + 800 * sin(2 * PI * second / 10)).roundToInt(),
            batteryWarning = batteryPercent <= BATTERY_WARNING_PERCENT,
            signalRsrp = sweep(RSRP_STRONG_DBM, RSRP_WEAK_DBM, progress) + 140,
            signalRsrq = 2 * sweep(RSRQ_STRONG_DB, RSRQ_WEAK_DB, progress) + 40,
            signalBand = if (isFirstHalf) "3" else "20",
            signalCellId = if (isFirstHalf) 1001 else 2002,
            gpsFixType = gpsFixType,
            gpsSpeedKmh = if (isMoving) MAX_SPEED_KMH * sin(PI * (second - 13) / 31) else 0.0,
            gpsSatellites = satellitesFor(gpsFixType),
            gpsLatitude = HOME_LATITUDE + ROUTE_RADIUS_DEGREES * sin(routeAngle),
            gpsLongitude = HOME_LONGITUDE + ROUTE_RADIUS_DEGREES * (1 - cos(routeAngle))
        )
    }

    private fun gpsFixTypeAt(second: Double): GpsFixType = when {
        second < 8 -> GpsFixType.NO_FIX
        second < 13 -> GpsFixType.FIX_2D
        second < 44 -> GpsFixType.FIX_3D
        second < 48 -> GpsFixType.GNSS_DEAD_RECKONING
        second < 52 -> GpsFixType.DEAD_RECKONING
        else -> GpsFixType.FIX_3D
    }

    private fun satellitesFor(fixType: GpsFixType): Int = when (fixType) {
        GpsFixType.NO_HARDWARE -> 0
        GpsFixType.NO_FIX -> 2
        GpsFixType.DEAD_RECKONING -> 3
        GpsFixType.FIX_2D -> 5
        GpsFixType.FIX_3D, GpsFixType.GNSS_DEAD_RECKONING -> 11
    }

    private fun latencyAt(second: Double): Long {
        val jitter = 5 * sin(2 * PI * second / 3)
        val base = when {
            second in 15.0..<25.0 -> 60.0
            second in 25.0..<32.0 -> 110.0
            else -> 28.0
        }
        return (base + jitter).roundToLong()
    }

    /** Goes from [start] to [end] over the first half of the loop and back over the second. */
    private fun sweep(start: Int, end: Int, progress: Double): Int {
        val towardsEnd = 1 - abs(2 * progress - 1)
        return (start + (end - start) * towardsEnd).roundToInt()
    }
}

fun ViewerState.applySimulation(telemetry: SimulatedTelemetry) {
    isControlConnected = true
    isVideoRunning = !telemetry.isVideoBlank
    isControlTimedOut = telemetry.isControlTimedOut
    isUdpOverrun = telemetry.isUdpOverrun
    isRecording = telemetry.isRecording
    latencyMs = telemetry.latencyMs
    latencyStatus = latencyStatusFor(telemetry.latencyMs)
    batteryVoltage = telemetry.batteryVoltage
    batteryAvgVoltage = telemetry.batteryAvgVoltage
    batteryPercent = telemetry.batteryPercent
    batteryCurrent = telemetry.batteryCurrent
    batteryWarning = telemetry.batteryWarning
    signalRsrp = telemetry.signalRsrp
    signalRsrq = telemetry.signalRsrq
    signalBand = telemetry.signalBand
    signalCellId = telemetry.signalCellId
    gpsFixType = telemetry.gpsFixType
    gpsSpeedKmh = telemetry.gpsSpeedKmh
    gpsSatellites = telemetry.gpsSatellites
    gpsLatitude = telemetry.gpsLatitude
    gpsLongitude = telemetry.gpsLongitude
}
