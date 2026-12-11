package com.example.foodfact.network

import java.net.URL

internal data class ExplorerDetailRequest(val recordId: Long, val gtin14: String, val barcodeConflict: Boolean) {
    init {
        require(gtin14.length == 14 && gtin14.all { it in '0'..'9' } && gtin14.any { it != '0' })
        val sum = gtin14.dropLast(1).reversed().mapIndexed { i, c -> (c - '0') * if (i % 2 == 0) 3 else 1 }.sum()
        require((10 - sum % 10) % 10 == gtin14.last() - '0')
    }
    fun url(base: String): URL {
        require(!barcodeConflict && ExplorerDestination.eligible(base))
        return URL("$base/products/$gtin14")
    }
    fun verifyIdentity(id: Long, outerBarcode: String, innerBarcode: String, matchingRows: Long, obsolete: Boolean?) {
        require(!barcodeConflict && id == recordId && outerBarcode == gtin14 && innerBarcode == gtin14 && matchingRows == 1L && obsolete != true)
    }
}

internal enum class DetailAvailability { MISSING, EMPTY, INVALID, PRESENT }
internal data class DetailList<T>(val availability: DetailAvailability, val items: List<T> = emptyList()) {
    init { require((availability == DetailAvailability.PRESENT) == items.isNotEmpty()) }
    companion object {
        fun <T> of(items: List<T>): DetailList<T> = DetailList(if (items.isEmpty()) DetailAvailability.EMPTY else DetailAvailability.PRESENT, items.toList())
    }
}

/** Values retain their original source basis and unit. No conversion or health scoring. */
internal data class ExplorerNutrient(val name: String, val unit: String?, val value: String?,
    val per100g: String?, val serving: String?, val preparedUnit: String?, val preparedValue: String?,
    val prepared100g: String?, val preparedServing: String?)

internal data class ExplorerSourceComparison(val usdaDescription: String?, val usdaBrand: String?,
    val usdaIngredients: String?, val usdaDate: String?, val agreementCategory: String?)

internal data class ExplorerDetail(val recordId: Long, val gtin14: String, val name: String?, val brands: String?,
    val ingredientsRaw: String?, val ingredientsEn: String?, val ingredientsLanguage: String?,
    val recordedNova: Int?, val indiaTagged: Boolean?, val quantity: String?, val servingSize: String?,
    val nutritionDataPer: String?, val countries: DetailList<String>, val allergens: DetailList<String>,
    val traces: DetailList<String>, val additives: DetailList<String>, val nutrients: DetailList<ExplorerNutrient>,
    val curatedLinkStatus: String, val sourceComparison: ExplorerSourceComparison?)
