package com.example.foodfact.util

import kotlin.math.*

internal object IngredientRegionCases {
    private fun line(s:String,y:Double,x:Double=30.0,w:Double=250.0,deg:Double=0.0): IngredientRegion.Line {
        val a=deg*PI/180
        return IngredientRegion.Line(s,listOf(x to y,x+w to y,x+w to y+12,x to y+12).map { (xx,yy) -> IngredientRegion.Point(xx*cos(a)-yy*sin(a),xx*sin(a)+yy*cos(a)) })
    }
    private val pilot = listOf("iam Flour (34%), Rice Flour (24%), Urad Flour, Tapioca Flour,", "Peanuts, Curry Leaves, Refined Palmolein oil, Puffed Rice,", "Red Chilli, Ajwain, Jeera, Garam Masala, Turmeric, Salt.", "*Garam másala: House blend of coriander seeds, cumin, mace,", "fennel, cloves, cardamom, nutmeg, Bay leaf, black pepper.")
    private fun example(deg:Double):List<IngredientRegion.Line> = (listOf(line("Manufactured by",20.0,deg=deg),line("Ingredients",60.0,85.0,100.0,deg)) + pilot.mapIndexed{i,s->line(s,80.0+i*18,deg=deg)} + listOf(line("Storage Information",174.0,70.0,170.0,deg),line("Keep cool",192.0,deg=deg),line("NUTRITIONAL INFORMATION",230.0,deg=deg))).reversed()
    fun run():Int {
        var n=0
        fun candidate(lines:List<IngredientRegion.Line>,expected:String) {
            check(IngredientRegion.select(lines)==IngredientRegion.Result.Candidate(expected)); n++
        }
        fun reject(lines:List<IngredientRegion.Line>,reason:String) {
            check(IngredientRegion.select(lines)==IngredientRegion.Result.NeedsReview(reason)) { "Expected $reason, got ${IngredientRegion.select(lines)}" }; n++
        }
        candidate(example(0.0),pilot.joinToString("\n"))
        candidate(example(-8.0),pilot.joinToString("\n"))
        candidate(listOf(line("Ingredients: Milk",10.0),line("Storage Information",30.0)),"Milk")
        reject(example(0.0).filterNot{it.text=="Ingredients"},"missing_or_multiple_ingredient_headings")
        reject(example(0.0)+line("Ingredients",250.0),"missing_or_multiple_ingredient_headings")
        reject(example(0.0).filterNot{it.text.contains("Information",true)},"missing_end_heading")
        reject(example(0.0)+line("Energy",80.0,400.0,50.0),"ambiguous_row_order")
        reject(listOf(line("Ingredients",10.0),line("Rice flour",90.0),line("Storage Information",110.0)),"large_section_gap")
        reject(listOf(line("Ingredients",10.0),line("Rice flour",30.0,30.0,80.0),line("Energy",50.0,400.0,50.0),line("Storage Information",70.0)),"ambiguous_columns")
        reject(listOf(line("Ingredients",10.0),line("Storage Information",30.0)),"empty_ingredients")
        reject(example(0.0)+IngredientRegion.Line("Unknown",emptyList()),"missing_geometry")
        reject(example(50.0),"large_rotation")

        reject(emptyList(),"no_text")

        // ENO: ingredient heading includes a serving qualifier.
        val eno = listOf(
            line("Dosage", 20.0),
            line("Ingredients (per 5 g Sachet): Powders-", 60.0),
            line("Svarjiksara (Shudh)-2.0 g.", 80.0),
            line("Nimbukamlam (Shushkam)-1.9 g.", 100.0),
            line("Jeera (Cuminum cyminum, Seed)-160 mg.", 120.0),
            line("Kala Jeera Oil-690 mg, Black Salt-100 mg.", 140.0),
            line("Ajwain (Trachyspermum ammi, Seed)-20 mg.", 160.0),
            line("Contains Sweetener-Sodium Saccharin.", 180.0),
            line("Colours and Flavours.", 200.0),
            line("Trademarks are owned by or licensed to", 230.0),
            line("the Haleon group of companies.", 250.0)
        )

        candidate(
            eno,
            listOf(
                "Powders-",
                "Svarjiksara (Shudh)-2.0 g.",
                "Nimbukamlam (Shushkam)-1.9 g.",
                "Jeera (Cuminum cyminum, Seed)-160 mg.",
                "Kala Jeera Oil-690 mg, Black Salt-100 mg.",
                "Ajwain (Trachyspermum ammi, Seed)-20 mg.",
                "Contains Sweetener-Sodium Saccharin.",
                "Colours and Flavours."
            ).joinToString("\n")
        )

        return n

    }
}
