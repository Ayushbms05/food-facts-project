package com.example.foodfacts.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import com.example.foodfacts.data.model.ScanRecord
import com.example.foodfacts.ui.components.*

@Composable
fun DetailsScreen(scan: ScanRecord?, onBack: () -> Unit, onDelete: () -> Unit, onCreateProduct: (String) -> Unit) {
    val confirmDelete = remember { mutableStateOf(false) }
    Column(Modifier.fillMaxSize().padding(20.dp), verticalArrangement = Arrangement.spacedBy(18.dp)) {
        TextButton(onClick = onBack) { Text("← Back") }
        PageHeader("Scanned barcode", "Saved locally · Product details not connected yet")
        if (scan != null) {
            Card(shape = RoundedCornerShape(24.dp), colors = CardDefaults.cardColors(containerColor = Color.White)) {
                Column(Modifier.fillMaxWidth().padding(22.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                    Text("Original barcode", color = SoftText, style = MaterialTheme.typography.labelMedium)
                    Text(scan.rawBarcode, style = MaterialTheme.typography.headlineMedium)
                    Text("Normalized GTIN-14", color = SoftText, style = MaterialTheme.typography.labelMedium)
                    Text(scan.gtin14, style = MaterialTheme.typography.titleLarge)
                    Text("Method: ${scan.source}   ·   ${formatScanTime(scan.scannedAt)}", color = SoftText)
                }
            }
            Card(colors = CardDefaults.cardColors(containerColor = Mint)) {
                Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text("Food intelligence — coming soon", style = MaterialTheme.typography.titleMedium)
                    Text("Ingredient list: unavailable until product lookup is connected.")
                    Text("Source NOVA: not available")
                    Text("DL-predicted NOVA: not available")
                    Text("These values will be populated from the BDA + DL backend, not guessed from the barcode.", color = SoftText)
                }
            }
            Button(onClick = { onCreateProduct(scan.rawBarcode) }, modifier = Modifier.fillMaxWidth()) {
                Text("Add to my product library")
            }
            OutlinedButton(onClick = { confirmDelete.value = true }) { Text("Delete this scan") }
        } else {
            Text("This scan is no longer available. Return to History.", color = SoftText)
        }
    }
    if (confirmDelete.value) {
        AlertDialog(
            onDismissRequest = { confirmDelete.value = false },
            title = { Text("Delete this scan?") },
            text = { Text("Remove this record from local history?") },
            confirmButton = { TextButton(onClick = { onDelete(); confirmDelete.value = false; onBack() }) { Text("Delete") } },
            dismissButton = { TextButton(onClick = { confirmDelete.value = false }) { Text("Cancel") } }
        )
    }
}
