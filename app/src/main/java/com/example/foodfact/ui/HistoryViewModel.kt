package com.example.foodfact.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.viewModelScope
import com.example.foodfact.FoodFactsApp
import com.example.foodfact.R
import com.example.foodfact.data.OcrNote
import com.example.foodfact.data.ScanRecord
import com.example.foodfact.util.LoadState
import com.example.foodfact.util.UiEvent
import com.example.foodfact.util.asLoadState
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.launch

/** History tab (scans + OCR notes) and the scan detail screen. Lists show EVERY stored record. */
class HistoryViewModel(app: Application, private val handle: SavedStateHandle) : AndroidViewModel(app) {
    private val repository = getApplication<FoodFactsApp>().repository

    private val _events = Channel<UiEvent>(Channel.BUFFERED)
    val events = _events.receiveAsFlow()

    val scans: StateFlow<LoadState<List<ScanRecord>>> = repository.scans.asLoadState(viewModelScope)
    val notes: StateFlow<LoadState<List<OcrNote>>> = repository.notes.asLoadState(viewModelScope)

    /** Which list is shown (survives rotation and process death). */
    val showNotes: StateFlow<Boolean> = handle.getStateFlow(KEY_SHOW_NOTES, false)
    fun setShowNotes(value: Boolean) { handle[KEY_SHOW_NOTES] = value }

    fun observeScan(id: String): Flow<ScanRecord?> = repository.observeScan(id)

    fun deleteScan(id: String, leaveScreenAfter: Boolean = false) = viewModelScope.launch {
        try {
            repository.deleteScan(id)
            tell(R.string.deleted_scan)
            if (leaveScreenAfter) _events.send(UiEvent.Done)
        } catch (e: Exception) {
            tell(R.string.error_delete, e.localizedMessage)
        }
    }

    fun deleteNote(id: String) = viewModelScope.launch {
        try {
            repository.deleteNote(id)
            tell(R.string.deleted_note)
        } catch (e: Exception) {
            tell(R.string.error_delete, e.localizedMessage)
        }
    }

    private fun tell(resId: Int, detail: String? = null) {
        val text = if (detail == null) getApplication<Application>().getString(resId)
        else getApplication<Application>().getString(resId, detail)
        _events.trySend(UiEvent.Message(text))
    }

    private companion object { const val KEY_SHOW_NOTES = "showNotes" }
}
