package com.example.foodfact

import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.example.foodfact.data.AppDatabase
import com.example.foodfact.data.EntryMethod
import com.example.foodfact.data.FoodRepository
import com.example.foodfact.data.OcrNote
import com.example.foodfact.data.OcrSource
import com.example.foodfact.data.SavedProduct
import com.example.foodfact.data.ScanRecord
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith

/** Runs on a device/emulator against a real (in-memory) Room database: save, read, update, delete. */
@RunWith(AndroidJUnit4::class)
class FoodRepositoryTest {
    private lateinit var db: AppDatabase
    private lateinit var repository: FoodRepository

    @Before fun createDatabase() {
        db = Room.inMemoryDatabaseBuilder(ApplicationProvider.getApplicationContext(), AppDatabase::class.java).build()
        repository = FoodRepository(db)
    }

    @After fun closeDatabase() { db.close() }

    @Test fun productSaveReadUpdateDelete() = runBlocking {
        val product = SavedProduct(name = "Muesli", gtin14 = "00036000291452", ingredients = "oats, raisins")
        repository.saveProduct(product)

        val saved = repository.getProduct(product.id)
        assertNotNull(saved)
        assertEquals("00036000291452", saved!!.gtin14)            // leading zeros survive the round trip
        assertEquals(1, repository.products.first().size)

        repository.saveProduct(saved.copy(name = "Muesli XL", updatedAt = saved.updatedAt + 1))
        assertEquals("Muesli XL", repository.getProduct(product.id)!!.name)
        assertEquals(1, repository.products.first().size)          // same id => update, not a duplicate

        repository.setFavorite(product.id, true)
        assertTrue(repository.getProduct(product.id)!!.favorite)

        repository.deleteProduct(product.id)
        assertNull(repository.getProduct(product.id))
        assertTrue(repository.products.first().isEmpty())
    }

    @Test fun favoriteProductsAreListedFirst() = runBlocking {
        val a = SavedProduct(name = "A", updatedAt = 3, createdAt = 3)
        val b = SavedProduct(name = "B", updatedAt = 1, createdAt = 1, favorite = true)
        repository.saveProduct(a)
        repository.saveProduct(b)
        assertEquals(listOf("B", "A"), repository.products.first().map { it.name })
    }

    @Test fun scanSaveObserveDelete() = runBlocking {
        val scan = ScanRecord(originalBarcode = "036000291452", gtin14 = "00036000291452", entryMethod = EntryMethod.MANUAL)
        repository.saveScan(scan)
        assertEquals("036000291452", repository.observeScan(scan.id).first()!!.originalBarcode)
        repository.deleteScan(scan.id)
        assertNull(repository.observeScan(scan.id).first())
    }

    @Test fun noteSaveUpdateDeleteKeepsOriginalAndReviewedSeparate() = runBlocking {
        val note = OcrNote(originalText = "wheat flour, sa1t", reviewedText = "wheat flour, salt", inputSource = OcrSource.GALLERY)
        repository.saveNote(note)
        repository.saveNote(note.copy(reviewedText = "wheat flour, salt, sugar", updatedAt = note.updatedAt + 5))

        val loaded = repository.getNote(note.id)!!
        assertEquals("wheat flour, sa1t", loaded.originalText)       // OCR output untouched
        assertEquals("wheat flour, salt, sugar", loaded.reviewedText)
        assertEquals(1, repository.notes.first().size)

        repository.deleteNote(note.id)
        assertNull(repository.getNote(note.id))
    }

    @Test fun everyRecordIsReturned_notJustTheNewest() = runBlocking {
        repeat(150) { i ->
            repository.saveNote(OcrNote(originalText = "o$i", reviewedText = "r$i", inputSource = OcrSource.MANUAL, createdAt = i.toLong()))
            repository.saveScan(ScanRecord(originalBarcode = "$i", gtin14 = "00000000000000", entryMethod = EntryMethod.MANUAL, scannedAt = i.toLong()))
        }
        assertEquals(150, repository.notes.first().size)
        assertEquals(150, repository.scans.first().size)
    }

    @Test fun clearActionsAreIndependent() = runBlocking {
        repository.saveScan(ScanRecord(originalBarcode = "1", gtin14 = "1", entryMethod = EntryMethod.CAMERA))
        repository.saveNote(OcrNote(originalText = "a", reviewedText = "a", inputSource = OcrSource.MANUAL))
        repository.saveProduct(SavedProduct(name = "P"))

        repository.clearScans()
        assertTrue(repository.scans.first().isEmpty())
        assertEquals(1, repository.notes.first().size)
        assertEquals(1, repository.products.first().size)

        repository.clearNotes()
        assertTrue(repository.notes.first().isEmpty())
        assertEquals(1, repository.products.first().size)

        repository.clearProducts()
        assertTrue(repository.products.first().isEmpty())
    }

    /** A failed write must throw, so the ViewModel can keep the form open and show an error instead of "saved". */
    @Test fun writeToClosedDatabaseThrows() = runBlocking {
        db.close()
        try {
            repository.saveProduct(SavedProduct(name = "Will fail"))
            fail("Expected the write to fail")
        } catch (expected: Exception) {
            assertFalse(expected.message.isNullOrEmpty() && expected.javaClass.simpleName.isEmpty())
        }
    }
}
