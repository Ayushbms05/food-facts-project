package com.example.foodfact.util

/** Result of comparing two ingredient lists. Plain text comparison only - no health judgement. */
data class IngredientDifference(
    val shared: List<String>,
    val onlyFirst: List<String>,
    val onlySecond: List<String>
)

/** Pure Kotlin (no Android) so it can be unit tested. */
object IngredientComparison {

    /**
     * Splits "Ingredients: flour, nuts (almond, cashew), salt." into entries.
     * - Commas and semicolons separate entries, but NOT inside (...) or [...] (nesting is tracked).
     * - Line breaks count as ordinary spaces, because OCR text wraps in the middle of an ingredient
     *   ("whole wheat\nflour"). Put one ingredient per line only if you also end each with a comma.
     * - A leading "Ingredients:" label and trailing dots are removed; duplicates are dropped.
     */
    fun split(text: String): List<String> {
        val entries = mutableListOf<String>()
        val current = StringBuilder()
        var depth = 0

        fun flush() {
            val cleaned = current.toString()
                .replace(Regex("\\s+"), " ")
                .replace(Regex("^\\s*ingredients?\\s*:\\s*", RegexOption.IGNORE_CASE), "")
                .trim().trim('.', ';', ':', ',').trim()
            if (cleaned.isNotEmpty()) entries.add(cleaned)
            current.clear()
        }

        for (ch in text) {
            when {
                ch == '(' || ch == '[' -> { depth++; current.append(ch) }
                ch == ')' || ch == ']' -> { if (depth > 0) depth--; current.append(ch) }
                (ch == ',' || ch == ';') && depth == 0 -> flush()
                else -> current.append(ch)
            }
        }
        flush()
        return entries.distinctBy { normalize(it) }
    }

    /** Shared entries keep the first product's spelling. Matching ignores case and extra spaces. */
    fun compare(firstText: String, secondText: String): IngredientDifference {
        val first = split(firstText)
        val second = split(secondText)
        val firstKeys = first.map(::normalize).toSet()
        val secondKeys = second.map(::normalize).toSet()
        return IngredientDifference(
            shared = first.filter { normalize(it) in secondKeys },
            onlyFirst = first.filter { normalize(it) !in secondKeys },
            onlySecond = second.filter { normalize(it) !in firstKeys }
        )
    }

    private fun normalize(s: String) = s.trim().lowercase().replace(Regex("\\s+"), " ")
}
