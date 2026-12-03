package com.example.foodfact.util
import org.junit.Test
import org.junit.Assert.assertTrue
class OcrEnhancementTest {
    @Test fun geometryAndComparison() { assertTrue(OcrEnhancementCases.run() >= 12) }
}
