package com.example.foodfact.util

import android.content.Context
import android.net.Uri
import androidx.core.content.FileProvider
import java.io.File

/**
 * Temporary label photos taken with the system camera. They live in the app's private cache folder
 * (shared with the camera app only through a FileProvider URI) and are deleted right after OCR.
 * Photos picked from the gallery are never copied or deleted.
 */
object PhotoFiles {
    private fun dir(context: Context) = File(context.cacheDir, "ocr_images").apply { mkdirs() }

    fun newPhotoFile(context: Context): File = File.createTempFile("label_", ".jpg", dir(context))

    fun uriFor(context: Context, file: File): Uri =
        FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", file)

    /** Removes leftovers (e.g. from a crash), keeping only the photo a camera app may still be writing. */
    fun deleteAllExcept(context: Context, keepPath: String?) {
        dir(context).listFiles()?.forEach { if (it.absolutePath != keepPath) it.delete() }
    }
}
