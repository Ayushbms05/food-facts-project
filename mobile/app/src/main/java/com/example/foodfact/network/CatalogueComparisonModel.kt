package com.example.foodfact.network

/** Two distinct verified catalogue identities; never compare ambiguous barcodes. */
internal class CatalogueComparisonSelection {
    enum class Outcome { ADDED, REMOVED, FULL, INVALID }
    private val picked = mutableListOf<ExplorerItem>()
    val items: List<ExplorerItem> get() = picked.toList()
    fun contains(item: ExplorerItem) = picked.any { it.recordId == item.recordId && it.gtin14 == item.gtin14 }
    fun clear() = picked.clear()
    fun toggle(item: ExplorerItem): Outcome {
        if (contains(item)) { picked.removeAll { it.recordId == item.recordId && it.gtin14 == item.gtin14 }; return Outcome.REMOVED }
        if (item.barcodeConflict || item.recordId <= 0 || picked.any { it.gtin14 == item.gtin14 || it.recordId == item.recordId } ||
            runCatching { ExplorerDetailRequest(item.recordId, item.gtin14, false) }.isFailure) return Outcome.INVALID
        if (picked.size == 2) return Outcome.FULL
        picked.add(item); return Outcome.ADDED
    }
}

/** Source-only display: no conversions, imputation, ranking or health scores. */
internal object CatalogueComparisonFields {
    data class Row(val label: String, val first: String, val second: String)
    private const val MISSING = "Not recorded"
    private fun text(value: String?) = value?.takeIf { it.isNotBlank() } ?: MISSING
    private fun tags(value: DetailList<String>): String = when (value.availability) {
        DetailAvailability.MISSING -> MISSING
        DetailAvailability.INVALID -> "Source data could not be read"
        DetailAvailability.EMPTY -> "No entries recorded"
        DetailAvailability.PRESENT -> EnrichmentDisplay.tags(value.items)
    }
    private fun ingredients(d: ExplorerDetail): String {
        val raw = d.ingredientsRaw
        val en = d.ingredientsEn
        return when {
            !raw.isNullOrBlank() -> EnrichmentDisplay.bounded(raw,4000) + "\n\nSource language: " + text(d.ingredientsLanguage)
            !en.isNullOrBlank() -> EnrichmentDisplay.bounded(en,4000) + "\n\nEnglish source field"
            else -> MISSING
        }
    }
    fun overview(a: ExplorerDetail, b: ExplorerDetail) = listOf(
        Row("Recorded NOVA", a.recordedNova?.toString() ?: MISSING, b.recordedNova?.toString() ?: MISSING),
        Row("Quantity", text(a.quantity), text(b.quantity)),
        Row("Serving size", text(a.servingSize), text(b.servingSize)),
        Row("Source nutrition basis", text(a.nutritionDataPer), text(b.nutritionDataPer)))
    fun declarations(a: ExplorerDetail, b: ExplorerDetail) = listOf(
        Row("Ingredients", ingredients(a), ingredients(b)),
        Row("Allergen tags", tags(a.allergens), tags(b.allergens)),
        Row("Trace tags", tags(a.traces), tags(b.traces)),
        Row("Additive tags", tags(a.additives), tags(b.additives)))
    private fun nutrientValue(d: ExplorerDetail, name: String): String {
        if (d.nutrients.availability != DetailAvailability.PRESENT) return when(d.nutrients.availability) {
            DetailAvailability.INVALID -> "Source data could not be read"
            DetailAvailability.EMPTY -> "No entries recorded"
            else -> MISSING
        }
        val matches = d.nutrients.items.filter { it.name == name }
        if (matches.size > 1) return "Multiple source entries; see product details"
        val n = matches.singleOrNull() ?: return MISSING
        if (n.per100g.isNullOrBlank()) return "100g field not recorded"
        return "${n.per100g} ${n.unit?.takeIf { it.isNotBlank() } ?: "(unit not recorded)"}"
    }
    fun nutrition(a: ExplorerDetail, b: ExplorerDetail): List<Row> {
        val names = (a.nutrients.items.map { it.name } + b.nutrients.items.map { it.name }).distinct()
        val preferred = listOf("energy-kcal", "energy", "energy-kj", "proteins", "fat", "saturated-fat", "carbohydrates", "sugars", "fiber", "salt", "sodium")
        val ordered = names.sortedWith(compareBy<String> { preferred.indexOf(it).let { i -> if (i < 0) Int.MAX_VALUE else i } }.thenBy { it })
        return ordered.map { Row(it, nutrientValue(a,it), nutrientValue(b,it)) }
    }

    data class NutritionSections(val common: List<Row>, val additional: List<Row>)
    private val commonOrder = listOf("energy-kcal", "energy-kj", "energy", "protein", "proteins", "carbohydrates", "sugars", "fat", "saturated-fat", "fiber", "fibre", "salt", "sodium")
    private val readableNames = mapOf(
        "energy-kcal" to "Energy (kcal field)", "energy-kj" to "Energy (kJ field)",
        "energy" to "Energy (general field)", "protein" to "Protein (protein field)",
        "proteins" to "Protein (proteins field)", "carbohydrates" to "Carbohydrates",
        "sugars" to "Sugars", "fat" to "Fat", "saturated-fat" to "Saturated fat",
        "fiber" to "Fibre (fiber field)", "fibre" to "Fibre (fibre field)",
        "salt" to "Salt", "sodium" to "Sodium", "added-sugars" to "Added sugars"
    )
    private fun pretty(name: String, names: Set<String>): String = when {
        name in listOf("protein", "proteins") && !names.containsAll(listOf("protein", "proteins")) -> "Protein"
        name in listOf("fiber", "fibre") && !names.containsAll(listOf("fiber", "fibre")) -> "Fibre"
        else -> readableNames[name] ?: name.replace('-', ' ').replace('_', ' ').replaceFirstChar { it.uppercaseChar() }
    }
    fun nutritionSections(a: ExplorerDetail, b: ExplorerDetail): NutritionSections {
        val source = nutrition(a,b)
        val names = source.map { it.label }.toSet()
        // Do not discard the general energy field. Move it below the fold only when
        // each product has a nonblank explicit energy field; raw values remain accessible.
        fun explicit(d: ExplorerDetail) = d.nutrients.availability == DetailAvailability.PRESENT &&
            listOf("energy-kcal", "energy-kj").any { key ->
                val matches = d.nutrients.items.filter { it.name == key }
                matches.size == 1 && !matches.single().per100g.isNullOrBlank()
            }
        val moveGeneral = explicit(a) && explicit(b)
        val (common, additional) = source.partition { it.label in commonOrder && !(it.label == "energy" && moveGeneral) }
        fun display(row: Row) = row.copy(label = pretty(row.label, names))
        return NutritionSections(common.sortedBy { commonOrder.indexOf(it.label) }.map(::display), additional.map(::display))
    }

}
