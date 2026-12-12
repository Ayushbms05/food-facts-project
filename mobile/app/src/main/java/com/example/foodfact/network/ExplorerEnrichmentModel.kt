package com.example.foodfact.network

import java.net.URL

/** Uses the already verified legacy product identity, not a user-provided URL. */
internal data class ExplorerEnrichmentRequest(val detail: ExplorerDetailRequest) {
    init { require(detail.recordId > 0L && !detail.barcodeConflict) }
    fun url(base: String): URL {
        require(ExplorerDestination.eligible(base))
        return URL("$base/products/${detail.gtin14}/extended")
    }
    fun verify(id: Long, barcode: String, version: Long) {
        require(version == 1L && id == detail.recordId && barcode == detail.gtin14)
    }
}

/** Display-only source fields; not a health score or a recommendation. */
internal data class ExplorerEnrichment(val rows: List<Pair<String, String>>, val hasImageCandidate: Boolean)

internal object EnrichmentDisplay {
    fun bounded(value: String, limit: Int = 1024): String {
        require(limit > 0)
        val count = value.codePointCount(0, value.length)
        return if (count <= limit) value else value.substring(0, value.offsetByCodePoints(0, limit)) + "… (display shortened)"
    }
    fun tags(values: List<String>): String {
        if (values.isEmpty()) return "No entries recorded"
        return values.take(64).joinToString("\n") { bounded(it, 256) } +
            if (values.size > 64) "\n… (${values.size - 64} more source entries)" else ""
    }

    /** Readable overview only; exact source rows remain available separately. */
    private val overviewLabels = linkedMapOf(
        "Category tags" to "Categories", "Food group tags" to "Food groups",
        "Declared categories" to "Declared categories", "Comparison category" to "Comparison category",
        "Packaging tags" to "Packaging", "Packaging components" to "Packaging components",
        "Source quantity" to "Quantity", "Quantity unit" to "Quantity unit",
        "Declared origins" to "Origins", "Manufacturing places" to "Manufacturing places",
        "USDA branded category" to "USDA category", "USDA food category ID" to "USDA category ID")
    private val englishSlug = Regex("en:[a-z0-9]+(?:-[a-z0-9]+)*")
    private val tagLabels = setOf("Category tags", "Food group tags", "Comparison category", "Packaging tags")
    private fun readableTag(value: String): String = if (englishSlug.matches(value)) {
        value.removePrefix("en:").replace('-', ' ').replaceFirstChar { it.uppercaseChar() }
    } else value
    internal fun overview(rows: List<Pair<String, String>>): List<Pair<String, String>> {
        val values = rows.toMap()
        return overviewLabels.mapNotNull { (key, label) ->
            val raw = values[key] ?: return@mapNotNull null
            if (raw.isBlank() || raw in setOf("Not recorded", "No entries recorded", "Empty source field")) return@mapNotNull null
            val display = if (key in tagLabels) raw.lines().map(::readableTag).joinToString(" • ") else raw
            label to bounded(display, if (key == "Packaging components") 420 else 480)
        }
    }
}
