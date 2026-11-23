package com.example.foodfacts.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.example.foodfacts.ui.components.*
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning

@Composable
fun ScanScreen(onRecordBarcode: (String, String) -> String?, onOpenResult: (String) -> Unit, onOcr: () -> Unit) {
    val context = LocalContext.current
    val scanner = remember(context) { GmsBarcodeScanning.getClient(context) }
    var manualCode by rememberSaveable { mutableStateOf("") }
    var status by remember { mutableStateOf("") }
    var isScanning by remember { mutableStateOf(false) }

    Column(
        modifier = Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(20.dp)
    ) {
        PageHeader("Scan food", "Scan an EAN/UPC barcode or type its number.")
        Card(
            shape = RoundedCornerShape(24.dp),
            colors = CardDefaults.cardColors(containerColor = Mint)
        ) {
            Column(
                modifier = Modifier.fillMaxWidth().padding(24.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(14.dp)
            ) {
                Text("▥", style = MaterialTheme.typography.displayLarge, color = BrandGreen)
                Text("Barcode camera", style = MaterialTheme.typography.titleLarge)
                Text("The Google Code Scanner opens your camera and reads a supported retail barcode.", color = SoftText)
                Button(
                    enabled = !isScanning,
                    modifier = Modifier.fillMaxWidth(),
                    onClick = {
                        status = ""
                        isScanning = true
                        try {
                            scanner.startScan()
                                .addOnSuccessListener { barcode ->
                                    val id = onRecordBarcode(barcode.rawValue.orEmpty(), "camera")
                                    if (id == null) status = "The barcode was not a valid GTIN-8/12/13/14."
                                    else onOpenResult(id)
                                }
                                .addOnCanceledListener { status = "Scanning cancelled." }
                                .addOnFailureListener { error -> status = "Scanner error: ${error.localizedMessage ?: "unknown error"}" }
                                .addOnCompleteListener { isScanning = false }
                        } catch (error: Exception) {
                            isScanning = false
                            status = "Unable to open scanner: ${error.localizedMessage ?: "unknown error"}"
                        }
                    }
                ) { Text(if (isScanning) "Opening scanner…" else "Open camera scanner") }
            }
        }
        Text("Or enter a barcode", style = MaterialTheme.typography.titleMedium)
        OutlinedTextField(
            value = manualCode,
            onValueChange = { manualCode = it.filter(Char::isDigit).take(14) },
            label = { Text("GTIN / EAN / UPC") },
            supportingText = { Text("8, 12, 13 or 14 digits, including a valid check digit") },
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
            singleLine = true,
            modifier = Modifier.fillMaxWidth()
        )
        OutlinedButton(
            onClick = {
                val id = onRecordBarcode(manualCode, "manual")
                if (id == null) status = "Invalid barcode. Check the length and final check digit."
                else {
                    status = ""
                    manualCode = ""
                    onOpenResult(id)
                }
            },
            modifier = Modifier.fillMaxWidth()
        ) { Text("Save and view barcode") }
        if (status.isNotBlank()) Text(status, color = MaterialTheme.colorScheme.error)
        HorizontalDivider()
        Text("Ingredient-label OCR", style = MaterialTheme.typography.titleLarge)
        Text("Photograph an ingredients list, review the text, and save your correction locally.", color = SoftText)
        Button(onClick = onOcr, modifier = Modifier.fillMaxWidth()) { Text("Open ingredient OCR") }
        Text(
            "Barcode results are saved locally. BDA product lookup and DL NOVA prediction are not connected yet.",
            color = SoftText,
            style = MaterialTheme.typography.bodySmall
        )
    }
}
