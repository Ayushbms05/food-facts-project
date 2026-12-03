package com.example.foodfact.util
internal object OcrEnhancementCases {
    fun run(): Int {
        var n=0
        fun test(ok:Boolean) { check(ok) { "Failed case ${n+1}" }; n++ }
        fun region(x:Double,y:Double,r:Double,b:Double,h:Double=20.0) = OcrEnhancement.Region(listOf(IngredientRegion.Point(x,y),IngredientRegion.Point(r,b)),h)
        test(OcrEnhancement.crop(region(100.0,200.0,500.0,400.0),800,900)==OcrEnhancement.Crop(87,187,513,413))
        test(OcrEnhancement.crop(region(-2.0,1.0,100.0,100.0),800,900)?.left==0)
        test(OcrEnhancement.crop(region(0.0,0.0,800.0,900.0),800,900)==null)
        test(OcrEnhancement.crop(region(1.0,1.0,2.0,2.0),800,900)==null)
        test(OcrEnhancement.crop(region(Double.NaN,1.0,90.0,90.0),800,900)==null)
        test(OcrEnhancement.crop(region(1.0,1.0,90.0,90.0,0.0),800,900)==null)
        val first="Gram Flour (34%), Rice Flour (24%), mace, black peppe"
        test(OcrEnhancement.alternative(first,first)==null)
        test(OcrEnhancement.alternative(first,first.replace("peppe","pepper"))!=null)
        test(OcrEnhancement.alternative(first,first.replace("34%","35%"))==null)
        test(OcrEnhancement.alternative(first,first.replace("mace, ",""))==null)
        test(OcrEnhancement.alternative(first,"water sugar oil salt cumin milk soy whey rice flour")==null)
        test(OcrEnhancement.alternative(first,"")==null)
        return n
    }
}
