package com.example.foodfacts.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import com.example.foodfacts.data.model.ScanRecord
import com.example.foodfacts.data.model.OcrNote
import com.example.foodfacts.ui.components.*

@Composable
fun InsightsScreen(scans: List<ScanRecord>, notes: List<OcrNote>) {
    val camera = scans.count { it.source == "camera" }
    val manual = scans.count { it.source == "manual" }
    val uniqueProducts = scans.map { it.gtin14 }.distinct().size
    val last7Days = scans.count { it.scannedAt >= System.currentTimeMillis() - 7L * 24 * 60 * 60 * 1000 }
    val total = scans.size

    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp), verticalArrangement = Arrangement.spacedBy(18.dp)) {
        PageHeader("Your insights", "Real statistics from the barcodes saved on this device.")
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            InfoTile("All scans", "$total", Modifier.weight(1f))
            InfoTile("Unique codes", "$uniqueProducts", Modifier.weight(1f))
        }
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            InfoTile("Last 7 days", "$last7Days", Modifier.weight(1f))
            InfoTile("Camera scans", "$camera", Modifier.weight(1f))
        }
        Card(shape = RoundedCornerShape(22.dp), colors = CardDefaults.cardColors(containerColor = Color.White)) {
            Column(Modifier.fillMaxWidth().padding(20.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                Text("How products were entered", style = MaterialTheme.typography.titleMedium)
                Text("Camera: $camera  ·  Manual: $manual", color = SoftText)
                LinearProgressIndicator(
                    progress = { if (total == 0) 0f else camera.toFloat() / total },
                    modifier = Modifier.fillMaxWidth(),
                    color = BrandGreen,
                    trackColor = Mint
                )
                Text("Green represents camera scans; the remainder were manually entered.", color = SoftText, style = MaterialTheme.typography.bodySmall)
            }
        }
        Card(colors = CardDefaults.cardColors(containerColor = Color.White)) {
            Column(Modifier.fillMaxWidth().padding(20.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Label OCR activity", style = MaterialTheme.typography.titleMedium)
                Text("${notes.size} saved text notes · ${notes.count { it.wasEdited }} corrected after recognition", color = SoftText)
                Text("These are text-editing statistics, not a measure of OCR accuracy.", color = SoftText, style = MaterialTheme.typography.bodySmall)
            }
        }
        Card(colors = CardDefaults.cardColors(containerColor = Mint)) {
            Text(
                "NOVA category charts will be enabled when the BDA product lookup and DL prediction services are connected. We are not inventing NOVA results from bare barcodes.",
                Modifier.padding(20.dp), color = DarkGreen
            )
        }
    }
}
