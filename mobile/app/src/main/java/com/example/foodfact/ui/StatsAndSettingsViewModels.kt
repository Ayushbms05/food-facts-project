package com.example.foodfact.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.example.foodfact.FoodFactsApp
import com.example.foodfact.R
import com.example.foodfact.util.LoadState
import com.example.foodfact.util.Stats
import com.example.foodfact.util.LocalAnalysisStats
import com.example.foodfact.util.UiEvent
import com.example.foodfact.util.asLoadState
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.launch

/** Counts for Home and Insights, recalculated whenever any table changes. */
class StatsViewModel(app: Application) : AndroidViewModel(app) {
    private val repository = getApplication<FoodFactsApp>().repository

    val stats: StateFlow<LoadState<Stats>> =
        combine(repository.scans, repository.notes, repository.products) { scans, notes, products ->
            Stats.from(scans, notes.size, products.size).copy(
                localAnalyses = LocalAnalysisStats.from(notes, products.count { it.favorite })
            )
        }.asLoadState(viewModelScope)
}

/** The three "clear" buttons. A success message is shown only after Room really finished. */
class SettingsViewModel(app: Application) : AndroidViewModel(app) {
    private val repository = getApplication<FoodFactsApp>().repository

    private val _events = Channel<UiEvent>(Channel.BUFFERED)
    val events = _events.receiveAsFlow()

    fun clearScans() = clear(R.string.cleared_scans) { repository.clearScans() }
    fun clearNotes() = clear(R.string.cleared_notes) { repository.clearNotes() }
    fun clearProducts() = clear(R.string.cleared_products) { repository.clearProducts() }

    private fun clear(successMessage: Int, action: suspend () -> Unit) {
        viewModelScope.launch {
            val context = getApplication<Application>()
            try {
                action()
                _events.send(UiEvent.Message(context.getString(successMessage)))
            } catch (e: Exception) {
                _events.send(UiEvent.Message(context.getString(R.string.error_clear, e.localizedMessage ?: "")))
            }
        }
    }
}
