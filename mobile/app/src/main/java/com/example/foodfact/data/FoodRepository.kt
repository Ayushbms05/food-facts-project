package com.example.foodfact.data

import kotlinx.coroutines.flow.Flow

/**
 * The only class the ViewModels talk to for storage. Every `suspend` function returns only after
 * Room has committed the write, and throws if it failed - callers use that to report success honestly.
 */
class FoodRepository(private val db: AppDatabase) {
    private val scanDao = db.scanDao()
    private val noteDao = db.ocrNoteDao()
    private val productDao = db.productDao()

    // ---- scans ----
    val scans: Flow<List<ScanRecord>> = scanDao.observeAll()
    fun observeScan(id: String): Flow<ScanRecord?> = scanDao.observeById(id)
    suspend fun saveScan(scan: ScanRecord) = scanDao.upsert(scan)
    suspend fun deleteScan(id: String) = scanDao.delete(id)
    suspend fun clearScans() = scanDao.clear()

    // ---- OCR notes ----
    val notes: Flow<List<OcrNote>> = noteDao.observeAll()
    suspend fun getNote(id: String): OcrNote? = noteDao.get(id)
    fun observeNote(id: String): Flow<OcrNote?> = noteDao.observeById(id)
    suspend fun saveNote(note: OcrNote) = noteDao.upsert(note)
    suspend fun deleteNote(id: String) = noteDao.delete(id)
    suspend fun clearNotes() = noteDao.clear()

    // ---- product drafts ----
    val products: Flow<List<SavedProduct>> = productDao.observeAll()
    suspend fun getProduct(id: String): SavedProduct? = productDao.get(id)
    suspend fun saveProduct(product: SavedProduct) = productDao.upsert(product)
    suspend fun attachCatalogue(id: String, gtin: String, name: String, ingredients: String,
        brand: String?, nova: Int?, savedAt: Long): Int =
        productDao.attachCatalogue(id, gtin, name, ingredients, brand, nova, savedAt)
    suspend fun setFavorite(id: String, favorite: Boolean) = productDao.setFavorite(id, favorite)
    suspend fun deleteProduct(id: String) = productDao.delete(id)
    suspend fun clearProducts() = productDao.clear()
}
