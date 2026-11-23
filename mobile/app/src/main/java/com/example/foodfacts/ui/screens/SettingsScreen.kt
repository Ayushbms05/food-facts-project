package com.example.foodfacts.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.example.foodfacts.ui.components.*

@Composable
fun SettingsScreen(savedCount: Int, ocrSavedCount: Int, productCount: Int, onClearHistory: () -> Unit, onClearOcr: () -> Unit, onClearProducts: () -> Unit) {
    var showConfirm by remember { mutableStateOf(false) }
    var confirmClearOcr by remember { mutableStateOf(false) }
    var confirmClearProducts by remember { mutableStateOf(false) }

    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp), verticalArrangement = Arrangement.spacedBy(18.dp)) {
        PageHeader("Settings & privacy", "Control the data stored by the FoodFacts app.")
        Card(colors = CardDefaults.cardColors(containerColor = androidx.compose.ui.graphics.Color.White)) {
            Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text("Local data", style = MaterialTheme.typography.titleLarge)
                Text("$savedCount scan records saved on this device.", color = SoftText)
                Text("This version stores barcode history and reviewed OCR text on this device. No backend uploads are made.", color = SoftText)
                OutlinedButton(onClick = { showConfirm = true }, enabled = savedCount > 0) {
                    Text("Clear scan history")
                }
                Text("$ocrSavedCount OCR text notes saved on this device.", color = SoftText)
                OutlinedButton(onClick = { confirmClearOcr = true }, enabled = ocrSavedCount > 0) {
                    Text("Clear OCR text notes")
                }
                Text("$productCount saved product drafts stored in Room.", color = SoftText)
                OutlinedButton(onClick = { confirmClearProducts = true }, enabled = productCount > 0) {
                    Text("Clear saved products")
                }
            }
        }
        Card(colors = CardDefaults.cardColors(containerColor = Mint)) {
            Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Integration status", style = MaterialTheme.typography.titleMedium)
                Text("✓ Android barcode scanner", color = DarkGreen)
                Text("✓ Persistent local scan history", color = DarkGreen)
                Text("○ BDA product data API: not connected", color = SoftText)
                Text("○ DL NOVA prediction: not connected", color = SoftText)
                Text("✓ Local ingredient-label OCR and review", color = DarkGreen)
                Text("✓ Room saved product library and ingredient comparison", color = DarkGreen)
            }
        }
    }
    if (confirmClearProducts) {
        AlertDialog(
            onDismissRequest = { confirmClearProducts = false },
            title = { Text("Delete all saved products?") },
            text = { Text("This permanently deletes product drafts and favorites. Scan history and OCR notes are NOT deleted.") },
            confirmButton = { TextButton(onClick = { onClearProducts(); confirmClearProducts = false }) { Text("Delete") } },
            dismissButton = { TextButton(onClick = { confirmClearProducts = false }) { Text("Cancel") } }
        )
    }
    if (confirmClearOcr) {
        AlertDialog(
            onDismissRequest = { confirmClearOcr = false },
            title = { Text("Delete all saved OCR notes?") },
            text = { Text("This deletes recognized and reviewed ingredient-label text from this app. It cannot be undone.") },
            confirmButton = { TextButton(onClick = { onClearOcr(); confirmClearOcr = false }) { Text("Delete") } },
            dismissButton = { TextButton(onClick = { confirmClearOcr = false }) { Text("Cancel") } }
        )
    }
    if (showConfirm) {
        AlertDialog(
            onDismissRequest = { showConfirm = false },
            title = { Text("Delete all saved scans?") },
            text = { Text("This clears your local barcode history from this device. It cannot be undone.") },
            confirmButton = {
                TextButton(onClick = { onClearHistory(); showConfirm = false }) { Text("Delete") }
            },
            dismissButton = { TextButton(onClick = { showConfirm = false }) { Text("Cancel") } }
        )
    }
}
