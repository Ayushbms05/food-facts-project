package com.example.foodfact.network

import java.util.Locale

/** Only HTTPS origin URLs for explicitly chosen Tailscale hosts; no paths or credentials. */
internal object ScopeOrigin {
    const val EMULATOR = "http://10.0.2.2:8000"
    private val label = "[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    private val remotePattern = Regex("https://$label\\.$label\\.ts\\.net/?")
    fun remote(raw: String): String? {
        val value = raw.trim().lowercase(Locale.ROOT)
        return value.takeIf { remotePattern.matches(it) }?.removeSuffix("/")
    }
}
