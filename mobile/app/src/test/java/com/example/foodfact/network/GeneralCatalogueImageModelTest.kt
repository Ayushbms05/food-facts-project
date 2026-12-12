package com.example.foodfact.network

import org.junit.Assert.*
import org.junit.Test

class GeneralCatalogueImageModelTest {
    private val gtin="05000169015285"
    private val url="https://images.openfoodfacts.org/images/products/500/016/901/5285/front_en.3.400.jpg"
    private fun image(source:String=url,digest:String=ReviewedImageContract.sha256(byteArrayOf(1,2,3)),record:Long=43):GeneralCatalogueImage=GeneralCatalogueImage.validated(record,gtin,"front_en",1,3,300,400,source,byteArrayOf(1,2,3),3,digest,"fixture",ReviewedImageContract.LICENCE,"https://world.openfoodfacts.org/product/5000169015285",ReviewedImageContract.NOTICE)
    @Test fun validatesIdentityAndDigest() {
        assertTrue(GeneralCatalogueImage.supported(43,gtin));assertFalse(GeneralCatalogueImage.supported(43,"bad"));assertEquals(300,image().width)
        for(call in listOf<()->GeneralCatalogueImage>({image(source="https://example.com/image")},{image(digest="0".repeat(64))},{image(record=0)})) {
            assertTrue(runCatching { call() }.isFailure)
        }
    }
    @Test fun cacheIsOriginBoundedAndCopiesBytes() {
        val a="https://mac.example.ts.net";val b="https://other.example.ts.net";CatalogueThumbnailMemory.clear()
        val image=image();image.jpeg()[0]=9;assertEquals(1,image.jpeg()[0].toInt());CatalogueThumbnailMemory.put(a,image)
        assertNotNull(CatalogueThumbnailMemory.get(a,43,gtin));assertNull(CatalogueThumbnailMemory.get(a,44,gtin));assertNull(CatalogueThumbnailMemory.get(b,43,gtin));assertNull(CatalogueThumbnailMemory.get(a,43,gtin))
        CatalogueThumbnailMemory.clear()
    }
    @Test fun automaticAttemptOnceAndExplicitRetry() {
        val attempt=DetailPhotoAttempt()
        assertTrue(attempt.claim(false)); assertFalse(attempt.claim(false))
        assertTrue(attempt.claim(true)); assertFalse(attempt.claim(false))
        attempt.reset(); assertTrue(attempt.claim(false)); assertFalse(attempt.claim(false))
    }
}
