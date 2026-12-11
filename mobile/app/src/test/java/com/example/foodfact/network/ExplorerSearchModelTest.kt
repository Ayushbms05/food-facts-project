package com.example.foodfact.network

import org.junit.Test
import org.junit.Assert.*

class ExplorerSearchModelTest {
    private val base = "https://mac.example.ts.net"
    private val q = ExplorerQuery("milk", nova = 1, indiaOnly = true)
    private fun item(id: Long) = ExplorerItem(id, "00000000000017", "Milk", null, 1, true, false)
    private fun reject(block: () -> Unit) {
        try { block(); fail("Expected rejection") } catch (_: IllegalArgumentException) { }
    }
    @Test fun queryValidation() {
        listOf("ab", "a b c", "milk\n", "a".repeat(81), "milk\u200b").forEach { reject { ExplorerQuery(it) } }
        reject { ExplorerQuery("milk", nova=5) }
        reject { ExplorerRequest(q, limit=51) }
        ExplorerQuery("दूध milk")
    }
    @Test fun destinationAndEncoding() {
        listOf("http://mac.example.ts.net", "$base/", "$base:443", "$base.evil.com", "https://mac.example.ts.net@evil.com", "http://10.0.2.2:8000").forEach { reject { ExplorerDestination.url(it, ExplorerRequest(q)) } }
        val u = ExplorerDestination.url(base, ExplorerRequest(ExplorerQuery("milk &?%_", ExplorerScope.NAME), 42, 5))
        assertEquals("/search/products", u.path)
        assertTrue(u.query.contains("q=milk+%26%3F%25_"))
        assertTrue(u.query.contains("scope=name")); assertTrue(u.query.contains("after_id=42"))
    }
    @Test fun validPageAndNullMetadata() {
        val p = ExplorerPage(listOf(item(1),item(2)),true,2)
        assertEquals(p,p.verify(ExplorerRequest(q,limit=2)))
        ExplorerPage(listOf(item(1).copy(productName=null, recordedNova=null, indiaTagged=null, barcodeConflict=true)),false,null).verify(ExplorerRequest(ExplorerQuery("milk")))
    }
    @Test fun rejectsWrongPage() {
        val r = ExplorerRequest(q, 1, 2)
        listOf(ExplorerPage(listOf(item(1)),false,null),ExplorerPage(listOf(item(2),item(2)),false,null),ExplorerPage(listOf(item(2)),true,2),ExplorerPage(listOf(item(2)),false,2),ExplorerPage(listOf(item(2).copy(recordedNova=4)),false,null),ExplorerPage(listOf(item(2).copy(indiaTagged=null)),false,null)).forEach { reject { it.verify(r) } }
        reject { item(2).copy(gtin14="abc") }
        reject { item(2).copy(brands="x".repeat(301)) }
    }
    @Test fun paginationAndRetry() {
        val s = ExplorerState(); val a = s.start(base,q,2)
        assertFalse(s.canLoadMore)
        assertTrue(s.accept(a,ExplorerPage(listOf(item(1),item(2)),true,2)))
        assertNull(s.more(base, q.copy(nova=2)))
        val b=s.more(base,q)!!; assertNull(s.more(base,q)); assertTrue(s.fail(b))
        assertEquals(2,s.items.size); assertEquals(2L,s.cursor)
        val c=s.more(base,q)!!; assertTrue(s.accept(c,ExplorerPage(listOf(item(3)),false,null)))
        assertEquals(listOf(1L,2L,3L),s.items.map { it.recordId }); assertFalse(s.canLoadMore)
    }
    @Test fun obsoleteResponseAndReset() {
        val s=ExplorerState(); val a=s.start(base,q,1); val b=s.start(base,q.copy(text="milk powder"),1)
        assertFalse(s.accept(a,ExplorerPage(listOf(item(1)),false,null)))
        assertFalse(s.fail(a)); assertTrue(s.active === b)
        s.reset(); assertFalse(s.accept(b,ExplorerPage(emptyList(),false,null))); assertTrue(s.items.isEmpty())
        assertFalse(s.hasLoaded)
    }
    @Test fun localCap() {
        val s=ExplorerState(); var t=s.start(base,q,50)
        for (i in 0 until 10) {
            val end=(i+1)*50L
            assertTrue(s.accept(t,ExplorerPage((end-49..end).map { item(it) },true,end)))
            if (i<9) t=s.more(base,q)!!
        }
        assertEquals(500,s.items.size); assertTrue(s.reachedLocalCap); assertNull(s.more(base,q))
    }
}
