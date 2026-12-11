package com.example.foodfact.network

import org.junit.Test
import org.junit.Assert.*

class ExplorerDetailModelTest {
    private val request = ExplorerDetailRequest(43,"05000169015285",false)
    private fun reject(block: () -> Unit) {
        try { block(); fail("Expected rejection") } catch (_: IllegalArgumentException) { }
    }
    @Test fun barcodeAndDestination() {
        assertEquals("/products/05000169015285",request.url("https://mac.example.ts.net").path)
        reject { request.copy(gtin14="05000169015284") }
        reject { request.copy(gtin14="00000000000000") }
        assertEquals(0L, request.copy(recordId=0).recordId)
        reject { request.url("https://mac.example.ts.net.evil.com") }
        reject { request.url("http://mac.example.ts.net") }
    }
    @Test fun identity() {
        request.verifyIdentity(43,request.gtin14,request.gtin14,1,null)
        reject { request.verifyIdentity(44,request.gtin14,request.gtin14,1,false) }
        reject { request.verifyIdentity(43,"other",request.gtin14,1,false) }
        reject { request.verifyIdentity(43,request.gtin14,"other",1,false) }
        reject { request.verifyIdentity(43,request.gtin14,request.gtin14,2,false) }
        reject { request.verifyIdentity(43,request.gtin14,request.gtin14,1,true) }
    }
    @Test fun conflicts() {
        val c = request.copy(barcodeConflict=true)
        reject { c.url("https://mac.example.ts.net") }
        reject { c.verifyIdentity(43,c.gtin14,c.gtin14,1,false) }
    }
    @Test fun missingAndEmptyAreDistinct() {
        assertEquals(DetailAvailability.EMPTY, DetailList.of(emptyList<String>()).availability)
        assertEquals(DetailAvailability.MISSING, DetailList<String>(DetailAvailability.MISSING).availability)
        assertEquals(DetailAvailability.INVALID, DetailList<String>(DetailAvailability.INVALID).availability)
        assertEquals(listOf("en:milk"),DetailList.of(listOf("en:milk")).items)
        reject { DetailList<String>(DetailAvailability.PRESENT) }
        reject { DetailList(DetailAvailability.EMPTY,listOf("en:milk")) }
    }
    @Test fun basesRemainSeparate() {
        val n = ExplorerNutrient("example","g",null,"1.2","0.3",null,null,null,null)
        assertNull(n.value); assertEquals("1.2",n.per100g); assertEquals("0.3",n.serving); assertNull(n.prepared100g)
    }
}
