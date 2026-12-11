package com.example.foodfact.network

import org.junit.Assert.*
import org.junit.Test

class FixtureInsightsStateTest {
    private val a = "https://mac.example.ts.net"
    private val b = "https://other.example.ts.net"
    private fun fixture(revision: Int = 2) = FixtureInsightsModel("food-mobile-test-example", revision,
        4, 2, 1, 2, 2, 1, 1, listOf(1,0,0,0), 0, listOf(1,0,1,0), 50.0, 100.0)
    @Test fun firstLoadAndNoRepeatedResume() {
        val s = FixtureInsightsState()
        assertTrue(s.shouldLoad(a)); val id = s.begin(a)
        assertEquals(FixtureInsightsState.Phase.LOADING, s.phase)
        assertNull(s.snapshot); assertFalse(s.shouldLoad(a))
        assertTrue(s.finish(id,a,fixture())); assertEquals(FixtureInsightsState.Phase.READY,s.phase)
        assertFalse(s.shouldLoad(a)); assertEquals(2,s.snapshot?.revision)
    }
    @Test fun refreshKeepsSameOriginSnapshot() {
        val s = FixtureInsightsState(); s.finish(s.begin(a),a,fixture())
        val id = s.begin(a); assertEquals(2,s.snapshot?.revision)
        assertTrue(s.finish(id,a,fixture(3))); assertEquals(3,s.snapshot?.revision)
    }
    @Test fun failureBeforeAndAfterSuccess() {
        val s = FixtureInsightsState(); s.finish(s.begin(a),a,null)
        assertEquals(FixtureInsightsState.Phase.UNAVAILABLE,s.phase); assertNull(s.snapshot)
        s.finish(s.begin(a),a,fixture()); s.finish(s.begin(a),a,null)
        assertEquals(FixtureInsightsState.Phase.STALE,s.phase); assertEquals(2,s.snapshot?.revision)
    }
    @Test fun originChangeClearsOldSnapshot() {
        val s = FixtureInsightsState(); s.finish(s.begin(a),a,fixture())
        assertTrue(s.shouldLoad(b)); val id = s.begin(b); assertNull(s.snapshot)
        s.finish(id,b,null); assertEquals(FixtureInsightsState.Phase.UNAVAILABLE,s.phase)
        s.begin(null); assertEquals(FixtureInsightsState.Phase.PRIVATE,s.phase); assertNull(s.snapshot)
        assertTrue(s.shouldLoad(a))
    }
    @Test fun obsoleteCompletionIgnored() {
        val s = FixtureInsightsState(); val old = s.begin(a); val current = s.begin(b)
        assertFalse(s.finish(old,a,fixture())); assertNull(s.snapshot)
        assertTrue(s.finish(current,b,fixture(3))); assertEquals(3,s.snapshot?.revision)
        assertFalse(s.finish(current,b,null)); assertEquals(FixtureInsightsState.Phase.READY,s.phase)
    }
    @Test fun noPrivateOriginDoesNotRetryOnResume() {
        val s = FixtureInsightsState(); assertTrue(s.shouldLoad(null)); s.begin(null)
        assertFalse(s.shouldLoad(null)); assertEquals(FixtureInsightsState.Phase.PRIVATE,s.phase)
        assertTrue(s.shouldLoad(a)); assertNull(s.snapshot)
    }
}
