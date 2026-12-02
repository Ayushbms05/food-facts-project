package com.example.foodfact.util

import com.example.foodfact.data.EntryMethod
import com.example.foodfact.data.ScanRecord
import org.junit.Assert.assertEquals
import org.junit.Test

class StatsTest {
    private val now = 1_000_000_000_000L
    private val day = 24L * 60 * 60 * 1000

    private fun scan(gtin: String, method: String, ageDays: Int) =
        ScanRecord(originalBarcode = gtin, gtin14 = gtin, entryMethod = method, scannedAt = now - ageDays * day)

    @Test fun countsComeFromTheStoredRecords() {
        val scans = listOf(
            scan("00000000000001", EntryMethod.CAMERA, 0),
            scan("00000000000001", EntryMethod.MANUAL, 3),   // same GTIN again
            scan("00000000000002", EntryMethod.MANUAL, 10)   // older than 7 days
        )
        val stats = Stats.from(scans, ocrNoteCount = 4, productCount = 2, now = now)
        assertEquals(3, stats.totalScans)
        assertEquals(2, stats.uniqueGtins)
        assertEquals(2, stats.recentScans)
        assertEquals(1, stats.cameraScans)
        assertEquals(2, stats.manualScans)
        assertEquals(4, stats.ocrNotes)
        assertEquals(2, stats.products)
    }

    @Test fun emptyDatabaseGivesZeros() {
        val stats = Stats.from(emptyList(), 0, 0, now)
        assertEquals(0, stats.totalScans + stats.uniqueGtins + stats.recentScans + stats.cameraScans + stats.manualScans)
    }
}
