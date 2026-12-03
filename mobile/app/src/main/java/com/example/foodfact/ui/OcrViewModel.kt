package com.example.foodfact.ui

import android.app.Application
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.viewModelScope
import com.example.foodfact.FoodFactsApp
import com.example.foodfact.R
import com.example.foodfact.data.OcrNote
import com.example.foodfact.data.SavedAnalysis
import com.example.foodfact.data.OcrSource
import com.example.foodfact.util.OcrRecognizer
import com.example.foodfact.util.IngredientRegion
import com.example.foodfact.util.PhotoFiles
import com.example.foodfact.util.UiEvent
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.util.UUID

/** What the OCR screen shows next to the buttons. */
sealed interface OcrStatus {
    data object Idle : OcrStatus
    data object Reading : OcrStatus
    data object Cancelled : OcrStatus
    data object NoText : OcrStatus
    data class Failed(val message: String) : OcrStatus
}

/**
 * One OCR note being created or edited.
 *
 * Everything that must survive rotation AND process death lives in [SavedStateHandle]:
 * the note id, original/reviewed text, the pending camera photo (URI + file path) and the "already saved" marker.
 * Only the running OCR job and the status live in plain fields (they are restarted/forgotten on process death).
 */
class OcrViewModel(app: Application, private val handle: SavedStateHandle) : AndroidViewModel(app) {
    private val repository = getApplication<FoodFactsApp>().repository

    private val _events = Channel<UiEvent>(Channel.BUFFERED)
    val events = _events.receiveAsFlow()

    // Id is chosen once, so saving twice (retry / double tap) updates the same row.
    private val existingNoteArg: String? = handle.get<String>("noteId")
    val noteId: String = existingNoteArg ?: handle.get<String>(KEY_NEW_ID)
        ?: UUID.randomUUID().toString().also { handle[KEY_NEW_ID] = it }

    val originalText: StateFlow<String> = handle.getStateFlow(KEY_ORIGINAL, "")
    // Selection feedback survives recreation of an in-progress draft, not Room reload.
    val enhancedAlternative: StateFlow<String> = handle.getStateFlow(KEY_ENHANCED, "")
    val selectionMode: StateFlow<String> = handle.getStateFlow(KEY_SELECTION_MODE, "")
    // Default only: restored edits and existing notes always take precedence.
    private val cataloguePrefill = if (existingNoteArg == null)
        handle.get<String>("catalogueIngredients")?.takeIf { it.isNotBlank() && it.length <= 4000 }.orEmpty()
    else ""
    val reviewedText: StateFlow<String> = handle.getStateFlow(KEY_REVIEWED, cataloguePrefill)
    val inputSource: StateFlow<String> = handle.getStateFlow(KEY_SOURCE, OcrSource.MANUAL)
    val isSaved: StateFlow<Boolean> = handle.getStateFlow(KEY_SAVED, false)
    /** False only while an existing note is still being read from Room. */
    val ready: StateFlow<Boolean> = handle.getStateFlow(KEY_READY, existingNoteArg == null)

    val savedNote = repository.observeNote(noteId).catch { emit(null) }
        .stateIn(viewModelScope, SharingStarted.Eagerly, null)
    private val _status = MutableStateFlow<OcrStatus>(OcrStatus.Idle)
    val status: StateFlow<OcrStatus> = _status.asStateFlow()

    private val _saving = MutableStateFlow(false)
    val saving: StateFlow<Boolean> = _saving.asStateFlow()

    /** True when the reviewed text differs from what is stored (or nothing is stored yet). */
    val hasUnsavedChanges: StateFlow<Boolean> =
        combine(reviewedText, handle.getStateFlow(KEY_SAVED_TEXT, "")) { reviewed, saved ->
            reviewed.trim() != saved && !(reviewed.isBlank() && saved.isEmpty())
        }.stateIn(viewModelScope, SharingStarted.Eagerly, false)

    private var ocrJob: Job? = null

    init {
        // Photos left behind by an earlier crash are removed; the one a camera app may still fill is kept.
        viewModelScope.launch(Dispatchers.IO) {
            PhotoFiles.deleteAllExcept(getApplication(), handle.get<String>(KEY_PENDING_PATH))
        }
        if (existingNoteArg != null && handle.get<Boolean>(KEY_READY) != true) loadExistingNote(existingNoteArg)
    }

    private fun loadExistingNote(id: String) {
        viewModelScope.launch {
            try {
                val note = repository.getNote(id)
                if (note == null) {
                    tell(getApplication<Application>().getString(R.string.error_note_missing))
                    _events.send(UiEvent.Done)
                    return@launch
                }
                handle[KEY_ORIGINAL] = note.originalText
                handle[KEY_REVIEWED] = note.reviewedText
                handle[KEY_SOURCE] = note.inputSource
                handle[KEY_SAVED_TEXT] = note.reviewedText.trim()
                handle[KEY_CREATED] = note.createdAt
                handle[KEY_SAVED] = true
                handle[KEY_READY] = true
            } catch (e: Exception) {
                tell(getApplication<Application>().getString(R.string.error_load, e.localizedMessage ?: ""))
                _events.send(UiEvent.Done)
            }
        }
    }

    // ---------------------------------------------------------------- picking / taking a photo

    /** Creates the temporary file for the system camera and remembers it for restoration. */
    fun prepareCameraPhoto(): Uri {
        val file = PhotoFiles.newPhotoFile(getApplication())
        val uri = PhotoFiles.uriFor(getApplication(), file)
        handle[KEY_PENDING_PATH] = file.absolutePath
        handle[KEY_PENDING_URI] = uri.toString()
        return uri
    }

    /** Called with the camera result. Works even if the Activity was recreated while the camera was open. */
    fun onPhotoTaken(success: Boolean) {
        val path = handle.get<String>(KEY_PENDING_PATH)
        val uri = handle.get<String>(KEY_PENDING_URI)
        handle[KEY_PENDING_PATH] = null
        handle[KEY_PENDING_URI] = null
        if (path == null || uri == null) return
        if (!success) {                       // user backed out of the camera
            File(path).delete()
            _status.value = OcrStatus.Cancelled
            return
        }
        runOcr(Uri.parse(uri), OcrSource.CAMERA, File(path))
    }

    /** Called with the photo-picker result (null = user closed the picker). */
    fun onImagePicked(uri: Uri?) {
        if (uri == null) _status.value = OcrStatus.Cancelled else runOcr(uri, OcrSource.GALLERY, null)
    }

    /** Photo could not even be started (for example no camera app). Drops the temporary file. */
    fun onCameraUnavailable() {
        handle.get<String>(KEY_PENDING_PATH)?.let { File(it).delete() }
        handle[KEY_PENDING_PATH] = null
        handle[KEY_PENDING_URI] = null
        _status.value = OcrStatus.Failed(getApplication<Application>().getString(R.string.error_no_camera_app))
    }

    private fun runOcr(uri: Uri, source: String, tempFile: File?) {
        ocrJob?.cancel()
        ocrJob = viewModelScope.launch {
            _status.value = OcrStatus.Reading
            try {
                val inspection = OcrRecognizer.recognizeIngredients(getApplication(), uri)
                val raw = inspection.rawText.trim()
                if (raw.isBlank()) {
                    // Failed capture does not overwrite the prior draft.
                    _status.value = OcrStatus.NoText
                } else {
                    val candidate = inspection.result as? IngredientRegion.Result.Candidate
                    handle[KEY_ENHANCED] = inspection.alternative.orEmpty()
                    handle[KEY_ORIGINAL] = raw
                    // Never put an unfiltered full label into the ingredient field automatically.
                    handle[KEY_REVIEWED] = candidate?.text.orEmpty()
                    handle[KEY_SOURCE] = source
                    handle[KEY_SELECTION_MODE] = if (candidate != null) "candidate" else "needs_review"
                    _status.value = OcrStatus.Idle
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                _status.value = OcrStatus.Failed(e.localizedMessage ?: e.javaClass.simpleName)
            } finally {
                tempFile?.delete()                         // only our own camera photo, never a gallery image
            }
        }
    }

    fun cancelOcr() {
        ocrJob?.cancel()
        ocrJob = null
        _status.value = OcrStatus.Cancelled
    }

    // ---------------------------------------------------------------- editing / saving

    fun onReviewedTextChanged(text: String) {
        if (handle.get<String>(KEY_REVIEWED) != text) handle[KEY_REVIEWED] = text
    }

    fun useEnhancedAlternative(expected: String) {
        if (status.value == OcrStatus.Reading || expected.isBlank() || enhancedAlternative.value != expected) return
        handle[KEY_REVIEWED] = expected
        handle[KEY_ENHANCED] = ""
        handle[KEY_SELECTION_MODE] = "enhanced"
    }

    fun restoreOriginal() {
        if (status.value == OcrStatus.Reading) return
        handle[KEY_REVIEWED] = handle.get<String>(KEY_ORIGINAL) ?: ""
        handle[KEY_SELECTION_MODE] = "raw"
        handle[KEY_ENHANCED] = ""
    }

    internal fun predictionSource(): String =
        if (originalText.value.isNotBlank() || inputSource.value != OcrSource.MANUAL) "ocr" else "manual"

    internal fun save(analysis: SavedAnalysis? = null) {
        if (_saving.value || !ready.value || status.value == OcrStatus.Reading) return
        val text = reviewedText.value.trim()
        val original = originalText.value
        val source = if (original.isBlank()) OcrSource.MANUAL else inputSource.value
        if (analysis != null && !analysis.matches(text, predictionSource())) return
        if (text.isEmpty()) {
            tell(getApplication<Application>().getString(R.string.error_empty_ocr_text))
            return
        }
        _saving.value = true
        viewModelScope.launch {
            val context = getApplication<Application>()
            try {
                val now = System.currentTimeMillis()
                val createdAt = handle.get<Long>(KEY_CREATED) ?: now
                val previous = repository.getNote(noteId)
                val retained = analysis ?: previous?.takeIf {
                    it.reviewedText == text && it.originalText == original && it.inputSource == source
                }?.let(SavedAnalysis::from)
                repository.saveNote(
                    OcrNote(
                        id = noteId,
                        originalText = original,
                        reviewedText = text,
                        inputSource = source,
                        createdAt = createdAt,
                        updatedAt = now
                    ).let { note -> retained?.attach(note) ?: note }
                )
                // Mark as saved only after Room confirmed the write.
                handle[KEY_CREATED] = createdAt
                handle[KEY_SAVED_TEXT] = text
                handle[KEY_SAVED] = true
                tell(context.getString(if (retained != null) R.string.analysis_saved else R.string.note_saved))
            } catch (e: Exception) {
                tell(context.getString(R.string.error_save_note, e.localizedMessage ?: ""))
            } finally {
                _saving.value = false
            }
        }
    }

    fun delete() {
        viewModelScope.launch {
            val context = getApplication<Application>()
            try {
                repository.deleteNote(noteId)
                _events.send(UiEvent.Message(context.getString(R.string.deleted_note)))
                _events.send(UiEvent.Done)
            } catch (e: Exception) {
                tell(context.getString(R.string.error_delete, e.localizedMessage ?: ""))
            }
        }
    }

    private fun tell(text: String) { _events.trySend(UiEvent.Message(text)) }

    override fun onCleared() {
        ocrJob?.cancel()
    }

    private companion object {
        const val KEY_NEW_ID = "newNoteId"
        const val KEY_ORIGINAL = "originalText"
        const val KEY_ENHANCED = "enhancedAlternative"
        const val KEY_SELECTION_MODE = "ingredientSelectionMode"
        const val KEY_REVIEWED = "reviewedText"
        const val KEY_SOURCE = "inputSource"
        const val KEY_SAVED = "isSaved"
        const val KEY_SAVED_TEXT = "savedText"
        const val KEY_CREATED = "createdAt"
        const val KEY_READY = "ready"
        const val KEY_PENDING_PATH = "pendingPhotoPath"
        const val KEY_PENDING_URI = "pendingPhotoUri"
    }
}
