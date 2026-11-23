package com.example.foodfacts.ui.screens

import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import com.example.foodfacts.data.model.OcrNote
import com.example.foodfacts.ocr.IngredientTextRecognizer
import com.example.foodfacts.ui.components.*
import java.io.File

/** On-device OCR. Recognized text is editable; nothing is uploaded or predicted. */
@Composable
fun IngredientOcrScreen(
    notes: List<OcrNote>,
    onSaveNote: (String, String, String, String?) -> String?,
    onDeleteNote: (String) -> Unit,
    onCreateProductFromText: (String) -> Unit,
    onBack: () -> Unit
) {
    val context = LocalContext.current
    var originalText by remember { mutableStateOf("") }
    var reviewedText by remember { mutableStateOf("") }
    var source by remember { mutableStateOf("manual") }
    var currentId by remember { mutableStateOf<String?>(null) }
    var status by remember { mutableStateOf("Choose a label image to begin.") }
    var busy by remember { mutableStateOf(false) }
    var showOriginal by remember { mutableStateOf(false) }
    var deleteConfirmation by remember { mutableStateOf(false) }
    var pendingCameraUri by remember { mutableStateOf<Uri?>(null) }
    var pendingCameraFile by remember { mutableStateOf<File?>(null) }

    fun resetEditor() {
        originalText = ""
        reviewedText = ""
        source = "manual"
        currentId = null
        status = "Ready for a new label."
        showOriginal = false
    }

    fun processImage(uri: Uri, from: String, cameraFile: File? = null) {
        if (busy) return
        busy = true
        status = "Recognizing text on-device…"
        IngredientTextRecognizer.recognize(context, uri) { outcome ->
            cameraFile?.delete()  // Only our temporary app-cache photo; never delete gallery images.
            busy = false
            outcome.onSuccess { fullText ->
                currentId = null
                source = from
                originalText = fullText.take(12000)
                reviewedText = originalText
                status = if (fullText.isBlank()) {
                    "No text was detected. Try a clearer photo with the ingredients list in focus."
                } else if (fullText.length > 12000) {
                    "Text detected but limited to 12,000 characters. Check and correct it before saving."
                } else {
                    "Text recognized. Edit mistakes below, then save your reviewed text."
                }
            }.onFailure { error ->
                status = "OCR could not read that image: ${error.localizedMessage ?: "unknown error"}"
            }
        }
    }

    val takePicture = rememberLauncherForActivityResult(ActivityResultContracts.TakePicture()) { success ->
        val uri = pendingCameraUri
        val file = pendingCameraFile
        pendingCameraUri = null
        pendingCameraFile = null
        if (success && uri != null) processImage(uri, "camera", file)
        else {
            file?.delete()
            status = "Photo capture cancelled."
        }
    }
    val pickPhoto = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        if (uri != null) processImage(uri, "gallery")
        else status = "No photo selected."
    }

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp)
    ) {
        TextButton(onClick = onBack) { Text("← Back to FoodFacts") }
        PageHeader("Ingredient label reader", "On-device OCR • Review the recognized text before saving")
        Card(colors = CardDefaults.cardColors(containerColor = Mint), shape = RoundedCornerShape(24.dp)) {
            Column(Modifier.fillMaxWidth().padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("1. Choose a food-label image", style = MaterialTheme.typography.titleLarge)
                Text("Use a sharp photo with good lighting. Capture the ingredient list, not only the front of the packet.", color = SoftText)
                Button(
                    enabled = !busy,
                    modifier = Modifier.fillMaxWidth(),
                    onClick = {
                        try {
                            val directory = File(context.cacheDir, "ocr_images").apply { mkdirs() }
                            val file = File.createTempFile("label_", ".jpg", directory)
                            val uri = FileProvider.getUriForFile(
                                context, "${context.packageName}.fileprovider", file
                            )
                            pendingCameraFile = file
                            pendingCameraUri = uri
                            takePicture.launch(uri)
                        } catch (error: Exception) {
                            pendingCameraFile?.delete()
                            pendingCameraFile = null
                            pendingCameraUri = null
                            status = "Cannot open camera: ${error.localizedMessage ?: "unknown error"}. Check FileProvider in the manifest."
                        }
                    }
                ) { Text("Take ingredient photo") }
                OutlinedButton(
                    enabled = !busy,
                    modifier = Modifier.fillMaxWidth(),
                    onClick = {
                        pickPhoto.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
                    }
                ) { Text("Choose existing photo") }
                if (busy) LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
                Text(status, color = SoftText, style = MaterialTheme.typography.bodySmall)
            }
        }
        Text("2. Review ingredient text", style = MaterialTheme.typography.titleLarge)
        Text(
            "ML Kit recognizes printed text, but it may also capture nutrition tables or marketing words. Remove unrelated lines and correct OCR mistakes.",
            color = SoftText
        )
        OutlinedTextField(
            value = reviewedText,
            onValueChange = { reviewedText = it.take(12000) },
            modifier = Modifier.fillMaxWidth().heightIn(min = 180.dp),
            label = { Text("Reviewed label text") },
            placeholder = { Text("Recognized text appears here. You can edit it.") },
            minLines = 6,
            maxLines = 16,
            enabled = !busy
        )
        if (originalText.isNotBlank()) {
            TextButton(onClick = { showOriginal = !showOriginal }) {
                Text(if (showOriginal) "Hide original OCR text" else "Compare with original OCR text")
            }
            if (showOriginal) {
                Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
                    Text(originalText, Modifier.fillMaxWidth().padding(16.dp), style = MaterialTheme.typography.bodySmall)
                }
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Button(
                onClick = {
                    val savedId = onSaveNote(originalText, reviewedText, source, currentId)
                    if (savedId == null) status = "Nothing saved: reviewed text is empty."
                    else {
                        currentId = savedId
                        status = "Reviewed text saved locally. Open it again below at any time."
                    }
                },
                enabled = !busy && reviewedText.isNotBlank(),
                modifier = Modifier.weight(1f)
            ) { Text(if (currentId == null) "Save reviewed text" else "Update saved text") }
            OutlinedButton(onClick = { resetEditor() }, enabled = !busy) { Text("New") }
        }
        if (reviewedText.isNotBlank()) {
            OutlinedButton(onClick = { onCreateProductFromText(reviewedText) }, modifier = Modifier.fillMaxWidth()) {
                Text("Create product draft from reviewed text")
            }
        }
        if (currentId != null) {
            OutlinedButton(onClick = { deleteConfirmation = true }) { Text("Delete this OCR note") }
        }
        HorizontalDivider()
        Text("Saved OCR library (${notes.size})", style = MaterialTheme.typography.titleLarge)
        Text("The recognized and edited text stays on this device. Photos are not stored in this library.", color = SoftText, style = MaterialTheme.typography.bodySmall)
        if (notes.isEmpty()) {
            Text("No saved OCR notes yet.", color = SoftText)
        } else {
            notes.take(25).forEach { note ->
                Card(
                    modifier = Modifier.fillMaxWidth().clickable {
                        currentId = note.id
                        originalText = note.originalText
                        reviewedText = note.reviewedText
                        source = note.inputSource
                        status = "Opened saved note. You may edit and update it."
                        showOriginal = false
                    },
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)
                ) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                        Text(note.reviewedText.replace('\n', ' ').take(95), style = MaterialTheme.typography.bodyMedium)
                        Text("${note.inputSource} • ${formatScanTime(note.createdAt)}" +
                            if (note.wasEdited) " • Edited" else "", color = SoftText, style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
            if (notes.size > 25) Text("Showing the 25 most recent of ${notes.size} notes.", color = SoftText)
        }
        Spacer(Modifier.height(16.dp))
    }

    if (deleteConfirmation && currentId != null) {
        AlertDialog(
            onDismissRequest = { deleteConfirmation = false },
            title = { Text("Delete this OCR note?") },
            text = { Text("The saved text will be permanently removed from this device.") },
            confirmButton = {
                TextButton(onClick = {
                    currentId?.let(onDeleteNote)
                    deleteConfirmation = false
                    resetEditor()
                }) { Text("Delete") }
            },
            dismissButton = { TextButton(onClick = { deleteConfirmation = false }) { Text("Cancel") } }
        )
    }
}
