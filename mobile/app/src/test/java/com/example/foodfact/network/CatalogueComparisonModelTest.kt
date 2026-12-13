package com.example.foodfact.network

import org.junit.Assert.*
import org.junit.Test

class CatalogueComparisonModelTest {
    private val a = ExplorerItem(27,"05607047021262","A","Brand A",4,false,false)
    private val b = ExplorerItem(43,"05000169015285","B","Brand B",1,false,false)
    private fun detail(item: ExplorerItem, nutrients: DetailList<ExplorerNutrient> = DetailList(DetailAvailability.MISSING)) = ExplorerDetail(
        item.recordId,item.gtin14,item.productName,item.brands,null,null,null,item.recordedNova,false,null,null,null,
        DetailList(DetailAvailability.MISSING),DetailList(DetailAvailability.EMPTY),DetailList(DetailAvailability.INVALID),DetailList(DetailAvailability.MISSING),nutrients,"not_linked",null)
    private fun nutrient(name: String, unit: String?, per100g: String?, serving: String? = null) = ExplorerNutrient(name,unit,null,per100g,serving,null,null,null,null)
    @Test fun selectionLimitAndToggle() {
        val s = CatalogueComparisonSelection()
        assertEquals(CatalogueComparisonSelection.Outcome.ADDED,s.toggle(a)); assertEquals(CatalogueComparisonSelection.Outcome.ADDED,s.toggle(b))
        assertEquals(CatalogueComparisonSelection.Outcome.FULL,s.toggle(ExplorerItem(99,"04976994206642","C",null,null,null,false)))
        assertEquals(listOf(a,b),s.items); assertEquals(CatalogueComparisonSelection.Outcome.REMOVED,s.toggle(a)); assertEquals(listOf(b),s.items)
        s.clear(); assertTrue(s.items.isEmpty())
    }
    @Test fun conflictsAndDuplicateIdentities() {
        val s = CatalogueComparisonSelection(); assertEquals(CatalogueComparisonSelection.Outcome.INVALID,s.toggle(a.copy(barcodeConflict=true)))
        assertEquals(CatalogueComparisonSelection.Outcome.INVALID,s.toggle(a.copy(gtin14="05607047021263")))
        s.toggle(a); assertEquals(CatalogueComparisonSelection.Outcome.INVALID,s.toggle(a.copy(recordId=99)))
        assertEquals(CatalogueComparisonSelection.Outcome.INVALID,s.toggle(b.copy(recordId=a.recordId)))
    }
    @Test fun rawUnitsAndNoServingSubstitution() {
        val rows = CatalogueComparisonFields.nutrition(detail(a,DetailList.of(listOf(nutrient("sodium","mg","120"),nutrient("fat","g",null,"1")))),
            detail(b,DetailList.of(listOf(nutrient("sodium","g","0.2"),nutrient("fat",null,"0"))))).associateBy { it.label }
        assertEquals("120 mg",rows.getValue("sodium").first); assertEquals("0.2 g",rows.getValue("sodium").second)
        assertEquals("100g field not recorded",rows.getValue("fat").first); assertEquals("0 (unit not recorded)",rows.getValue("fat").second)
    }
    @Test fun missingEmptyInvalidAndDuplicateRows() {
        val first = detail(a,DetailList.of(listOf(nutrient("protein","g","4"),nutrient("protein","g","5"))))
        val rows = CatalogueComparisonFields.nutrition(first,detail(b,DetailList(DetailAvailability.INVALID)))
        assertEquals("Multiple source entries; see product details",rows.single().first); assertEquals("Source data could not be read",rows.single().second)
        val tags = CatalogueComparisonFields.declarations(first,detail(b)).associateBy { it.label }
        assertEquals("No entries recorded",tags.getValue("Allergen tags").first); assertEquals("Source data could not be read",tags.getValue("Trace tags").first)
        assertEquals("Not recorded",tags.getValue("Additive tags").first)
    }
    @Test fun compactNutritionSectionsPreserveAllSourceRows() {
        val ns = DetailList.of(listOf(nutrient("energy-kcal","kcal","53"),nutrient("energy-kj","kJ","228"),nutrient("energy","kJ","228"),nutrient("protein","g","5.9"),nutrient("added-sugars","g","0"),nutrient("calcium","g","0.127")))
        val first = detail(a,ns); val second = detail(b,ns)
        val groups = CatalogueComparisonFields.nutritionSections(first,second)
        assertEquals(listOf("Energy (kcal field)","Energy (kJ field)","Protein"),groups.common.map { it.label })
        assertTrue(groups.additional.any { it.label == "Energy (general field)" && it.first == "228 kJ" })
        assertTrue(groups.additional.any { it.label == "Added sugars" && it.first == "0 g" })
        assertEquals(CatalogueComparisonFields.nutrition(first,second).size,groups.common.size+groups.additional.size)
    }
    @Test fun generalEnergyRemainsVisibleWhenExplicitMissingAndAliasesStaySeparate() {
        val first = detail(a,DetailList.of(listOf(nutrient("energy-kcal","kcal","53"),nutrient("protein","g","5"))))
        val second = detail(b,DetailList.of(listOf(nutrient("energy","kJ","157"),nutrient("proteins","g","3"))))
        val groups = CatalogueComparisonFields.nutritionSections(first,second)
        assertTrue(groups.common.any { it.label == "Energy (general field)" && it.second == "157 kJ" })
        assertTrue(groups.common.any { it.label == "Protein (protein field)" && it.second == "Not recorded" })
        assertTrue(groups.common.any { it.label == "Protein (proteins field)" && it.first == "Not recorded" })
    }

}
