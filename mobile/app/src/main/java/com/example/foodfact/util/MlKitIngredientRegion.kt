package com.example.foodfact.util

import com.google.mlkit.vision.text.Text

/** Adapter for the existing bundled Latin recognizer. No image or network I/O. */
internal object MlKitIngredientRegion {
    data class Inspection(val rawText: String, val result: IngredientRegion.Result,
        val region: OcrEnhancement.Region? = null, val alternative: String? = null)
    fun inspect(text: Text): Inspection {
        val lines=text.textBlocks.flatMap { block -> block.lines }.map { line ->
            IngredientRegion.Line(line.text, line.cornerPoints?.map {
                IngredientRegion.Point(it.x.toDouble(),it.y.toDouble())
            }.orEmpty())
        }
        var region: OcrEnhancement.Region? = null
        val result = IngredientRegion.select(lines) { points, height ->
            region = OcrEnhancement.Region(points, height)
        }
        return Inspection(text.text, result, region)
    }
}
