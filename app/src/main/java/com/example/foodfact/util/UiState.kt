package com.example.foodfact.util

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn

/** What a list screen should show: a spinner, the data, or an error message. */
sealed interface LoadState<out T> {
    data object Loading : LoadState<Nothing>
    data class Loaded<T>(val data: T) : LoadState<T>
    data class Failed(val message: String) : LoadState<Nothing>
}

/** Turns a database Flow into a StateFlow that starts as Loading and survives rotation. */
fun <T> Flow<T>.asLoadState(scope: CoroutineScope): StateFlow<LoadState<T>> =
    map<T, LoadState<T>> { LoadState.Loaded(it) }
        .catch { emit(LoadState.Failed(it.localizedMessage ?: it.javaClass.simpleName)) }
        .stateIn(scope, SharingStarted.WhileSubscribed(5_000), LoadState.Loading)

/**
 * One-time things a ViewModel tells its screen: show a message, or "the action finished, go back".
 * Sent through a buffered Channel so nothing is lost while the screen is rotating.
 */
sealed interface UiEvent {
    data class Message(val text: String) : UiEvent
    data object Done : UiEvent
}
