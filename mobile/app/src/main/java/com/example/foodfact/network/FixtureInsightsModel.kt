package com.example.foodfact.network

import java.net.URL
import kotlin.math.abs

/** Aggregate-only development response. Nothing is persisted. */
internal data class FixtureInsightsModel(
    val topic: String, val revision: Int,
    val requests: Int, val lookups: Int, val found: Int,
    val predictions: Int, val predicted: Int, val manual: Int, val ocr: Int,
    val recorded: List<Int>, val unknown: Int, val predictedGroups: List<Int>,
    val lookupRate: Double?, val completionRate: Double?
) {
    init {
        require(Regex("food-mobile-test-[a-z0-9-]{1,100}").matches(topic))
        require(revision > 0)
        require(listOf(requests, lookups, found, predictions, predicted, manual, ocr, unknown).all { it in 0..10000 })
        require(requests == lookups + predictions && requests <= 10000)
        require(found <= lookups && predicted <= predictions && manual + ocr == predictions)
        require(recorded.size == 4 && predictedGroups.size == 4)
        require((recorded + predictedGroups).all { it in 0..10000 })
        require(recorded.sum() + unknown == found && predictedGroups.sum() == predicted)
        require(rateMatches(lookupRate, found, lookups) && rateMatches(completionRate, predicted, predictions))
    }
    private fun rateMatches(value: Double?, n: Int, d: Int): Boolean =
        if (d == 0) value == null else value != null && value.isFinite() && value in 0.0..100.0 && abs(value - n * 100.0 / d) <= 0.051
}

internal object FixtureInsightsDestination {
    private val origin = Regex("https://[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+\\.ts\\.net")
    fun allowed(base: String): Boolean = base.length <= 160 && origin.matches(base)
    fun url(base: String): URL {
        require(allowed(base))
        return URL("$base/insights/fixture")
    }
}
