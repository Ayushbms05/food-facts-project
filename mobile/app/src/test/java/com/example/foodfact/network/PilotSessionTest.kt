package com.example.foodfact.network

import java.net.HttpURLConnection
import java.net.URL
import org.junit.Assert.*
import org.junit.Test

class PilotSessionTest {
    private val base = "https://demo.example.ts.net"
    private val other = "https://other.example.ts.net"
    private val token = "a".repeat(64) // dummy, never a real credential
    private fun connection(path: String, origin: String = base) =
        (URL(origin + path).openConnection() as HttpURLConnection).apply { instanceFollowRedirects = false }

    @Test fun offByDefaultAndRequiresConsent() {
        val session = PilotSession()
        val conn = connection("/predict")
        session.applyTo(conn, base)
        assertNull(conn.getRequestProperty("X-IngrediScope-Analytics"))
        assertFalse(session.enable(base, token, false))
        assertFalse(session.activeFor(base))
    }

    @Test fun onlyValidTokenAndPrivateOrigin() {
        val session = PilotSession()
        for (bad in listOf("", "http://demo.example.ts.net", "https://demo.example.ts.net.evil.com", "https://demo.example.ts.net:443", "$base/", "https://user@demo.example.ts.net")) {
            assertFalse(session.enable(bad, token, true))
        }
        for (bad in listOf("", "a".repeat(63), "A".repeat(64), "g".repeat(64), "$token\n")) {
            assertFalse(session.enable(base, bad, true))
        }
        assertTrue(session.enable(base, token, true))
        assertTrue(session.activeFor(base))
    }

    @Test fun allowedServingRoutesOnly() {
        val session = PilotSession()
        assertTrue(session.enable(base, token, true))
        for (path in listOf("/predict", "/products/00000105000011")) {
            val conn = connection(path)
            session.applyTo(conn, base)
            assertEquals("opt-in", conn.getRequestProperty("X-IngrediScope-Analytics"))
            assertEquals(token, conn.getRequestProperty("X-IngrediScope-Pilot-Token"))
        }
        for (path in listOf("/health", "/scan-events", "/predict?debug=1", "/products/abc", "/predict#x")) {
            val conn = connection(path)
            session.applyTo(conn, base)
            assertNull(conn.getRequestProperty("X-IngrediScope-Analytics"))
            assertNull(conn.getRequestProperty("X-IngrediScope-Pilot-Token"))
        }
    }

    @Test fun noCrossOriginOrCleartextOrRedirects() {
        val session = PilotSession()
        session.enable(base, token, true)
        for ((origin, suppliedBase) in listOf(other to other, other to base, base to other, "http://demo.example.ts.net" to base)) {
            val conn = connection("/predict", origin)
            session.applyTo(conn, suppliedBase)
            assertNull(conn.getRequestProperty("X-IngrediScope-Pilot-Token"))
        }
        val conn = connection("/predict")
        conn.instanceFollowRedirects = true
        session.applyTo(conn, base)
        assertNull(conn.getRequestProperty("X-IngrediScope-Pilot-Token"))
    }

    @Test fun disableAndNewSessionClearPermission() {
        val session = PilotSession()
        session.enable(base, token, true)
        session.disable()
        val conn = connection("/predict")
        session.applyTo(conn, base)
        assertNull(conn.getRequestProperty("X-IngrediScope-Pilot-Token"))
        assertFalse(PilotSession().activeFor(base))
        session.enable(base, token, true)
        assertFalse(session.enable(other, "bad", true))
        assertFalse(session.activeFor(base))
    }
}
