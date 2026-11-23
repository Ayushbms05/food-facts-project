package com.example.foodfacts.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.example.foodfacts.data.model.ScanRecord
import com.example.foodfacts.ui.components.*

@Composable
fun HistoryScreen(scans: List<ScanRecord>, savedOcrCount: Int, savedProductCount: Int, onOpenOcr: () -> Unit, onOpenProducts: () -> Unit, onOpenScan: (String) -> Unit, onScan: () -> Unit) {
    var query by rememberSaveable { mutableStateOf("") }
    val matching = scans.filter { it.rawBarcode.contains(query.trim(), ignoreCase = true) || it.gtin14.contains(query.trim()) }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(20.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        item { PageHeader("Scan history", "Saved locally on this device. Open any entry to inspect it.") }
        item {
            Card(colors = CardDefaults.cardColors(containerColor = Mint)) {
                Row(Modifier.fillMaxWidth().padding(16.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                    Column(Modifier.weight(1f)) {
                        Text("Ingredient OCR library", style = MaterialTheme.typography.titleMedium)
                        Text("$savedOcrCount reviewed label notes", color = SoftText)
                    }
                    TextButton(onClick = onOpenOcr) { Text("Open") }
                }
            }
        }
        item {
            Card(colors = CardDefaults.cardColors(containerColor = Mint)) {
                Row(Modifier.fillMaxWidth().padding(16.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                    Column(Modifier.weight(1f)) {
                        Text("Saved product library", style = MaterialTheme.typography.titleMedium)
                        Text("$savedProductCount offline product drafts", color = SoftText)
                    }
                    TextButton(onClick = onOpenProducts) { Text("Open") }
                }
            }
        }
        item {
            OutlinedTextField(
                value = query,
                onValueChange = { query = it },
                label = { Text("Search by barcode") },
                singleLine = true,
                modifier = Modifier.fillMaxWidth()
            )
        }
        if (matching.isEmpty()) {
            item {
                Text(if (scans.isEmpty()) "No scans saved yet." else "No matches found.", color = SoftText)
                if (scans.isEmpty()) Button(onClick = onScan) { Text("Scan your first product") }
            }
        } else {
            item { Text("${matching.size} saved entries", color = SoftText) }
            items(matching.size) { index ->
                val scan = matching[index]
                ScanRow(scan, onClick = { onOpenScan(scan.id) })
            }
        }
    }
}
