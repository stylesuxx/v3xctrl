package com.v3xctrl.viewer.ui

sealed interface DebugUnlockTap {
    /** Too early in the sequence to tell the user anything. */
    data object Silent : DebugUnlockTap

    data class Progress(val remainingTaps: Int) : DebugUnlockTap

    data object Unlocked : DebugUnlockTap
}

/**
 * Counts taps on the version number. [requiredTaps] taps in a row, each within
 * [maxGapMs] of the previous one, unlock the debug menu. The last
 * [announcedTaps] taps before unlocking report how many are left.
 */
class DebugUnlockCounter(
    private val requiredTaps: Int = 7,
    private val announcedTaps: Int = 3,
    private val maxGapMs: Long = 3000
) {
    private var tapCount = 0
    private var lastTapMs: Long? = null

    fun tap(nowMs: Long): DebugUnlockTap {
        val previousTapMs = lastTapMs
        if (previousTapMs == null || nowMs - previousTapMs > maxGapMs) {
            tapCount = 0
        }

        tapCount += 1
        lastTapMs = nowMs

        val remainingTaps = requiredTaps - tapCount
        if (remainingTaps <= 0) {
            tapCount = 0
            lastTapMs = null
            return DebugUnlockTap.Unlocked
        }

        if (remainingTaps <= announcedTaps) {
            return DebugUnlockTap.Progress(remainingTaps)
        }

        return DebugUnlockTap.Silent
    }
}
