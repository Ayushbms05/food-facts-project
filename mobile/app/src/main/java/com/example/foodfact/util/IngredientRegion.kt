package com.example.foodfact.util

import kotlin.math.*

/** Geometry-only pilot. A candidate is NOT a completeness or accuracy guarantee. */
internal object IngredientRegion {
    data class Point(val x: Double, val y: Double)
    data class Line(val text: String, val corners: List<Point>)
    sealed class Result {
        data class Candidate(val text: String) : Result()
        data class NeedsReview(val reason: String) : Result()
    }
    private data class Box(val text: String, val l: Double, val t: Double, val r: Double, val b: Double, val corners: List<Point>) {
        val width get() = r-l
        val height get() = b-t
        val cy get() = (t+b)/2
    }
    private val heading = Regex("^ingredients?(?:\\s*\\([^)]*\\))?\\s*[:：-]\\s*(.*)$", RegexOption.IGNORE_CASE)
    private val headingOnly = Regex("^ingredients?$", RegexOption.IGNORE_CASE)
    private val endHeading = Regex("^(?:storage(?: information| instructions| conditions)?|nutritional? information|nutrition facts|nutrition table|manufacturer details|manufactured by|packed by|marketed by|allergen(?: information| advice| declaration| warning)?|directions for use|preparation instructions|best before|net weight|trademarks?\\s+are\\s+owned\\s+by(?:\\s+or\\s+licensed\\s+to)?)(?:\\s*[:：-].*|\\s*)$", RegexOption.IGNORE_CASE)
    private fun start(text: String): String? = when {
        headingOnly.matches(text) -> ""
        else -> heading.matchEntire(text)?.groupValues?.get(1)
    }
    private fun fail(reason: String) = Result.NeedsReview(reason)
    private fun median(xs: List<Double>): Double = xs.sorted().let { s -> (s[(s.size-1)/2]+s[s.size/2])/2 }
    private fun overlap(a: Box,b: Box): Double = min(a.r,b.r)-max(a.l,b.l)
    // Narrow inline labels often contain sideways text and a boxed advisory instead
    // of a conventional section heading. Keep this path bounded by an explicit warning.
    private fun advisoryText(s: String) = s.trim().trim('"','“','”','‘','’','\'').trim()
        .replace(Regex("\\s+"), " ").uppercase(java.util.Locale.ROOT)
    private fun hasAdvisory(lines: List<Line>): Boolean {
        val texts=lines.map { advisoryText(it.text) }
        return "CONTAINS CAFFEINE" in texts || ("CONTAINS" in texts && "CAFFEINE" in texts)
    }
    private fun lineAngle(line: Line): Double {
        val a=line.corners[0]; val b=line.corners[1]
        return atan2(b.y-a.y,b.x-a.x)
    }
    private fun compactInline(lines: List<Line>, anchor: Line, onRegion: ((List<Point>, Double) -> Unit)?): Result {
        val angle=lineAngle(anchor)
        if (abs(angle)>PI/6) return fail("large_rotation")
        val co=cos(angle); val si=sin(angle)
        fun box(line: Line): Box {
            val p=line.corners.map { Point(it.x*co+it.y*si,-it.x*si+it.y*co) }
            return Box(line.text.trim(),p.minOf{it.x},p.minOf{it.y},p.maxOf{it.x},p.maxOf{it.y},line.corners)
        }
        val h=box(anchor)
        if (h.height<=0 || h.width<2*h.height) return fail("invalid_geometry")
        val unit=h.height
        val laneL=h.l-unit*.8; val laneR=h.r+unit*1.5
        val below=lines.filter { it!==anchor }.map { it to box(it) }.filter { (_,b) ->
            b.cy>h.cy && b.r>laneL && b.l<laneR
        }.sortedBy { it.second.cy }
        val parallel=below.filter { (line,_) -> abs(lineAngle(line)-angle)<=PI/9 }
        val warnings=mutableListOf<Pair<Int,Int>>()
        for (i in parallel.indices) {
            val b=parallel[i].second
            if (b.l<laneL || b.r>laneR) continue
            when(advisoryText(b.text)) {
                "CONTAINS CAFFEINE" -> warnings.add(i to i)
                "CONTAINS" -> {
                    val c=parallel.getOrNull(i+1)?.second ?: continue
                    if (advisoryText(c.text)=="CAFFEINE" && c.l>=laneL && c.r<=laneR &&
                        c.cy-b.cy>=.45*min(b.height,c.height) && c.t-b.b<=2*max(b.height,c.height) &&
                        overlap(b,c)>=.35*min(b.width,c.width)) warnings.add(i to i+1)
                }
            }
        }
        if (warnings.size!=1) return fail("missing_or_ambiguous_local_advisory")
        val (stop,warningEnd)=warnings.single()
        val body=parallel.take(stop).map{it.second}
        // Reject intrusive or rotated text in the selected area rather than silently omit it.
        val end=parallel[warningEnd].second
        if (below.any { (line,b) -> b.cy<=end.cy && abs(lineAngle(line)-angle)>PI/9 &&
            min(b.r,h.r)-max(b.l,h.l)>.2*min(b.width,h.width) }) return fail("ambiguous_local_rotation")
        if (body.any { it.width<=0 || it.height<=0 || it.l<laneL || it.r>laneR ||
                abs(it.l-h.l)>unit*1.25 || overlap(h,it)<.45*min(h.width,it.width) ||
                endHeading.matches(it.text) || advisoryText(it.text).startsWith("CONTAINS ") }) return fail("ambiguous_local_column")
        val boundary=parallel[stop].second
        val section=listOf(h)+body+listOf(boundary)
        for ((a,b) in section.zipWithNext()) {
            if (b.cy-a.cy<.45*min(a.height,b.height)) return fail("ambiguous_row_order")
            if (b.t-a.b>2.5*unit) return fail("large_section_gap")
        }
        val text=(listOf(start(h.text).orEmpty())+body.map{it.text}).joinToString("\n")
        // A split warning is included in the crop so the focused pass can locate the boundary too.
        if (text.isBlank()) return fail("empty_ingredients")
        onRegion?.invoke((listOf(h)+body+parallel.subList(stop,warningEnd+1).map{it.second}).flatMap{it.corners},unit)
        return Result.Candidate(text)
    }
    fun select(input: List<Line>, onRegion: ((List<Point>, Double) -> Unit)? = null): Result {
        val lines = input.filter { it.text.isNotBlank() }
        if (lines.isEmpty()) return fail("no_text")
        if (lines.any { it.corners.size != 4 || it.corners.any { p -> !p.x.isFinite() || !p.y.isFinite() } }) return fail("missing_geometry")
        // Unique inline anchor + explicit warning uses a local geometry path.
        // Never infer an endpoint from arbitrary text or a guessed ingredient list.
        val anchors=lines.filter { start(it.text.trim())!=null }
        if (anchors.size==1 && !start(anchors.single().text.trim()).isNullOrBlank() && hasAdvisory(lines)) {
            return compactInline(lines,anchors.single(),onRegion)
        }
        // ML Kit orders corners top-left, top-right, bottom-right, bottom-left.
        val angles = lines.mapNotNull { line ->
            val a=line.corners[0]; val b=line.corners[1]; val c=line.corners[3]
            val w=hypot(b.x-a.x,b.y-a.y); val h=hypot(c.x-a.x,c.y-a.y)
            if (w>=2.5*h && h>0) atan2(b.y-a.y,b.x-a.x) else null
        }
        val angle = if (angles.isEmpty()) 0.0 else median(angles)
        if (abs(angle)>PI/6) return fail("large_rotation")
        val co=cos(angle); val si=sin(angle)
        val boxes=lines.map { line ->
            val p=line.corners.map { Point(it.x*co+it.y*si, -it.x*si+it.y*co) }
            Box(line.text.trim(),p.minOf{it.x},p.minOf{it.y},p.maxOf{it.x},p.maxOf{it.y},line.corners)
        }.sortedBy { it.cy }
        if (boxes.any { it.width<=0 || it.height<=0 }) return fail("invalid_geometry")
        val starts=boxes.indices.filter { start(boxes[it].text)!=null }
        if (starts.size!=1) return fail("missing_or_multiple_ingredient_headings")
        val first=starts.single()
        val last=(first+1 until boxes.size).firstOrNull { endHeading.matches(boxes[it].text) }
            ?: return fail("missing_end_heading")
        val section=boxes.subList(first,last+1)
        val height=median(section.map{it.height})
        for ((a,b) in section.zipWithNext()) {
            // Rows which overlap in the reading direction may be columns or curved text.
            if (b.cy-a.cy < .45*min(a.height,b.height)) return fail("ambiguous_row_order")
            if (b.t-a.b > 3.5*height) return fail("large_section_gap")
        }
        val body=boxes.subList(first+1,last)
        if (body.zipWithNext().any { (a,b) -> overlap(a,b)<.15*min(a.width,b.width) }) return fail("ambiguous_columns")
        // Do not mistake a second column at a heading's height for an unrelated section.
        for (i in listOf(first,last)) {
            val h=boxes[i]
            if (boxes.indices.any { j -> j!=i && abs(boxes[j].cy-h.cy)<.45*min(boxes[j].height,h.height) }) return fail("ambiguous_heading_row")
        }
        val text=(listOfNotNull(start(boxes[first].text)?.takeIf{it.isNotBlank()}) + body.map{it.text}).joinToString("\n")
        if (text.isBlank()) return fail("empty_ingredients")
        onRegion?.invoke(section.flatMap { it.corners }, height)
        return Result.Candidate(text)
    }
}
