package com.example.foodfacts.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.foundation.shape.RoundedCornerShape
import com.example.foodfacts.data.model.ScanRecord
import com.example.foodfacts.ui.components.*

@Composable
fun HomeScreen(
    scans: List<ScanRecord>,
    ocrNoteCount: Int,
    savedProductCount: Int,
    onScan: () -> Unit,
    onOcr: () -> Unit,
    onSavedProducts: () -> Unit,
    onHistory: () -> Unit,
    onInsights: () -> Unit,
    onOpenScan: (String) -> Unit
) {
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(20.dp),
        verticalArrangement = Arrangement.spacedBy(20.dp)
    ) {
        item { PageHeader("Good food starts with facts.", "Understand what you're scanning, one product at a time.") }
        item {
            Card(
                shape = RoundedCornerShape(26.dp),
                colors = CardDefaults.cardColors(containerColor = DarkGreen)
            ) {
                Column(Modifier.fillMaxWidth().padding(24.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                    Text("FOODFACTS  •  SMART SCANNER", color = Color(0xFFB6E4CF), style = MaterialTheme.typography.labelMedium)
                    Text("Scan a food barcode", color = Color.White, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
                    Text("Save the barcode now. Food data and NOVA predictions will appear after backend integration.", color = Color(0xFFD6E8DE))
                    Button(
                        onClick = onScan,
                        colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFB6E4CF), contentColor = DarkGreen),
                        shape = RoundedCornerShape(14.dp)
                    ) { Text("Start scanning  →") }
                }
            }
        }
        item {
            Card(colors = CardDefaults.cardColors(containerColor = Mint), shape = RoundedCornerShape(22.dp)) {
                Column(Modifier.fillMaxWidth().padding(20.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("NEW  •  INGREDIENT LABEL OCR", color = DarkGreen, style = MaterialTheme.typography.labelMedium)
                    Text("Read ingredients from a photo", style = MaterialTheme.typography.titleLarge)
                    Text("Take a label photo or choose one from your gallery. Review and save the recognized text on this device.", color = SoftText)
                    Button(onClick = onOcr) { Text("Read a food label") }
                }
            }
        }
        item {
            Card(colors = CardDefaults.cardColors(containerColor = Color.White), shape = RoundedCornerShape(22.dp)) {
                Column(Modifier.fillMaxWidth().padding(20.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text("MY FOOD LIBRARY  •  ROOM DATABASE", color = DarkGreen, style = MaterialTheme.typography.labelMedium)
                    Text("Save and compare products", style = MaterialTheme.typography.titleLarge)
                    Text("$savedProductCount offline product drafts · favorites · ingredient-list comparison", color = SoftText)
                    Button(onClick = onSavedProducts) { Text("Open food library") }
                }
            }
        }
        item {
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                InfoTile("Saved scans", scans.size.toString(), Modifier.weight(1f))
                InfoTile("OCR notes", ocrNoteCount.toString(), Modifier.weight(1f))
            }
        }
        item {
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedButton(onClick = onHistory, modifier = Modifier.weight(1f)) { Text("History") }
                OutlinedButton(onClick = onInsights, modifier = Modifier.weight(1f)) { Text("Insights") }
            }
        }
        item { Text("Recent activity", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold) }
        if (scans.isEmpty()) {
            item {
                Card(colors = CardDefaults.cardColors(containerColor = Color.White)) {
                    Text("No products scanned yet. Try a real barcode or enter one manually in the Scan tab.", Modifier.padding(20.dp), color = SoftText)
                }
            }
        } else {
            items(scans.take(3).size) { index ->
                val scan = scans[index]
                ScanRow(scan, onClick = { onOpenScan(scan.id) })
            }
        }
    }
}
