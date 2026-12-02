package com.example.foodfact.util

import android.os.Bundle
import android.text.format.DateFormat
import android.view.inputmethod.InputMethodManager
import android.view.View
import androidx.annotation.StringRes
import androidx.fragment.app.Fragment
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import androidx.navigation.NavController
import androidx.navigation.fragment.findNavController
import androidx.navigation.navOptions
import com.example.foodfact.R
import com.example.foodfact.data.EntryMethod
import com.example.foodfact.data.OcrSource
import com.example.foodfact.data.ProductSource
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.snackbar.Snackbar
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.launch
import java.util.Date

/** Collects a Flow only while the Fragment's view is on screen (stops in the background, restarts on return). */
fun <T> Fragment.collectFlow(flow: Flow<T>, action: (T) -> Unit) {
    viewLifecycleOwner.lifecycleScope.launch {
        viewLifecycleOwner.repeatOnLifecycle(Lifecycle.State.STARTED) {
            flow.collect { action(it) }
        }
    }
}

/** Shows ViewModel messages as a Snackbar; runs [onDone] when the ViewModel says the action finished. */
fun Fragment.collectEvents(events: Flow<UiEvent>, onDone: () -> Unit = {}) {
    collectFlow(events) { event ->
        when (event) {
            is UiEvent.Message -> Snackbar.make(requireView(), event.text, Snackbar.LENGTH_LONG).show()
            UiEvent.Done -> onDone()
        }
    }
}

fun Fragment.confirmDialog(
    @StringRes title: Int,
    @StringRes message: Int,
    @StringRes confirmLabel: Int,
    onConfirm: () -> Unit
) {
    MaterialAlertDialogBuilder(requireContext())
        .setTitle(title)
        .setMessage(message)
        .setNegativeButton(R.string.cancel, null)
        .setPositiveButton(confirmLabel) { _, _ -> onConfirm() }
        .show()
}

fun GtinError.messageRes(): Int = when (this) {
    GtinError.EMPTY -> R.string.gtin_error_empty
    GtinError.NOT_DIGITS -> R.string.gtin_error_not_digits
    GtinError.BAD_LENGTH -> R.string.gtin_error_length
    GtinError.BAD_CHECK_DIGIT -> R.string.gtin_error_check_digit
}

fun entryMethodLabel(method: String): Int =
    if (method == EntryMethod.CAMERA) R.string.method_camera else R.string.method_manual

fun ocrSourceLabel(source: String): Int = when (source) {
    OcrSource.CAMERA -> R.string.source_camera
    OcrSource.GALLERY -> R.string.source_gallery
    else -> R.string.source_manual
}

fun productSourceLabel(source: String): Int = when (source) {
    ProductSource.BARCODE -> R.string.product_source_barcode
    ProductSource.OCR -> R.string.product_source_ocr
    else -> R.string.source_manual
}

fun Fragment.formatDateTime(millis: Long): String =
    DateFormat.getMediumDateFormat(requireContext()).format(Date(millis)) + " " +
        DateFormat.getTimeFormat(requireContext()).format(Date(millis))

fun View.hideKeyboard() {
    context.getSystemService(InputMethodManager::class.java)?.hideSoftInputFromWindow(windowToken, 0)
}

/** Builds a Bundle of String arguments for navigate(); null values are left out. */
fun stringArgs(vararg pairs: Pair<String, String?>): Bundle = Bundle().apply {
    pairs.forEach { (key, value) -> if (value != null) putString(key, value) }
}

fun View.setVisible(visible: Boolean) {
    visibility = if (visible) View.VISIBLE else View.GONE
}

/** Opens one of the five bottom-bar screens exactly like tapping its tab (so Back behaves the same). */
fun NavController.navigateToTab(destinationId: Int) {
    val startId = graph.startDestinationId
    navigate(destinationId, null, navOptions {
        popUpTo(startId) { saveState = true }
        launchSingleTop = true
        restoreState = true
    })
}

/**
 * Opens the product editor. The editor is always pushed on top of the product library, so
 * Back (toolbar or system) returns to the library first - even when we came from Scan or OCR.
 */
fun Fragment.openProductEditor(
    productId: String? = null,
    gtin14: String? = null,
    ingredients: String? = null,
    source: String = ProductSource.MANUAL
) {
    val nav = findNavController()
    if (nav.currentDestination?.id != R.id.libraryFragment) nav.navigate(R.id.libraryFragment)
    nav.navigate(
        R.id.productEditorFragment,
        stringArgs("productId" to productId, "gtin14" to gtin14, "ingredients" to ingredients, "source" to source)
    )
}
