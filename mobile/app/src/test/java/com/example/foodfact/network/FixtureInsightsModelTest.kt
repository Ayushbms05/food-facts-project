package com.example.foodfact.network

import org.junit.Test
import org.junit.Assert.*

class FixtureInsightsModelTest {
    private fun model() = FixtureInsightsModel("food-mobile-test-p22a-052765c621fb",2,4,2,1,2,2,1,1,listOf(1,0,0,0),0,listOf(1,0,1,0),50.0,100.0)
    private fun rejected(action: () -> Unit) {
        try { action(); fail("Expected invalid fixture to be rejected") } catch (_: IllegalArgumentException) { }
    }
    @Test fun valid() { assertEquals(4, model().requests); assertEquals(2,model().predictedGroups.sum()) }
    @Test fun wrongSourceAndRevision() { rejected { model().copy(topic="food-mobile-serving-v2") }; rejected { model().copy(revision=0) } }
    @Test fun totals() { rejected { model().copy(requests=5) }; rejected { model().copy(ocr=3) }; rejected { model().copy(found=3) } }
    @Test fun groups() { rejected { model().copy(recorded=listOf(1,1,0,0)) }; rejected { model().copy(predictedGroups=listOf(1,0,0,0)) } }
    @Test fun rates() { rejected { model().copy(lookupRate=100.0) }; rejected { model().copy(completionRate=Double.NaN) }; rejected { model().copy(lookupRate=null) } }
    @Test fun destination() {
        val base="https://mac.tail-example.ts.net"
        assertEquals("$base/insights/fixture",FixtureInsightsDestination.url(base).toString())
        listOf("http://mac.tail-example.ts.net", "https://mac.tail-example.ts.net/", "https://mac.tail-example.ts.net.evil.org", "https://user@mac.tail-example.ts.net", "https://mac.tail-example.ts.net:443", "https://mac.tail-example.ts.net?q=x").forEach { rejected { FixtureInsightsDestination.url(it) } }
    }
}
