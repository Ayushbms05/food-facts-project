package com.example.foodfact.util

import com.example.foodfact.data.EntryMethod
import com.example.foodfact.data.ScanRecord

/** Numbers shown on Home and Insights. All derived from stored records - nothing is invented. */
data class Stats(
    val totalScans: Int,
    val uniqueGtins: Int,
    val recentScans: Int,      // scans in the last 7 days
    val cameraScans: Int,
    val manualScans: Int,
    val ocrNotes: Int,
    val products: Int,
    val localAnalyses: LocalAnalysisStats = LocalAnalysisStats.empty()
) {
    companion object {
        const val RECENT_DAYS = 7

        fun from(scans: List<ScanRecord>, ocrNoteCount: Int, productCount: Int, now: Long = System.currentTimeMillis()): Stats {
            val since = now - RECENT_DAYS * 24L * 60 * 60 * 1000
            return Stats(
                totalScans = scans.size,
                uniqueGtins = scans.map { it.gtin14 }.toSet().size,
                recentScans = scans.count { it.scannedAt >= since },
                cameraScans = scans.count { it.entryMethod == EntryMethod.CAMERA },
                manualScans = scans.count { it.entryMethod == EntryMethod.MANUAL },
                ocrNotes = ocrNoteCount,
                products = productCount
            )
        }
    }
}
