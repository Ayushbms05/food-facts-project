package com.example.foodfact.network

import java.net.HttpURLConnection
import java.net.URL
import javax.net.ssl.HttpsURLConnection

/** Process-only pilot permission. No persistence, logging, identity or event payloads. */
internal class PilotSession {
    private var origin: String? = null
    private var token: String? = null
    private val privateOrigin = Regex("https://[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+\\.ts\\.net")
    private val tokenFormat = Regex("[0-9a-f]{64}")

    fun eligible(base: String): Boolean = privateOrigin.matches(base) && base.length <= 160

    @Synchronized fun enable(base: String, value: String, confirmed: Boolean): Boolean {
        disable()
        if (!confirmed || !eligible(base) || !tokenFormat.matches(value)) return false
        origin = base
        token = value
        return true
    }

    @Synchronized fun disable() { origin = null; token = null }

    @Synchronized fun activeFor(base: String): Boolean = origin == base && token != null

    // Testable destination check: exact HTTPS origin and serving route only.
    internal fun permittedDestination(base: String, url: URL): Boolean =
        eligible(base) && url.protocol == "https" && "https://${url.authority}" == base &&
            url.userInfo == null && url.query == null && url.ref == null &&
            (url.path == "/predict" || Regex("/products/[0-9]{14}").matches(url.path))

    @Synchronized fun applyTo(conn: HttpURLConnection, base: String) {
        val value = token ?: return
        if (origin != base || conn !is HttpsURLConnection || conn.instanceFollowRedirects ||
            !permittedDestination(base, conn.url)) return
        // Optional analytics must never break normal serving. Opt-in header goes last.
        try {
            conn.setRequestProperty("X-IngrediScope-Pilot-Token", value)
            conn.setRequestProperty("X-IngrediScope-Analytics", "opt-in")
        } catch (_: IllegalStateException) { /* no opt-in if header setup fails */ }
        catch (_: IllegalArgumentException) { /* no opt-in if header setup fails */ }
        catch (_: SecurityException) { /* leave primary serving available */ }
    }
}

internal object MobilePilot {
    val session = PilotSession()
}
