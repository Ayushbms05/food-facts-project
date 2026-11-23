package com.example.foodfacts.domain

import com.example.foodfacts.data.model.SavedProduct

/** Transparent text-list comparison, not nutrition or health classification. */
data class IngredientDifference(
    val shared: List<String>,
    val onlyFirst: List<String>,
    val onlySecond: List<String>
)

object IngredientComparison {
    fun split(text: String): List<String> {
        val tokens = mutableListOf<String>()
        val next = StringBuilder()
        var parenthesesDepth = 0
        fun flush() {
            val cleaned = next.toString()
                .replace(Regex("^\\s*ingredients?\\s*:\\s*", RegexOption.IGNORE_CASE), "")
                .trim().trim('.', ';', ':')
            if (cleaned.isNotBlank()) tokens.add(cleaned)
            next.clear()
        }
        for (ch in text) {
            when (ch) {
                '(' -> { parenthesesDepth++; next.append(ch) }
                ')' -> { if (parenthesesDepth > 0) parenthesesDepth--; next.append(ch) }
                ',', ';', '\n' -> if (parenthesesDepth == 0) flush() else next.append(ch)
                else -> next.append(ch)
            }
        }
        flush()
        return tokens.distinctBy { normalize(it) }
    }

    fun compare(first: SavedProduct, second: SavedProduct): IngredientDifference {
        val a = split(first.ingredients)
        val b = split(second.ingredients)
        val bKeys = b.map(::normalize).toSet()
        val aKeys = a.map(::normalize).toSet()
        return IngredientDifference(
            shared = a.filter { normalize(it) in bKeys },
            onlyFirst = a.filter { normalize(it) !in bKeys },
            onlySecond = b.filter { normalize(it) !in aKeys }
        )
    }

    private fun normalize(s: String) = s.trim().lowercase().replace(Regex("\\s+"), " ")
}
