package com.example.foodfact.util

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.ColorMatrix
import android.graphics.ColorMatrixColorFilter
import android.graphics.ImageDecoder
import android.graphics.Paint
import android.graphics.Rect
import android.net.Uri
import android.os.Build
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.Text
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.TextRecognizer
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.withContext
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlin.coroutines.suspendCoroutine
import kotlin.math.*

/** All image processing stays on device. The initial draft is never replaced silently. */
object OcrRecognizer {
    suspend fun recognize(context: Context, imageUri: Uri): String = withContext(Dispatchers.IO) {
        val recognizer = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
        try { read(recognizer, InputImage.fromFilePath(context.applicationContext, imageUri)).text.trim() }
        finally { recognizer.close() }
    }

    // Wait for the native task to finish before releasing its bitmap/recognizer, even on cancellation.
    private suspend fun read(recognizer: TextRecognizer, image: InputImage): Text =
        withContext(NonCancellable) {
            suspendCoroutine { continuation ->
                recognizer.process(image).addOnSuccessListener { continuation.resume(it) }
                    .addOnFailureListener { continuation.resumeWithException(it) }
                    .addOnCanceledListener { continuation.resumeWithException(CancellationException("OCR task cancelled")) }
            }
        }

    internal suspend fun recognizeIngredients(context: Context, imageUri: Uri): MlKitIngredientRegion.Inspection = withContext(Dispatchers.IO) {
        val recognizer = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
        var bitmap: Bitmap? = null
        try {
            // Use one upright bitmap for both passes; ImageDecoder applies encoded orientation.
            if (Build.VERSION.SDK_INT >= 28) {
                bitmap = try { decode(context, imageUri) } catch (e: CancellationException) { throw e }
                    catch (_: Exception) { null }
            }
            val source = bitmap
            val first = MlKitIngredientRegion.inspect(read(recognizer,
                if (source != null) InputImage.fromBitmap(source,0)
                else InputImage.fromFilePath(context.applicationContext,imageUri)))
            currentCoroutineContext().ensureActive()
            val candidate = first.result as? IngredientRegion.Result.Candidate
            val region = first.region
            if (source == null || candidate == null || region == null) return@withContext first
            val crop = OcrEnhancement.crop(region,source.width,source.height) ?: return@withContext first
            var enhanced: Bitmap? = null
            try {
                val output = enhance(source,crop)
                enhanced = output
                val second = MlKitIngredientRegion.inspect(read(recognizer,InputImage.fromBitmap(output,0)))
                currentCoroutineContext().ensureActive()
                val alternative = (second.result as? IngredientRegion.Result.Candidate)?.text
                    ?.let { OcrEnhancement.alternative(candidate.text,it) }
                first.copy(alternative=alternative)
            } catch (e: CancellationException) { throw e }
            catch (_: Exception) { first }
            finally { enhanced?.recycle() }
        } finally {
            recognizer.close()
            bitmap?.recycle()
        }
    }

    @android.annotation.TargetApi(28)
    private fun decode(context: Context, uri: Uri): Bitmap = ImageDecoder.decodeBitmap(
        ImageDecoder.createSource(context.contentResolver,uri)) { decoder, info, _ ->
        decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
        val w=info.size.width; val h=info.size.height
        val scale=min(1.0,min(4096.0/max(w,h),sqrt(12_000_000.0/(w.toDouble()*h))))
        if (scale < 1) decoder.setTargetSize(max(1,(w*scale).toInt()),max(1,(h*scale).toInt()))
    }

    private fun enhance(source: Bitmap, crop: OcrEnhancement.Crop): Bitmap {
        // Mild grayscale/contrast and bounded bilinear resampling; no destructive thresholding.
        val scale=min(2.0,min(2400.0/max(crop.width,crop.height),sqrt(4_000_000.0/(crop.width.toDouble()*crop.height))))
        val w=max(1,(crop.width*scale).roundToInt()); val h=max(1,(crop.height*scale).roundToInt())
        val out=Bitmap.createBitmap(w,h,Bitmap.Config.ARGB_8888)
        try {
            val gray=ColorMatrix().apply { setSaturation(0f) }
            val contrast=ColorMatrix(floatArrayOf(1.15f,0f,0f,0f,-19.2f, 0f,1.15f,0f,0f,-19.2f,
                0f,0f,1.15f,0f,-19.2f, 0f,0f,0f,1f,0f))
            gray.postConcat(contrast)
            val paint=Paint(Paint.FILTER_BITMAP_FLAG).apply { colorFilter=ColorMatrixColorFilter(gray) }
            Canvas(out).apply {
                drawColor(android.graphics.Color.WHITE)
                drawBitmap(source,Rect(crop.left,crop.top,crop.right,crop.bottom),Rect(0,0,w,h),paint)
            }
            return out
        } catch (e: Exception) { out.recycle(); throw e }
    }
}
