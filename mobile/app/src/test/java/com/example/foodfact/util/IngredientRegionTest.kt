package com.example.foodfact.util

import org.junit.Test

class IngredientRegionTest {
    @Test fun spatialCases() {
        check(IngredientRegionCases.run() == 13)
    }
}
