package com.example.foodfact.ui

import android.content.Context
import com.example.foodfact.R
import com.example.foodfact.data.SavedProduct

/** Recorded catalogue metadata only, never an AI prediction. */
internal fun catalogueMetadata(context: Context, product: SavedProduct): String {
    if (product.catalogueSavedAt == null) return context.getString(R.string.product_catalogue_not_saved)
    val nova = product.recordedNova?.takeIf { it in 1..4 }
    val label = if (nova == null) context.getString(R.string.product_recorded_unavailable)
        else context.getString(R.string.product_recorded_value, nova)
    val brand = product.catalogueBrand?.takeIf { it.isNotBlank() }
    return if (brand == null) label else context.getString(R.string.product_catalogue_brand, brand, label)
}
