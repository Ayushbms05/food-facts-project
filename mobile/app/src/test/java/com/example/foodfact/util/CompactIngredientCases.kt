package com.example.foodfact.util

import kotlin.math.*

internal object CompactIngredientCases {
    private fun line(s:String,x:Double,y:Double,w:Double=175.0,h:Double=12.0,deg:Double=0.0): IngredientRegion.Line {
        val a=deg*PI/180
        return IngredientRegion.Line(s,listOf(0.0 to 0.0,w to 0.0,w to h,0.0 to h).map { (xx,yy) ->
            IngredientRegion.Point(x+xx*cos(a)-yy*sin(a),y+xx*sin(a)+yy*cos(a)) })
    }
    private val body=listOf("INGREDIENTS: CARBONATED","WATER, SUGAR, ACIDITY","REGULATOR (338), CAFFEINE","(8.7 mg/100 g), COLOUR","(150d), FLAVOURS (NATURAL","FLAVOURING SUBSTANCES).")
    private val expected=(listOf("CARBONATED")+body.drop(1)).joinToString("\n")
    private val content=body.mapIndexed{i,s->line(s,240.0,100.0+i*16,if(i==0) 175.0 else 160.0)}
    private val split=listOf(line("“CONTAINS",248.0,200.0,145.0,23.0),line("CAFFEINE”",255.0,228.0,136.0,23.0))
    private val sides=listOf(line("Energy 100 kcal",40.0,124.0,120.0),line("CONTACT CONSUMER",435.0,255.0,160.0,10.0,-90.0),line("BASED ON 2000 kcal",220.0,260.0,170.0,10.0,-90.0),line("RECYCLE",450.0,275.0,65.0))
    fun run():Int {
        var n=0
        fun candidate(lines:List<IngredientRegion.Line>,text:String=expected) {
            check(IngredientRegion.select(lines)==IngredientRegion.Result.Candidate(text)) { IngredientRegion.select(lines).toString() }; n++
        }
        fun reject(lines:List<IngredientRegion.Line>) {
            check(IngredientRegion.select(lines) is IngredientRegion.Result.NeedsReview) { IngredientRegion.select(lines).toString() }; n++
        }
        candidate((content+split+sides).reversed())
        candidate(content+sides+line("\"CONTAINS CAFFEINE\"",243.0,202.0,170.0,20.0))
        candidate((content+split+sides).map { l -> IngredientRegion.Line(l.text,l.corners.map { p -> val a=-6*PI/180; IngredientRegion.Point(p.x*cos(a)-p.y*sin(a),p.x*sin(a)+p.y*cos(a)) }) })
        candidate(content+split+sides+line("BATCH NUMBER",241.0,280.0))
        reject(content+sides)
        reject(content+sides+split.take(1))
        reject(content+sides+listOf(line("CONTAINS CAFFEINE",470.0,200.0)))
        reject(content+split+sides+line("Ingredients: another",25.0,20.0))
        reject(content+split+sides+line("Unknown text",252.0,133.0,100.0))
        reject(content+split+sides+line("Unknown rotated",300.0,185.0,80.0,10.0,-90.0))
        reject(content.filterIndexed { i,_->i !in 1..3 }+split+sides)
        reject(content+split+sides+line("Energy",410.0,155.0,80.0))
        var bounds:List<IngredientRegion.Point>?=null
        check(IngredientRegion.select(content+split+sides){p,_->bounds=p}==IngredientRegion.Result.Candidate(expected))
        check(bounds!!.size==32 && bounds!!.maxOf{it.y}==251.0 && bounds!!.minOf{it.x}==240.0); n++
        return n
    }
}
