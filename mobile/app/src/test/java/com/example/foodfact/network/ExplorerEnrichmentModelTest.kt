package com.example.foodfact.network

import org.junit.Test
import org.junit.Assert.*

class ExplorerEnrichmentModelTest {
    private val base = "https://mac.example.ts.net"
    private val request = ExplorerEnrichmentRequest(ExplorerDetailRequest(27,"05607047021262",false))
    private fun reject(block: () -> Unit) {
        try { block(); fail("Expected rejection") } catch (_: IllegalArgumentException) { }
    }
    @Test fun correctUrl() { assertEquals("$base/products/05607047021262/extended",request.url(base).toString()) }
    @Test fun badOrigins() {
        listOf("http://mac.example.ts.net", "$base/", "$base:443", "$base.evil.com", "https://mac.example.ts.net@evil.com").forEach { reject { request.url(it) } }
    }
    @Test fun identity() {
        request.verify(27,"05607047021262",1)
        reject { request.verify(28,"05607047021262",1) }
        reject { request.verify(27,"05000169015285",1) }
        reject { request.verify(27,"05607047021262",2) }
    }
    @Test fun conflictAndNonpositive() {
        reject { ExplorerEnrichmentRequest(request.detail.copy(barcodeConflict=true)) }
        reject { ExplorerEnrichmentRequest(request.detail.copy(recordId=0)) }
    }
    @Test fun boundedUnicode() {
        assertEquals("abc", EnrichmentDisplay.bounded("abc",3))
        assertEquals("a😀… (display shortened)",EnrichmentDisplay.bounded("a😀b",2))
    }
    @Test fun tagDisplay() {
        assertEquals("No entries recorded",EnrichmentDisplay.tags(emptyList()))
        assertEquals("en:milk\nen:yogurt",EnrichmentDisplay.tags(listOf("en:milk","en:yogurt")))
        assertTrue(EnrichmentDisplay.tags(List(65){"tag"}).endsWith("(1 more source entries)"))
    }

    @Test fun overviewFriendlyTags() {
        assertEquals(listOf("Categories" to "Dairies • Milks liquid and powder • fr:lait", "Food groups" to "Milk and yogurt"),
            EnrichmentDisplay.overview(listOf("Category tags" to "en:dairies\nen:milks-liquid-and-powder\nfr:lait", "Food group tags" to "en:milk-and-yogurt")))
    }
    @Test fun overviewMissingAndTechnical() {
        val rows = listOf("Category tags" to "Not recorded", "Packaging components" to "No entries recorded", "Declared origins" to "Empty source field", "Source modified (Unix seconds)" to "123", "Source ingredient tags" to "en:milk")
        assertTrue(EnrichmentDisplay.overview(rows).isEmpty())
        assertEquals(5,rows.size)
    }
    @Test fun overviewPreservesValuesAndOrder() {
        val rows = listOf("USDA branded category" to "MILK & CREAM", "Category tags" to "en:milk", "Source quantity" to "0")
        assertEquals(listOf("Categories" to "Milk", "Quantity" to "0", "USDA category" to "MILK & CREAM"),EnrichmentDisplay.overview(rows))
        assertEquals("en:milk",rows[1].second)
    }
    @Test fun overviewBoundsLongValues() {
        val value = "😀".repeat(600)
        val display = EnrichmentDisplay.overview(listOf("Declared origins" to value)).single().second
        assertEquals("😀".repeat(480) + "… (display shortened)",display)
    }
}
