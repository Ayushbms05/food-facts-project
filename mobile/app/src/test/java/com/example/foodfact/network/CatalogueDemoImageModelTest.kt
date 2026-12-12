package com.example.foodfact.network
import org.junit.Test
import org.junit.Assert.*
class CatalogueDemoImageModelTest {
    @Test fun bothProducts() {
        assertEquals(152,DemoImageSpec.find(27,"05607047021262")!!.width)
        assertEquals(300,DemoImageSpec.find(43,"05000169015285")!!.width)
        assertNull(DemoImageSpec.find(27,"05000169015285"))
        assertNull(DemoImageSpec.find(44,"05000169015285"))
    }
    @Test fun invalidBytesRejected() {
        val spec=DemoImageSpec.find(43,"05000169015285")!!
        try { CatalogueDemoImage.validated(spec,byteArrayOf(1),1,spec.digest,"credit",ReviewedImageContract.LICENCE,spec.productUrl,ReviewedImageContract.NOTICE); fail("invalid bytes accepted") }
        catch (_: IllegalArgumentException) { }
    }
}
