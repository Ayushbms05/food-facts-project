package com.example.foodfacts.ui

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import com.example.foodfacts.data.local.ScanRepository
import com.example.foodfacts.data.local.OcrNoteRepository
import com.example.foodfacts.data.model.GtinValidator
import com.example.foodfacts.data.model.ScanRecord
import com.example.foodfacts.data.model.OcrNote

class FoodFactsViewModel(
    private val repository: ScanRepository,
    private val ocrRepository: OcrNoteRepository
) : ViewModel() {
    var scans: List<ScanRecord> by mutableStateOf(repository.load())
        private set
    var ocrNotes: List<OcrNote> by mutableStateOf(ocrRepository.load())
        private set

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

    /** Creates a new note, or updates an existing note without changing its original OCR text. */
    fun saveOcrNote(original: String, reviewed: String, source: String, existingId: String?): String? {
        val cleanReviewed = reviewed.trim().take(12000)
        if (cleanReviewed.isEmpty()) return null
        val current = ocrNotes.firstOrNull { it.id == existingId }
        val note = if (current != null) {
            current.copy(reviewedText = cleanReviewed)
        } else {
            OcrNote(originalText = original.take(12000), reviewedText = cleanReviewed, inputSource = source)
        }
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
}
