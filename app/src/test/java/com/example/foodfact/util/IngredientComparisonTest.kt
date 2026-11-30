package com.example.foodfact.util

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class IngredientComparisonTest {
    @Test fun commasInsideParenthesesDoNotSplit() {
        assertEquals(
            listOf("Wheat flour", "nuts (almond, cashew)", "salt"),
            IngredientComparison.split("Ingredients: Wheat flour, nuts (almond, cashew), salt.")
        )
    }

    @Test fun nestedParenthesesStayInOneEntry() {
        assertEquals(
            listOf("Chocolate (cocoa mass, sugar, emulsifier (soy lecithin, E476))", "milk"),
            IngredientComparison.split("Chocolate (cocoa mass, sugar, emulsifier (soy lecithin, E476)), milk")
        )
    }

    @Test fun squareBracketsAlsoProtectCommas() {
        assertEquals(listOf("flour [wheat, barley]", "salt"), IngredientComparison.split("flour [wheat, barley], salt"))
    }

    @Test fun unbalancedClosingParenthesisDoesNotBreakSplitting() {
        assertEquals(listOf("sugar)", "salt"), IngredientComparison.split("sugar), salt"))
    }

    @Test fun lineBreaksInsideAnIngredientAreTreatedAsSpaces() {
        // OCR wraps long lines; "whole wheat\nflour" is ONE ingredient.
        assertEquals(listOf("whole wheat flour", "salt"), IngredientComparison.split("whole wheat\nflour,\nsalt"))
    }

    @Test fun semicolonsSplitToo() {
        assertEquals(listOf("a", "b", "c"), IngredientComparison.split("a; b, c"))
    }

    @Test fun duplicatesAndBlankEntriesAreDropped() {
        assertEquals(listOf("Salt", "sugar"), IngredientComparison.split("Salt, , SALT,  sugar ,"))
    }

    @Test fun emptyTextGivesNoEntries() = assertTrue(IngredientComparison.split("  \n ").isEmpty())

    @Test fun comparisonIgnoresCaseAndExtraSpaces() {
        val diff = IngredientComparison.compare(
            "Ingredients: Wheat   Flour, salt, cocoa (butter, mass)",
            "SALT, wheat flour, Milk, Cocoa (butter,  mass)"
        )
        // Shared entries use the first product's spelling; extra spaces (even inside brackets) are normalized.
        assertEquals(listOf("Wheat Flour", "salt", "cocoa (butter, mass)"), diff.shared)
        assertTrue(diff.onlyFirst.isEmpty())
        assertEquals(listOf("Milk"), diff.onlySecond)
    }

    @Test fun parenthesisContentsMustMatchToBeShared() {
        val diff = IngredientComparison.compare("nuts (almond, cashew), salt", "NUTS (ALMOND, CASHEW), sugar")
        assertEquals(listOf("nuts (almond, cashew)"), diff.shared)
        assertEquals(listOf("salt"), diff.onlyFirst)
        assertEquals(listOf("sugar"), diff.onlySecond)
    }
}
