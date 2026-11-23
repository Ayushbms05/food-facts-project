package com.example.foodfacts.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.example.foodfacts.data.model.SavedProduct
import com.example.foodfacts.domain.IngredientComparison
import com.example.foodfacts.ui.components.*

/** Full local CRUD + favorites + two-draft comparisons backed by Room. */
@Composable
fun SavedProductsScreen(
    products: List<SavedProduct>,
    loading: Boolean,
    storageError: String?,
    onSave: (String?, String, String, String, String) -> String?,
    onDelete: (String) -> Unit,
    onFavorite: (String) -> Unit,
    onBack: () -> Unit,
    prefillBarcode: String = "",
    prefillIngredients: String = "",
    prefillSource: String = "manual"
) {
    var query by rememberSaveable { mutableStateOf("") }
    var favoritesOnly by rememberSaveable { mutableStateOf(false) }
    var editorOpen by rememberSaveable { mutableStateOf(prefillBarcode.isNotBlank() || prefillIngredients.isNotBlank()) }
    var editingId by rememberSaveable { mutableStateOf<String?>(null) }
    var name by rememberSaveable { mutableStateOf("") }
    var barcode by rememberSaveable { mutableStateOf(prefillBarcode) }
    var ingredients by rememberSaveable { mutableStateOf(prefillIngredients) }
    var inputSource by rememberSaveable { mutableStateOf(prefillSource) }
    var formError by remember { mutableStateOf<String?>(null) }
    var comparisonOpen by remember { mutableStateOf(false) }
    var selectedIds by remember { mutableStateOf(setOf<String>()) }
    var confirmDeleteId by remember { mutableStateOf<String?>(null) }

    fun startEditor(product: SavedProduct? = null) {
        editingId = product?.id
        name = product?.name ?: ""
        barcode = product?.gtin14.orEmpty()
        ingredients = product?.ingredients.orEmpty()
        inputSource = product?.inputSource ?: "manual"
        formError = null
        editorOpen = true
    }

    val first = products.firstOrNull { it.id == selectedIds.elementAtOrNull(0) }
    val second = products.firstOrNull { it.id == selectedIds.elementAtOrNull(1) }
    if (comparisonOpen && first != null && second != null) {
        CompareProductsScreen(first, second, onBack = { comparisonOpen = false })
        return
    }

    if (editorOpen) {
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            TextButton(onClick = { editorOpen = false }) { Text("← Back to library") }
            PageHeader(
                if (editingId == null) "Create product draft" else "Edit product draft",
                "Your notes, not verified BDA product data"
            )
            OutlinedTextField(
                value = name, onValueChange = { name = it.take(120) },
                label = { Text("Product name *") },
                modifier = Modifier.fillMaxWidth(), singleLine = true
            )
            OutlinedTextField(
                value = barcode,
                onValueChange = { barcode = it.filter(Char::isDigit).take(14) },
                label = { Text("Barcode (optional)") },
                supportingText = { Text("If entered, must be a check-digit-valid GTIN-8/12/13/14") },
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                modifier = Modifier.fillMaxWidth(), singleLine = true
            )
            OutlinedTextField(
                value = ingredients, onValueChange = { ingredients = it.take(12000) },
                label = { Text("Ingredient list (editable)") },
                minLines = 5, maxLines = 12, modifier = Modifier.fillMaxWidth()
            )
            Text("Source: ${if (inputSource == "ocr_reviewed") "OCR-reviewed text" else "User-entered draft"}", color = SoftText)
            Text("For comparison, keep only ingredient names separated by commas or new lines. No ingredient analysis or NOVA prediction is generated.", color = SoftText)
            formError?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            Button(
                modifier = Modifier.fillMaxWidth(),
                onClick = {
                    val error = onSave(editingId, name, barcode, ingredients, inputSource)
                    if (error == null) { editorOpen = false; formError = null }
                    else formError = error
                }
            ) { Text(if (editingId == null) "Save product draft" else "Save changes") }
        }
        return
    }

    val filtered = products.filter { product ->
        (!favoritesOnly || product.favorite) &&
            (product.name.contains(query, ignoreCase = true) || product.gtin14.contains(query) || product.ingredients.contains(query, ignoreCase = true))
    }
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        TextButton(onClick = onBack) { Text("← Back") }
        PageHeader("My food library", "Saved locally using Room · Offline drafts and comparisons")
        if (loading) LinearProgressIndicator(Modifier.fillMaxWidth())
        storageError?.let { Text("Database issue: $it", color = MaterialTheme.colorScheme.error) }
        Button(onClick = { startEditor() }, modifier = Modifier.fillMaxWidth()) { Text("+ Add a product") }
        OutlinedTextField(
            value = query, onValueChange = { query = it },
            label = { Text("Search products / ingredients") }, modifier = Modifier.fillMaxWidth(),
            singleLine = true
        )
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            FilterChip(selected = favoritesOnly, onClick = { favoritesOnly = !favoritesOnly }, label = { Text("★ Favorites") })
            Text("${filtered.size} shown", modifier = Modifier.padding(top = 14.dp), color = SoftText)
        }
        Card(colors = CardDefaults.cardColors(containerColor = Mint)) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Compare exactly two saved products", style = MaterialTheme.typography.titleMedium)
                Text("Select two drafts containing ingredient lists, then compare their entries. This does not determine which product is healthier.", color = SoftText)
                Button(
                    enabled = selectedIds.size == 2 && products.filter { it.id in selectedIds }.all { it.ingredients.isNotBlank() },
                    onClick = { comparisonOpen = true }
                ) { Text("Compare (${selectedIds.size}/2)") }
            }
        }
        if (filtered.isEmpty() && !loading) {
            Text(if (products.isEmpty()) "No products saved. Add one manually or import reviewed OCR text." else "No matching products.", color = SoftText)
        }
        filtered.forEach { product ->
            val checked = product.id in selectedIds
            Card {
                Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(product.name, style = MaterialTheme.typography.titleMedium)
                    Text(if (product.gtin14.isBlank()) "No barcode" else "GTIN-14: ${product.gtin14}", color = SoftText)
                    Text(product.ingredients.ifBlank { "Ingredients not entered" }.take(180), maxLines = 3)
                    Text(if (product.inputSource == "ocr_reviewed") "Imported from reviewed OCR" else "Manual draft", color = SoftText, style = MaterialTheme.typography.bodySmall)
                    Row {
                        Checkbox(checked = checked, onCheckedChange = { isChecked ->
                            selectedIds = when {
                                !isChecked -> selectedIds - product.id
                                selectedIds.size < 2 -> selectedIds + product.id
                                else -> selectedIds
                            }
                        })
                        Text("Compare", modifier = Modifier.padding(top = 13.dp))
                        Spacer(Modifier.weight(1f))
                        TextButton(onClick = { onFavorite(product.id) }) { Text(if (product.favorite) "★ Saved" else "☆ Favorite") }
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(onClick = { startEditor(product) }) { Text("Edit") }
                        TextButton(onClick = { confirmDeleteId = product.id }) { Text("Delete") }
                    }
                }
            }
        }
        Spacer(Modifier.height(20.dp))
    }
    confirmDeleteId?.let { id ->
        AlertDialog(
            onDismissRequest = { confirmDeleteId = null },
            title = { Text("Delete saved product?") },
            text = { Text("This removes the draft from the Room database. Scan history and OCR notes are unaffected.") },
            confirmButton = { TextButton(onClick = { onDelete(id); selectedIds = selectedIds - id; confirmDeleteId = null }) { Text("Delete") } },
            dismissButton = { TextButton(onClick = { confirmDeleteId = null }) { Text("Cancel") } }
        )
    }
}
