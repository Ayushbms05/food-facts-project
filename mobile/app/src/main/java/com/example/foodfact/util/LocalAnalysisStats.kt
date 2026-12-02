package com.example.foodfact.util

import com.example.foodfact.data.OcrNote
import com.example.foodfact.data.SavedAnalysis

/** Counts saved note snapshots, not requests, unique foods, or consumption. */
data class LocalAnalysisStats private constructor(
    val counts: List<Int>, val withoutPrediction: Int, val favorites: Int
) {
    val total: Int get() = counts.sum()
    companion object {
        fun empty() = LocalAnalysisStats(listOf(0, 0, 0, 0), 0, 0)
        fun from(notes: List<OcrNote>, favorites: Int): LocalAnalysisStats {
            require(favorites >= 0)
            val counts = IntArray(4)
            for (note in notes) {
                val result = SavedAnalysis.from(note) ?: continue
                counts[result.nova - 1]++
            }
            return LocalAnalysisStats(counts.toList(), notes.size - counts.sum(), favorites)
        }
    }
}
