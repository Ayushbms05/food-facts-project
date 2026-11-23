package com.example.foodfacts.ui.components

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.example.foodfacts.data.model.ScanRecord
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

val BrandGreen = Color(0xFF176B53)
val DarkGreen = Color(0xFF143E34)
val Mint = Color(0xFFE6F4EC)
val Canvas = Color(0xFFF7F9F6)
val SoftText = Color(0xFF56665F)

@Composable
fun PageHeader(title: String, subtitle: String) {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(title, style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
        Text(subtitle, color = SoftText, style = MaterialTheme.typography.bodyMedium)
    }
}

@Composable
fun InfoTile(label: String, value: String, modifier: Modifier = Modifier) {
    Card(
        modifier = modifier,
        shape = RoundedCornerShape(20.dp),
        colors = CardDefaults.cardColors(containerColor = Color.White)
    ) {
        Column(modifier = Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(label, color = SoftText, style = MaterialTheme.typography.labelMedium)
            Text(value, color = DarkGreen, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        }
    }
}

@Composable
fun ScanRow(scan: ScanRecord, onClick: () -> Unit, modifier: Modifier = Modifier) {
    Card(
        modifier = modifier.fillMaxWidth().clickable(onClick = onClick),
        shape = RoundedCornerShape(18.dp),
        colors = CardDefaults.cardColors(containerColor = Color.White)
    ) {
        Row(
            modifier = Modifier.padding(16.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Surface(color = Mint, shape = RoundedCornerShape(14.dp)) {
                Text("▥", modifier = Modifier.padding(14.dp), color = BrandGreen)
            }
            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(scan.rawBarcode, fontWeight = FontWeight.SemiBold)
                Text(
                    "${scan.source.replaceFirstChar { it.uppercase() }} · ${formatScanTime(scan.scannedAt)}",
                    color = SoftText,
                    style = MaterialTheme.typography.bodySmall
                )
            }
            Text("›", style = MaterialTheme.typography.headlineSmall, color = BrandGreen)
        }
    }
}

fun formatScanTime(epochMillis: Long): String =
    SimpleDateFormat("dd MMM, hh:mm a", Locale.getDefault()).format(Date(epochMillis))
