package com.v3xctrl.viewer.control

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class SimulationScenarioTest {

  private val oneLoop: List<SimulatedTelemetry> =
    (0 until SimulationScenario.LOOP_MS step 100L).map { SimulationScenario.valuesAt(it) }

  @Test
  fun `every GPS fix type with a reading is reached`() {
    val reached = oneLoop.map { it.gpsFixType }.toSet()

    assertEquals(GpsFixType.entries.toSet() - GpsFixType.NO_HARDWARE, reached)
  }

  @Test
  fun `every latency status is reached`() {
    val reached = oneLoop.map { latencyStatusFor(it.latencyMs) }.toSet()

    assertEquals(setOf(LatencyStatus.GOOD, LatencyStatus.ACCEPTABLE, LatencyStatus.POOR), reached)
  }

  @Test
  fun `every on and off state is reached`() {
    assertEquals(setOf(true, false), oneLoop.map { it.isRecording }.toSet())
    assertEquals(setOf(true, false), oneLoop.map { it.isUdpOverrun }.toSet())
    assertEquals(setOf(true, false), oneLoop.map { it.batteryWarning }.toSet())
    assertEquals(setOf(true, false), oneLoop.map { it.isControlTimedOut }.toSet())
    assertEquals(setOf(true, false), oneLoop.map { it.isVideoBlank }.toSet())
  }

  @Test
  fun `video and control signal are never lost at the same time`() {
    assertFalse(oneLoop.any { it.isVideoBlank && it.isControlTimedOut })
  }

  @Test
  fun `battery percent stays within 0 to 100 and drains`() {
    assertTrue(oneLoop.all { it.batteryPercent in 0..100 })
    assertEquals(100, oneLoop.first().batteryPercent)
    assertTrue(oneLoop.last().batteryPercent <= 1)
  }

  @Test
  fun `signal stays within the raw encodings`() {
    assertTrue(oneLoop.all { it.signalRsrp in 0..97 })
    assertTrue(oneLoop.all { it.signalRsrq in 0..40 })
  }

  @Test
  fun `signal reaches its strongest and weakest values`() {
    assertEquals(-75 + 140, oneLoop.maxOf { it.signalRsrp })
    assertEquals(-125 + 140, oneLoop.minOf { it.signalRsrp })
  }

  @Test
  fun `speed is only reported while there is a position`() {
    assertTrue(oneLoop.filter { !it.gpsFixType.hasPosition }.all { it.gpsSpeedKmh == 0.0 })
    assertTrue(oneLoop.all { it.gpsSpeedKmh in 0.0..60.0 })
  }

  @Test
  fun `scenario repeats every loop`() {
    assertEquals(SimulationScenario.valuesAt(12_345L), SimulationScenario.valuesAt(12_345L + SimulationScenario.LOOP_MS))
  }

  @Test
  fun `applySimulation writes every value into the viewer state`() {
    val telemetry = SimulationScenario.valuesAt(30_000L)
    val state = ViewerState()

    state.applySimulation(telemetry)

    assertTrue(state.isControlConnected)
    assertEquals(!telemetry.isVideoBlank, state.isVideoRunning)
    assertEquals(telemetry.batteryPercent, state.batteryPercent)
    assertEquals(telemetry.signalBand, state.signalBand)
    assertEquals(telemetry.gpsFixType, state.gpsFixType)
    assertEquals(telemetry.latencyMs, state.latencyMs)
    assertEquals(latencyStatusFor(telemetry.latencyMs), state.latencyStatus)
    assertEquals(telemetry.isRecording, state.isRecording)
  }

  @Test
  fun `latency thresholds match the widget colours`() {
    assertEquals(LatencyStatus.GOOD, latencyStatusFor(40))
    assertEquals(LatencyStatus.ACCEPTABLE, latencyStatusFor(41))
    assertEquals(LatencyStatus.ACCEPTABLE, latencyStatusFor(75))
    assertEquals(LatencyStatus.POOR, latencyStatusFor(76))
  }
}
