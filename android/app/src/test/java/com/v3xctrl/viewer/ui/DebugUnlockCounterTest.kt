package com.v3xctrl.viewer.ui

import org.junit.Assert.assertEquals
import org.junit.Test

class DebugUnlockCounterTest {

  private fun tapRepeatedly(counter: DebugUnlockCounter, count: Int, startMs: Long = 0L, gapMs: Long = 500L): List<DebugUnlockTap> =
    (0 until count).map { index -> counter.tap(startMs + index * gapMs) }

  @Test
  fun `seventh tap unlocks`() {
    val taps = tapRepeatedly(DebugUnlockCounter(), 7)

    assertEquals(DebugUnlockTap.Unlocked, taps.last())
  }

  @Test
  fun `first three taps are silent and the next three count down`() {
    val taps = tapRepeatedly(DebugUnlockCounter(), 6)

    assertEquals(
      listOf(
        DebugUnlockTap.Silent,
        DebugUnlockTap.Silent,
        DebugUnlockTap.Silent,
        DebugUnlockTap.Progress(3),
        DebugUnlockTap.Progress(2),
        DebugUnlockTap.Progress(1)
      ),
      taps
    )
  }

  @Test
  fun `a long pause restarts the count`() {
    val counter = DebugUnlockCounter()
    tapRepeatedly(counter, 6)

    val tapAfterPause = counter.tap(6 * 500L + 3001L)

    assertEquals(DebugUnlockTap.Silent, tapAfterPause)
  }

  @Test
  fun `a pause exactly at the limit keeps the count`() {
    val counter = DebugUnlockCounter()
    tapRepeatedly(counter, 6)

    val tap = counter.tap(5 * 500L + 3000L)

    assertEquals(DebugUnlockTap.Unlocked, tap)
  }

  @Test
  fun `counting starts over after unlocking`() {
    val counter = DebugUnlockCounter()
    tapRepeatedly(counter, 7)

    assertEquals(DebugUnlockTap.Silent, counter.tap(4000L))
  }
}
