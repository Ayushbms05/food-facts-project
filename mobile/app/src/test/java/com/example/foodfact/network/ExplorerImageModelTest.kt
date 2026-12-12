package com.example.foodfact.network

import org.junit.Test
import org.junit.Assert.*

class ExplorerImageModelTest {
    private val origin = "https://dev.example.ts.net"
    private val token = "a".repeat(64)
    private fun session() = ReviewedImageSession(origin,token)
    private fun rejects(block: () -> Unit) { try { block(); fail("Expected rejection") } catch (_: IllegalArgumentException) {} }
    @Test fun originAndCredential() {
        assertEquals("$origin/images/reviewed-product",session().url().toString())
        assertFalse(session().toString().contains(token))
        listOf("http://dev.example.ts.net", "https://example.com", "$origin/", "$origin?x=1", "https://user@dev.example.ts.net").forEach { rejects { ReviewedImageSession(it,token) } }
        listOf("", "a".repeat(63), "G".repeat(64),token+"\n").forEach { rejects { ReviewedImageSession(origin,it) } }
    }
    @Test fun identity() { with(ReviewedImageContract) {
        verifyIdentity(RECORD_ID,GTIN,CODE,KEY,IMAGE_ID,REVISION,WIDTH.toLong(),HEIGHT.toLong(),IMAGE_URL)
        rejects { verifyIdentity(28,GTIN,CODE,KEY,IMAGE_ID,REVISION,152,400,IMAGE_URL) }
        rejects { verifyIdentity(RECORD_ID,GTIN.drop(1),CODE,KEY,IMAGE_ID,REVISION,152,400,IMAGE_URL) }
        rejects { verifyIdentity(RECORD_ID,GTIN,CODE,KEY,IMAGE_ID,30,152,400,IMAGE_URL) }
        rejects { verifyIdentity(RECORD_ID,GTIN,CODE,KEY,8,REVISION,152,400,IMAGE_URL) }
        rejects { verifyIdentity(RECORD_ID,GTIN,CODE,KEY,IMAGE_ID,REVISION,400,152,IMAGE_URL) }
        rejects { verifyIdentity(RECORD_ID,GTIN,CODE,KEY,IMAGE_ID,REVISION,152,400,PRODUCT_URL) }
    } }
    @Test fun attribution() { with(ReviewedImageContract) {
        verifyAttribution("Example contributor",LICENCE,PRODUCT_URL,NOTICE)
        listOf("", " ","credit\nname","a".repeat(257)," credit","a\u200Bb").forEach { rejects { verifyAttribution(it,LICENCE,PRODUCT_URL,NOTICE) } }
        rejects { verifyAttribution("Example",PRODUCT_URL,PRODUCT_URL,NOTICE) }
        rejects { verifyAttribution("Example",LICENCE,IMAGE_URL,NOTICE) }
        rejects { verifyAttribution("Example",LICENCE,PRODUCT_URL,"Edited") }
    } }
    @Test fun digestAndSize() { with(ReviewedImageContract) {
        assertEquals("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",sha256("abc".toByteArray()))
        rejects { verifyBytes(ByteArray(BYTE_COUNT),BYTE_COUNT.toLong(),DIGEST) }
        rejects { verifyBytes(ByteArray(2),2,DIGEST) }
        rejects { verifyBytes(ByteArray(BYTE_COUNT),BYTE_COUNT.toLong(),"0".repeat(64)) }
    } }
    @Test fun wrongProductNeverStarts() {
        val state = ReviewedImageState(); val s = session()
        rejects { state.start(s,28,ReviewedImageContract.GTIN) }
        rejects { state.start(s,27,"05000169015285") }
        assertNull(state.displayed(s))
    }
    @Test fun overlappingRequestRejected() {
        val state = ReviewedImageState(); val s = session(); val t = state.start(s,27,ReviewedImageContract.GTIN)
        try { state.start(s,27,ReviewedImageContract.GTIN); fail("Expected rejection") } catch (_: IllegalStateException) {}
        assertTrue(state.complete(t,null)); assertFalse(state.complete(t,null)); assertNull(state.displayed(s))
    }
    @Test fun staleTicketRejectedAfterClear() {
        val state = ReviewedImageState(); val s = session(); val t = state.start(s,27,ReviewedImageContract.GTIN)
        state.clear(); val next = state.start(session(),27,ReviewedImageContract.GTIN)
        assertFalse(state.complete(t,null)); assertTrue(state.complete(next,null)); assertNull(state.displayed(s))
    }
}
