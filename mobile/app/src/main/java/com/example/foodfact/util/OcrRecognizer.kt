package com.example.foodfact.util

import android.content.Context
import android.net.Uri
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

/** On-device text recognition with ML Kit. The photo never leaves the phone. */
object OcrRecognizer {
    /** Returns the recognized text ("" if the image has none). Throws if the image cannot be read. */
    suspend fun recognize(context: Context, imageUri: Uri): String = withContext(Dispatchers.IO) {
        val image = InputImage.fromFilePath(context.applicationContext, imageUri)
        val recognizer = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
        try {
            suspendCancellableCoroutine { continuation ->
                recognizer.process(image)
                    .addOnSuccessListener { continuation.resume(it.text.trim()) }
                    .addOnFailureListener { continuation.resumeWithException(it) }
            }
        } finally {
            recognizer.close()   // always release the native recognizer
        }
    }
}
