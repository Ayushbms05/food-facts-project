package com.example.foodfact.network

/** View-scoped state. Never persists data or shares snapshots between origins. */
internal class FixtureInsightsState {
    enum class Phase { IDLE, PRIVATE, LOADING, READY, UNAVAILABLE, STALE }
    var phase = Phase.IDLE
        private set
    var origin: String? = null
        private set
    var snapshot: FixtureInsightsModel? = null
        private set
    private var ticket = 0L

    fun shouldLoad(base: String?) = phase == Phase.IDLE || origin != base

    fun begin(base: String?): Long {
        if (base != origin || base == null) snapshot = null
        origin = base
        phase = if (base == null) Phase.PRIVATE else Phase.LOADING
        return ++ticket
    }

    fun finish(id: Long, base: String, result: FixtureInsightsModel?): Boolean {
        if (id != ticket || origin != base || phase != Phase.LOADING) return false
        if (result != null) snapshot = result
        phase = if (result != null) Phase.READY else if (snapshot != null) Phase.STALE else Phase.UNAVAILABLE
        return true
    }
}
