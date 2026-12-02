package com.example.foodfact.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.viewModelScope
import com.example.foodfact.FoodFactsApp
import com.example.foodfact.R
import com.example.foodfact.data.ProductSource
import com.example.foodfact.data.SavedProduct
import com.example.foodfact.util.GtinResult
import com.example.foodfact.util.GtinValidator
import com.example.foodfact.util.IngredientComparison
import com.example.foodfact.util.IngredientDifference
import com.example.foodfact.util.LoadState
import com.example.foodfact.util.UiEvent
import com.example.foodfact.util.asLoadState
import com.example.foodfact.util.messageRes
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.util.UUID

/** One row of the product library: the product plus whether it is ticked for comparison. */
data class ProductRow(val product: SavedProduct, val selected: Boolean)

data class LibraryUi(val rows: List<ProductRow>, val totalProducts: Int, val selectedIds: List<String>)

/** Product library: search, favorite, delete, and choose two products to compare. */
class LibraryViewModel(app: Application, private val handle: SavedStateHandle) : AndroidViewModel(app) {
    private val repository = getApplication<FoodFactsApp>().repository

    private val _events = Channel<UiEvent>(Channel.BUFFERED)
    val events = _events.receiveAsFlow()

    val query: StateFlow<String> = handle.getStateFlow(KEY_QUERY, "")
    private val selected: StateFlow<ArrayList<String>> = handle.getStateFlow(KEY_SELECTED, ArrayList())

    val ui: StateFlow<LoadState<LibraryUi>> =
        combine(repository.products, query, selected) { all, q, picked ->
            val needle = q.trim()
            val visible = if (needle.isEmpty()) all else all.filter {
                it.name.contains(needle, ignoreCase = true) ||
                    it.gtin14.contains(needle) ||
                    it.ingredients.contains(needle, ignoreCase = true)
            }
            val validPicked = picked.filter { id -> all.any { it.id == id } }   // ignore products deleted meanwhile
            LibraryUi(visible.map { ProductRow(it, it.id in validPicked) }, all.size, validPicked)
        }.asLoadState(viewModelScope)

    fun setQuery(text: String) { if (handle.get<String>(KEY_QUERY) != text) handle[KEY_QUERY] = text }

    fun toggleSelected(id: String) {
        val current = ArrayList(selected.value)
        when {
            current.remove(id) -> Unit
            current.size >= 2 -> { tell(getApplication<Application>().getString(R.string.compare_only_two)); return }
            else -> current.add(id)
        }
        handle[KEY_SELECTED] = current
    }

    fun toggleFavorite(product: SavedProduct) = viewModelScope.launch {
        try {
            repository.setFavorite(product.id, !product.favorite)
        } catch (e: Exception) {
            tell(getApplication<Application>().getString(R.string.error_save_product, e.localizedMessage ?: ""))
        }
    }

    fun delete(product: SavedProduct) = viewModelScope.launch {
        val context = getApplication<Application>()
        try {
            repository.deleteProduct(product.id)
            tell(context.getString(R.string.deleted_product))
        } catch (e: Exception) {
            tell(context.getString(R.string.error_delete, e.localizedMessage ?: ""))
        }
    }

    private fun tell(text: String) { _events.trySend(UiEvent.Message(text)) }

    private companion object {
        const val KEY_QUERY = "query"
        const val KEY_SELECTED = "selectedIds"
    }
}

/** What the editor screen currently shows. */
data class EditorUi(
    val ready: Boolean,
    val saving: Boolean = false,
    val saved: Boolean = false,
    val nameError: Int? = null,
    val barcodeError: Int? = null,
    val saveError: String? = null       // shown right above the Save button
)

/**
 * Create or edit one product draft.
 *
 * The text the user typed is kept in [SavedStateHandle] (rotation + process death safe).
 * The screen only closes after Room confirms the write; on failure the form stays filled and Save can be retried.
 * Fragment arguments (productId, gtin14, ingredients, source) arrive in the same handle.
 */
class ProductEditorViewModel(app: Application, private val handle: SavedStateHandle) : AndroidViewModel(app) {
    private val repository = getApplication<FoodFactsApp>().repository

    private val _events = Channel<UiEvent>(Channel.BUFFERED)
    val events = _events.receiveAsFlow()

    private val editingId: String? = handle.get<String>("productId")
    val isNew: Boolean = editingId == null
    private val id: String = editingId ?: handle.get<String>(KEY_NEW_ID)
        ?: UUID.randomUUID().toString().also { handle[KEY_NEW_ID] = it }

    val name: StateFlow<String> = handle.getStateFlow(KEY_NAME, "")
    val barcode: StateFlow<String> = handle.getStateFlow(KEY_BARCODE, handle.get<String>("gtin14") ?: "")
    val ingredients: StateFlow<String> = handle.getStateFlow(KEY_INGREDIENTS, handle.get<String>("ingredients") ?: "")

    private val _ui = MutableStateFlow(EditorUi(ready = isNew))
    val ui: StateFlow<EditorUi> = _ui.asStateFlow()

    /** A new draft is "dirty" as soon as it has any text (even prefilled); an existing one when it differs from the stored copy. */
    val isDirty: StateFlow<Boolean> =
        combine(name, barcode, ingredients, handle.getStateFlow(KEY_INITIAL, ""), ui) { n, b, i, initial, state ->
            !state.saved && state.ready && snapshot(n, b, i) != initial
        }.stateIn(viewModelScope, SharingStarted.Eagerly, false)

    init {
        if (isNew) {
            if (!handle.contains(KEY_INITIAL)) handle[KEY_INITIAL] = snapshot("", "", "")
        } else if (handle.get<Boolean>(KEY_LOADED) == true) {
            _ui.value = EditorUi(ready = true)                // rotation: the stored copy was already loaded
        } else {
            loadExisting()
        }
    }

    private fun loadExisting() {
        viewModelScope.launch {
            try {
                val product = repository.getProduct(id)
                if (product == null) {
                    _events.send(UiEvent.Message(getApplication<Application>().getString(R.string.error_product_missing)))
                    _events.send(UiEvent.Done)
                    return@launch
                }
                handle[KEY_NAME] = product.name
                handle[KEY_BARCODE] = product.gtin14
                handle[KEY_INGREDIENTS] = product.ingredients
                handle[KEY_SOURCE] = product.inputSource
                handle[KEY_FAVORITE] = product.favorite
                handle[KEY_CREATED] = product.createdAt
                handle[KEY_INITIAL] = snapshot(product.name, product.gtin14, product.ingredients)
                handle[KEY_LOADED] = true
                _ui.update { it.copy(ready = true) }
            } catch (e: Exception) {
                _ui.update { it.copy(saveError = getApplication<Application>().getString(R.string.error_load, e.localizedMessage ?: "")) }
            }
        }
    }

    fun onNameChanged(text: String) { if (name.value != text) { handle[KEY_NAME] = text; _ui.update { it.copy(nameError = null) } } }
    fun onBarcodeChanged(text: String) { if (barcode.value != text) { handle[KEY_BARCODE] = text; _ui.update { it.copy(barcodeError = null) } } }
    fun onIngredientsChanged(text: String) { if (ingredients.value != text) handle[KEY_INGREDIENTS] = text }

    fun save() {
        val current = _ui.value
        if (current.saving || !current.ready || current.saved) return       // no duplicate submissions

        val cleanName = name.value.trim()
        if (cleanName.isEmpty()) { _ui.update { it.copy(nameError = R.string.error_name_required) }; return }

        val typedBarcode = barcode.value.trim()
        var gtin = ""
        if (typedBarcode.isNotEmpty()) {
            when (val result = GtinValidator.validate(typedBarcode)) {
                is GtinResult.Valid -> gtin = result.gtin14
                is GtinResult.Invalid -> {
                    _ui.update { it.copy(barcodeError = result.error.messageRes()) }
                    return
                }
            }
        }

        _ui.update { it.copy(saving = true, saveError = null) }
        viewModelScope.launch {
            val now = System.currentTimeMillis()
            val product = SavedProduct(
                id = id,
                name = cleanName,
                gtin14 = gtin,
                ingredients = ingredients.value.trim(),
                inputSource = handle.get<String>(KEY_SOURCE) ?: handle.get<String>("source") ?: ProductSource.MANUAL,
                favorite = handle.get<Boolean>(KEY_FAVORITE) ?: false,
                createdAt = handle.get<Long>(KEY_CREATED) ?: now,
                updatedAt = now
            )
            try {
                val old = if (isNew) null else repository.getProduct(id)
                val sameDetails = old != null && old.name == product.name &&
                    old.gtin14 == product.gtin14 && old.ingredients == product.ingredients &&
                    old.inputSource == product.inputSource
                val updated = if (sameDetails && old != null) product.copy(
                    catalogueBrand = old.catalogueBrand, recordedNova = old.recordedNova,
                    catalogueSavedAt = old.catalogueSavedAt, favorite = old.favorite
                ) else product.copy(favorite = old?.favorite ?: product.favorite)
                repository.saveProduct(updated)
                // Only now is it safe to leave the screen.
                _ui.update { it.copy(saving = false, saved = true) }
                _events.send(UiEvent.Done)
            } catch (e: Exception) {
                _ui.update {
                    it.copy(saving = false, saveError = getApplication<Application>().getString(R.string.error_save_product, e.localizedMessage ?: e.javaClass.simpleName))
                }
            }
        }
    }

    private fun snapshot(name: String, barcode: String, ingredients: String) = "$name\u0000$barcode\u0000$ingredients"

    private companion object {
        const val KEY_NEW_ID = "newProductId"
        const val KEY_NAME = "name"
        const val KEY_BARCODE = "barcode"
        const val KEY_INGREDIENTS = "ingredients"
        const val KEY_SOURCE = "storedSource"
        const val KEY_FAVORITE = "favorite"
        const val KEY_CREATED = "createdAt"
        const val KEY_INITIAL = "initialSnapshot"
        const val KEY_LOADED = "loaded"
    }
}

sealed interface CompareState {
    data object Loading : CompareState
    data class Error(val messageRes: Int) : CompareState
    data class Ready(val first: SavedProduct, val second: SavedProduct, val difference: IngredientDifference) : CompareState
}

/** Loads the two chosen products and compares their ingredient text. */
class CompareViewModel(app: Application, handle: SavedStateHandle) : AndroidViewModel(app) {
    private val repository = getApplication<FoodFactsApp>().repository

    private val _state = MutableStateFlow<CompareState>(CompareState.Loading)
    val state: StateFlow<CompareState> = _state.asStateFlow()

    init {
        val firstId = handle.get<String>("firstId")
        val secondId = handle.get<String>("secondId")
        viewModelScope.launch {
            _state.value = try {
                val first = firstId?.let { repository.getProduct(it) }
                val second = secondId?.let { repository.getProduct(it) }
                when {
                    first == null || second == null -> CompareState.Error(R.string.error_product_missing)
                    first.ingredients.isBlank() || second.ingredients.isBlank() -> CompareState.Error(R.string.compare_needs_ingredients)
                    else -> CompareState.Ready(first, second, IngredientComparison.compare(first.ingredients, second.ingredients))
                }
            } catch (e: Exception) {
                CompareState.Error(R.string.error_compare_load)
            }
        }
    }
}
