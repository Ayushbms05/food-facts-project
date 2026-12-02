package com.example.foodfact.data

import androidx.room.Entity
import androidx.room.PrimaryKey
import java.util.UUID

/**
 * The three kinds of records the app stores. Every id is a random UUID string created
 * up-front, so saving the same object twice replaces it instead of making a duplicate.
 * Barcodes are Strings (never numbers) so leading zeros survive.
 */

/** One barcode scan (camera or typed in). */
@Entity(tableName = "scans")
data class ScanRecord(
    @PrimaryKey val id: String = UUID.randomUUID().toString(),
    val originalBarcode: String,   // exactly what was scanned/typed (trimmed)
    val gtin14: String,            // normalized, always 14 digits
    val entryMethod: String,       // EntryMethod.CAMERA or EntryMethod.MANUAL
    val scannedAt: Long = System.currentTimeMillis()
)

/** A label-photo OCR result. originalText is what ML Kit read; reviewedText is what the user edited. */
@Entity(tableName = "ocr_notes")
data class OcrNote(
    @PrimaryKey val id: String = UUID.randomUUID().toString(),
    val originalText: String,
    val reviewedText: String,
    val inputSource: String,       // OcrSource.CAMERA / GALLERY / MANUAL
    val createdAt: Long = System.currentTimeMillis(),
    val updatedAt: Long = createdAt,
    val analysisNova: Int? = null,
    val analysisConfidence: Double? = null,
    val analysisScore1: Double? = null,
    val analysisScore2: Double? = null,
    val analysisScore3: Double? = null,
    val analysisScore4: Double? = null,
    val analysisSource: String? = null,
    val analysisModel: String? = null,
    val analysisAt: Long? = null
)
/** A locally saved product draft. gtin14 is "" when the product has no barcode. */
@Entity(tableName = "products")
data class SavedProduct(
    @PrimaryKey val id: String = UUID.randomUUID().toString(),
    val name: String,
    val gtin14: String = "",
    val ingredients: String = "",
    val inputSource: String = ProductSource.MANUAL,
    val favorite: Boolean = false,
    val createdAt: Long = System.currentTimeMillis(),
    val updatedAt: Long = createdAt,
    val catalogueBrand: String? = null,
    val recordedNova: Int? = null,
    val catalogueSavedAt: Long? = null
)
object EntryMethod {
    const val CAMERA = "camera"
    const val MANUAL = "manual"
}

object OcrSource {
    const val CAMERA = "camera"
    const val GALLERY = "gallery"
    const val MANUAL = "manual"
}

object ProductSource {
    const val MANUAL = "manual"
    const val BARCODE = "barcode"
    const val OCR = "ocr_reviewed"
}
