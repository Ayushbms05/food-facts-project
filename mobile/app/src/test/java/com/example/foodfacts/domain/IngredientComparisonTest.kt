package com.example.foodfacts.domain

import com.example.foodfacts.data.model.SavedProduct
import org.junit.Assert.assertEquals
import org.junit.Test

class IngredientComparisonTest {
    @Test fun nestedCommasRemainOneIngredient() {
        assertEquals(listOf("Wheat flour", "nuts (almond, cashew)", "salt"),
            IngredientComparison.split("Ingredients: Wheat flour, nuts (almond, cashew), salt"))
    }

    @Test fun sharedAndDifferentAreComputedWithoutHealthClaims() {
        val a = SavedProduct(name = "A", ingredients = "Ingredients: flour, salt, cocoa")
        val b = SavedProduct(name = "B", ingredients = "SALT, milk, flour")
        val diff = IngredientComparison.compare(a, b)
        assertEquals(listOf("flour", "salt"), diff.shared)
        assertEquals(listOf("cocoa"), diff.onlyFirst)
        assertEquals(listOf("milk"), diff.onlySecond)
    }
}
