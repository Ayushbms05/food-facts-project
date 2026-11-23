package com.example.foodfacts.ui

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import com.example.foodfacts.data.local.ScanRepository
import com.example.foodfacts.data.local.OcrNoteRepository
import com.example.foodfacts.data.local.SavedProductRepository
import com.example.foodfacts.data.model.GtinValidator
import com.example.foodfacts.data.model.ScanRecord
import com.example.foodfacts.data.model.OcrNote
import com.example.foodfacts.data.model.SavedProduct

class FoodFactsViewModel(
    private val repository: ScanRepository,
    private val ocrRepository: OcrNoteRepository,
    private val productRepository: SavedProductRepository
) : ViewModel() {
    var scans: List<ScanRecord> by mutableStateOf(repository.load())
        private set
    var ocrNotes: List<OcrNote> by mutableStateOf(ocrRepository.load())
        private set
    var savedProducts: List<SavedProduct> by mutableStateOf(emptyList())
        private set
    var savedProductsLoading by mutableStateOf(true)
        private set
    var productStorageError: String? by mutableStateOf(null)
        private set

    init { refreshProducts() }

    private fun refreshProducts() {
        savedProductsLoading = true
        productRepository.load { result ->
            savedProductsLoading = false
            result.onSuccess { savedProducts = it; productStorageError = null }
                .onFailure { productStorageError = it.localizedMessage ?: "Unable to read local database" }
        }
    }

    /** Returns a validation error, or null if the write was successfully scheduled. */
    fun saveProduct(id: String?, name: String, barcode: String, ingredients: String, source: String): String? {
        val cleanName = name.trim()
        if (cleanName.isEmpty()) return "Enter a product name."
        val cleanBarcode = barcode.trim()
        val gtin = if (cleanBarcode.isBlank()) "" else GtinValidator.normalize(cleanBarcode)
            ?: return "Invalid barcode. It must have 8, 12, 13 or 14 digits and pass the GTIN check digit."
        val previous = savedProducts.firstOrNull { it.id == id }
        val now = System.currentTimeMillis()
        val product = SavedProduct(
            id = previous?.id ?: java.util.UUID.randomUUID().toString(),
            name = cleanName.take(120),
            gtin14 = gtin,
            ingredients = ingredients.trim().take(12000),
            inputSource = if (source == "ocr_reviewed") "ocr_reviewed" else "manual",
            favorite = previous?.favorite ?: false,
            createdAt = previous?.createdAt ?: now,
            updatedAt = now
        )
        productRepository.upsert(product) { result ->
            result.onSuccess { refreshProducts() }
                .onFailure { productStorageError = it.localizedMessage ?: "Unable to save product" }
        }
        return null
    }

    fun toggleFavoriteProduct(id: String) {
        val previous = savedProducts.firstOrNull { it.id == id } ?: return
        productRepository.upsert(previous.copy(favorite = !previous.favorite, updatedAt = System.currentTimeMillis())) { result ->
            result.onSuccess { refreshProducts() }
                .onFailure { productStorageError = it.localizedMessage ?: "Unable to update favorite" }
        }
    }

    fun deleteProduct(id: String) {
        productRepository.delete(id) { result ->
            result.onSuccess { refreshProducts() }
                .onFailure { productStorageError = it.localizedMessage ?: "Unable to delete product" }
        }
    }

    fun clearProducts() {
        productRepository.clear { result ->
            result.onSuccess { refreshProducts() }
                .onFailure { productStorageError = it.localizedMessage ?: "Unable to clear products" }
        }
    }

    // Existing Phase 1 and Phase 2 features remain unchanged and are NOT migrated here.
    fun recordBarcode(barcode: String, source: String): String? {
        val gtin = GtinValidator.normalize(barcode) ?: return null
        val record = ScanRecord(rawBarcode = barcode.trim(), gtin14 = gtin, source = source)
        scans = (listOf(record) + scans).take(500)
        repository.save(scans)
        return record.id
    }

    fun findScan(id: String): ScanRecord? = scans.firstOrNull { it.id == id }

    fun deleteScan(id: String) {
        scans = scans.filterNot { it.id == id }
        repository.save(scans)
    }

    fun clearHistory() {
        scans = emptyList()
        repository.clear()
    }

    fun saveOcrNote(original: String, reviewed: String, source: String, existingId: String?): String? {
        val cleanReviewed = reviewed.trim().take(12000)
        if (cleanReviewed.isEmpty()) return null
        val current = ocrNotes.firstOrNull { it.id == existingId }
        val note = if (current != null) current.copy(reviewedText = cleanReviewed)
        else OcrNote(originalText = original.take(12000), reviewedText = cleanReviewed, inputSource = source)
        ocrNotes = (listOf(note) + ocrNotes.filterNot { it.id == note.id }).take(100)
        ocrRepository.save(ocrNotes)
        return note.id
    }

    fun deleteOcrNote(id: String) {
        ocrNotes = ocrNotes.filterNot { it.id == id }
        ocrRepository.save(ocrNotes)
    }

    fun clearOcrNotes() {
        ocrNotes = emptyList()
        ocrRepository.clear()
    }

    override fun onCleared() {
        productRepository.close()
        super.onCleared()
    }
}
