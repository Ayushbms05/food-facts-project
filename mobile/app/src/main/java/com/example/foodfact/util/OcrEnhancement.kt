package com.example.foodfact.util

import kotlin.math.*

/** Pure geometry and conservative comparison; never a calibrated accuracy estimate. */
internal object OcrEnhancement {
    data class Region(val points: List<IngredientRegion.Point>, val lineHeight: Double)
    data class Crop(val left: Int, val top: Int, val right: Int, val bottom: Int) {
        val width get() = right-left
        val height get() = bottom-top
    }
    fun crop(region: Region, width: Int, height: Int): Crop? {
        if (width <= 0 || height <= 0 || region.points.isEmpty() ||
            !region.lineHeight.isFinite() || region.lineHeight <= 0 ||
            region.points.any { !it.x.isFinite() || !it.y.isFinite() }) return null
        val p = region.points
        // Includes both recognized headings, with margin to avoid clipping tilted characters.
        val margin = max(8.0, region.lineHeight * 0.65)
        val l = floor(p.minOf { it.x } - margin).coerceIn(0.0,width.toDouble()).toInt()
        val t = floor(p.minOf { it.y } - margin).coerceIn(0.0,height.toDouble()).toInt()
        val r = ceil(p.maxOf { it.x } + margin).coerceIn(0.0,width.toDouble()).toInt()
        val b = ceil(p.maxOf { it.y } + margin).coerceIn(0.0,height.toDouble()).toInt()
        val c = Crop(l,t,r,b)
        if (c.width < 48 || c.height < 48 || c.width.toLong()*c.height > width.toLong()*height*0.85) return null
        return c
    }
    private val words = Regex("[\\p{L}\\p{N}]+")
    private val numbers = Regex("[0-9]+(?:[.,][0-9]+)?%?")
    private fun tokens(text: String) = words.findAll(text.lowercase(java.util.Locale.ROOT)).map { it.value }.toList()
    fun alternative(first: String, second: String): String? {
        if (second.isBlank() || second.length > 8000 || first.length > 8000 || first.trim() == second.trim()) return null
        val a=tokens(first); val b=tokens(second)
        if (a.isEmpty() || b.size != a.size || a.size > 1500) return null
        if (numbers.findAll(first).map { it.value }.toList() != numbers.findAll(second).map { it.value }.toList()) return null
        // Allow only a small number of changed tokens, in the same order. Not proof of correctness.
        val changed=a.zip(b).count { (x,y) -> x!=y }
        if (changed > max(1, a.size/5)) return null
        return second.trim()
    }
}
