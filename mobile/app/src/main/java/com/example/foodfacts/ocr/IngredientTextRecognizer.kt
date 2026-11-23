package com.example.foodfacts.ocr

import android.content.Context
import android.net.Uri
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions

/** On-device text recognition. Never sends the photo to BDA or the DL backend. */
object IngredientTextRecognizer {
    fun recognize(context: Context, imageUri: Uri, callback: (Result<String>) -> Unit) {
        val image = try {
            InputImage.fromFilePath(context, imageUri)
        } catch (error: Exception) {
            callback(Result.failure(error))
            return
        }
        val client = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
        client.process(image)
            .addOnSuccessListener { result -> callback(Result.success(result.text.trim())) }
            .addOnFailureListener { error -> callback(Result.failure(error)) }
            .addOnCompleteListener { client.close() }
    }
}
