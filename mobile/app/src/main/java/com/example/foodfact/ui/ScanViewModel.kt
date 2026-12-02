package com.example.foodfact.ui

import android.app.Application
import android.os.SystemClock
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.viewModelScope
import com.example.foodfact.FoodFactsApp
import com.example.foodfact.R
import com.example.foodfact.data.EntryMethod
import com.example.foodfact.data.ScanRecord
import com.example.foodfact.util.GtinError
import com.example.foodfact.util.GtinResult
import com.example.foodfact.util.GtinValidator
import com.example.foodfact.util.UiEvent
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch

/** State of the Scan screen: validates a barcode, saves it to history, and remembers the latest scan. */
class ScanViewModel(app: Application, private val handle: SavedStateHandle) : AndroidViewModel(app) {
    private val repository = getApplication<FoodFactsApp>().repository

    data class CatalogueRequest(val id: String, val gtin14: String)
    private val _catalogueRequest = MutableStateFlow<CatalogueRequest?>(null)
    val catalogueRequest: StateFlow<CatalogueRequest?> = _catalogueRequest

    private val _events = Channel<UiEvent>(Channel.BUFFERED)
    val events = _events.receiveAsFlow()

    private val _saving = MutableStateFlow(false)     // a Room write is running
    private val _scanning = MutableStateFlow(false)   // Google's scanner screen is open
    val busy: StateFlow<Boolean> = combine(_saving, _scanning) { saving, scanning -> saving || scanning }
        .stateIn(viewModelScope, SharingStarted.Eagerly, false)

    // Only the id is kept in saved state; the record itself is read back from Room.
    @OptIn(ExperimentalCoroutinesApi::class)
    val lastScan: StateFlow<ScanRecord?> = handle.getStateFlow<String?>(KEY_LAST_SCAN, null)
        .flatMapLatest { id -> if (id == null) flowOf(null) else repository.observeScan(id) }
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), null)

    private var lastGtin: String? = null
    private var lastAt = 0L

    fun scannerOpened() { _scanning.value = true }
    fun scannerClosed() { _scanning.value = false }

    fun message(resId: Int) { _events.trySend(UiEvent.Message(getApplication<Application>().getString(resId))) }

    /**
     * Validates and saves one scan. Returns the validation error (so the caller can show it next to the
     * text field), or null when the code was accepted - or silently ignored as a repeated callback.
     */
    fun submit(rawInput: String, method: String): GtinError? {
        val result = GtinValidator.validate(rawInput)
        if (result is GtinResult.Invalid) return result.error
        val gtin = (result as GtinResult.Valid).gtin14

        // The camera scanner can report the same code several times; ignore the same code within 3 seconds.
        val now = SystemClock.elapsedRealtime()
        if (method == EntryMethod.CAMERA && gtin == lastGtin && now - lastAt < REPEAT_WINDOW_MS) return null
        if (_saving.value) return null                  // a save is already running (double tap)
        lastGtin = gtin
        lastAt = now

        val scan = ScanRecord(originalBarcode = rawInput.trim(), gtin14 = gtin, entryMethod = method)
        // The accepted input is available immediately; lookup never waits for Room.
        _catalogueRequest.value = CatalogueRequest(scan.id, gtin)
        _saving.value = true
        viewModelScope.launch {
            try {
                repository.saveScan(scan)
                handle[KEY_LAST_SCAN] = scan.id            // only after Room confirmed the write
                // Local history is automatic, not a separate user action.
            } catch (e: Exception) {
                lastGtin = null                            // allow a retry of the same code
                _events.send(UiEvent.Message(getApplication<Application>().getString(R.string.error_save_scan, e.localizedMessage ?: "")))
            } finally {
                _saving.value = false
            }
        }
        return null
    }

    private companion object {
        const val KEY_LAST_SCAN = "lastScanId"
        const val REPEAT_WINDOW_MS = 3_000L
    }
}
