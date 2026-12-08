package com.v3xctrl.viewer.control

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ViewerStateGpsTest {

  private fun telemetry(loc: Map<String, Any>): Map<String, Any> = mapOf("loc" to loc)

  @Test
  fun `fromValue maps the UBX fix types`() {
    assertEquals(GpsFixType.NO_HARDWARE, GpsFixType.fromValue(-1))
    assertEquals(GpsFixType.NO_FIX, GpsFixType.fromValue(0))
    assertEquals(GpsFixType.DEAD_RECKONING, GpsFixType.fromValue(1))
    assertEquals(GpsFixType.FIX_2D, GpsFixType.fromValue(2))
    assertEquals(GpsFixType.FIX_3D, GpsFixType.fromValue(3))
    assertEquals(GpsFixType.GNSS_DEAD_RECKONING, GpsFixType.fromValue(4))
  }

  @Test
  fun `fromValue falls back to no hardware for an unknown value`() {
    assertEquals(GpsFixType.NO_HARDWARE, GpsFixType.fromValue(9))
  }

  @Test
  fun `hasPosition holds from dead reckoning upwards`() {
    assertFalse(GpsFixType.NO_HARDWARE.hasPosition)
    assertFalse(GpsFixType.NO_FIX.hasPosition)
    assertTrue(GpsFixType.DEAD_RECKONING.hasPosition)
    assertTrue(GpsFixType.FIX_2D.hasPosition)
    assertTrue(GpsFixType.FIX_3D.hasPosition)
    assertTrue(GpsFixType.GNSS_DEAD_RECKONING.hasPosition)
  }

  @Test
  fun `updateFromTelemetry reads the loc section`() {
    val state = ViewerState()

    state.updateFromTelemetry(
      telemetry(
        mapOf(
          "lat" to 48.2082,
          "lng" to 16.3738,
          "fix_type" to 3,
          "speed" to 12.5,
          "satellites" to 9
        )
      )
    )

    assertEquals(GpsFixType.FIX_3D, state.gpsFixType)
    assertEquals(12.5, state.gpsSpeedKmh!!, 0.0)
    assertEquals(9, state.gpsSatellites)
    assertEquals(48.2082, state.gpsLatitude!!, 1e-9)
    assertEquals(16.3738, state.gpsLongitude!!, 1e-9)
  }

  @Test
  fun `updateFromTelemetry accepts whole numbers for speed and position`() {
    val state = ViewerState()

    state.updateFromTelemetry(telemetry(mapOf("lat" to 0, "lng" to 0, "fix_type" to 0, "speed" to 0)))

    assertEquals(GpsFixType.NO_FIX, state.gpsFixType)
    assertEquals(0.0, state.gpsSpeedKmh!!, 0.0)
    assertEquals(0.0, state.gpsLatitude!!, 0.0)
  }

  @Test
  fun `updateFromTelemetry reports no hardware when the fix type is missing`() {
    val state = ViewerState()

    state.updateFromTelemetry(telemetry(mapOf("speed" to 0.0)))

    assertEquals(GpsFixType.NO_HARDWARE, state.gpsFixType)
    assertNull(state.gpsSatellites)
  }

  @Test
  fun `updateFromTelemetry keeps the last GPS reading when loc is absent`() {
    val state = ViewerState()

    state.updateFromTelemetry(telemetry(mapOf("fix_type" to 3, "speed" to 7.0, "satellites" to 11)))
    state.updateFromTelemetry(mapOf("bat" to mapOf("vol" to 7400)))

    assertEquals(GpsFixType.FIX_3D, state.gpsFixType)
    assertEquals(7.0, state.gpsSpeedKmh!!, 0.0)
    assertEquals(11, state.gpsSatellites)
  }
}
