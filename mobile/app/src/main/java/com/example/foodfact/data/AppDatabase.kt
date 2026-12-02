package com.example.foodfact.data

import android.content.Context
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import androidx.room.Room
import androidx.room.RoomDatabase
import androidx.room.migration.Migration
import androidx.sqlite.db.SupportSQLiteDatabase
import kotlinx.coroutines.flow.Flow

// Room runs `suspend` DAO functions off the main thread and Flow queries re-emit on every change.

@Dao
interface ScanDao {
    @Query("SELECT * FROM scans ORDER BY scannedAt DESC")
    fun observeAll(): Flow<List<ScanRecord>>

    @Query("SELECT * FROM scans WHERE id = :id")
    fun observeById(id: String): Flow<ScanRecord?>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(scan: ScanRecord)

    @Query("DELETE FROM scans WHERE id = :id")
    suspend fun delete(id: String)

    @Query("DELETE FROM scans")
    suspend fun clear()
}

@Dao
interface OcrNoteDao {
    @Query("SELECT * FROM ocr_notes ORDER BY updatedAt DESC")
    fun observeAll(): Flow<List<OcrNote>>

    @Query("SELECT * FROM ocr_notes WHERE id = :id")
    suspend fun get(id: String): OcrNote?

    @Query("SELECT * FROM ocr_notes WHERE id = :id")
    fun observeById(id: String): Flow<OcrNote?>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(note: OcrNote)

    @Query("DELETE FROM ocr_notes WHERE id = :id")
    suspend fun delete(id: String)

    @Query("DELETE FROM ocr_notes")
    suspend fun clear()
}

@Dao
interface ProductDao {
    // Favorites first, then most recently edited.
    @Query("SELECT * FROM products ORDER BY favorite DESC, updatedAt DESC")
    fun observeAll(): Flow<List<SavedProduct>>

    @Query("SELECT * FROM products WHERE id = :id")
    suspend fun get(id: String): SavedProduct?

    @Query("""UPDATE products SET catalogueBrand = :brand, recordedNova = :nova, catalogueSavedAt = :savedAt
        WHERE id = :id AND gtin14 = :gtin AND name = :name AND ingredients = :ingredients
        AND inputSource = 'barcode' AND catalogueSavedAt IS NULL""")
    suspend fun attachCatalogue(id: String, gtin: String, name: String, ingredients: String,
        brand: String?, nova: Int?, savedAt: Long): Int

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(product: SavedProduct)

    @Query("UPDATE products SET favorite = :favorite WHERE id = :id")
    suspend fun setFavorite(id: String, favorite: Boolean)

    @Query("DELETE FROM products WHERE id = :id")
    suspend fun delete(id: String)

    @Query("DELETE FROM products")
    suspend fun clear()
}

/**
 * Schema version 1. No earlier Room database exists for this app id, so there is nothing to migrate yet.
 * When you change a table: bump `version`, add a Migration to the builder, and commit the new
 * schema JSON file in app/schemas. We deliberately do NOT call fallbackToDestructiveMigration().
 */
@Database(
    entities = [ScanRecord::class, OcrNote::class, SavedProduct::class],
    version = 3,
    exportSchema = true
)
abstract class AppDatabase : RoomDatabase() {
    abstract fun scanDao(): ScanDao
    abstract fun ocrNoteDao(): OcrNoteDao
    abstract fun productDao(): ProductDao

    companion object {
        val MIGRATION_1_2 = object : Migration(1, 2) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL("ALTER TABLE ocr_notes ADD COLUMN analysisNova INTEGER")
                db.execSQL("ALTER TABLE ocr_notes ADD COLUMN analysisConfidence REAL")
                db.execSQL("ALTER TABLE ocr_notes ADD COLUMN analysisScore1 REAL")
                db.execSQL("ALTER TABLE ocr_notes ADD COLUMN analysisScore2 REAL")
                db.execSQL("ALTER TABLE ocr_notes ADD COLUMN analysisScore3 REAL")
                db.execSQL("ALTER TABLE ocr_notes ADD COLUMN analysisScore4 REAL")
                db.execSQL("ALTER TABLE ocr_notes ADD COLUMN analysisSource TEXT")
                db.execSQL("ALTER TABLE ocr_notes ADD COLUMN analysisModel TEXT")
                db.execSQL("ALTER TABLE ocr_notes ADD COLUMN analysisAt INTEGER")
            }
        }
        val MIGRATION_2_3 = object : Migration(2, 3) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL("ALTER TABLE products ADD COLUMN catalogueBrand TEXT")
                db.execSQL("ALTER TABLE products ADD COLUMN recordedNova INTEGER")
                db.execSQL("ALTER TABLE products ADD COLUMN catalogueSavedAt INTEGER")
            }
        }
        fun build(context: Context): AppDatabase =
            Room.databaseBuilder(context.applicationContext, AppDatabase::class.java, "foodfacts.db").addMigrations(MIGRATION_1_2, MIGRATION_2_3).build()
    }
}
