package com.smartfleet.driver.service

/**
 * What the running service knows right now, for the screen. It lives only in memory and never leaves the phone;
 * it is gone when sharing stops.
 */
object LiveState {
    enum class Link { OFF, SEARCHING, CONNECTED }

    data class Fix(
        val latitude: Double,
        val longitude: Double,
        val accuracyMeters: Float,
        val speedKmh: Float?,
        val atMillis: Long
    )

    data class AppUse(val label: String, val seconds: Long, val endedAtMillis: Long, val speedKmh: Float?)

    @Volatile var link = Link.OFF
    @Volatile var fix: Fix? = null
    /** Why there is no position, in words for the driver; empty when everything is fine. */
    @Volatile var gpsProblem = ""
    @Volatile var roadStatus = ""
    @Volatile var currentApp: String? = null
    @Volatile var recentApps: List<AppUse> = emptyList()
        private set

    fun add(use: AppUse) {
        recentApps = (listOf(use) + recentApps).take(MAX_RECENT)
    }

    fun clear() {
        link = Link.OFF
        fix = null
        gpsProblem = ""
        roadStatus = ""
        currentApp = null
        recentApps = emptyList()
    }

    private const val MAX_RECENT = 6
}
