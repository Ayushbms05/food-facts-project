package com.example.foodfacts.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import com.example.foodfacts.ui.components.*
import com.example.foodfacts.ui.screens.*

private data class MainTab(val route: String, val label: String, val symbol: String)

private val tabs = listOf(
    MainTab("home", "Home", "⌂"),
    MainTab("scan", "Scan", "▥"),
    MainTab("history", "History", "◷"),
    MainTab("insights", "Insights", "▤"),
    MainTab("settings", "Settings", "⚙")
)

@Composable
fun FoodFactsApp(viewModel: FoodFactsViewModel) {
    var tab by rememberSaveable { mutableStateOf("home") }
    var selectedScanId by rememberSaveable { mutableStateOf<String?>(null) }
    var showOcr by rememberSaveable { mutableStateOf(false) }
    val scans = viewModel.scans
    val notes = viewModel.ocrNotes

    BackHandler(enabled = showOcr || selectedScanId != null || tab != "home") {
        when {
            showOcr -> showOcr = false
            selectedScanId != null -> selectedScanId = null
            else -> tab = "home"
        }
    }

    val colors = lightColorScheme(
        primary = BrandGreen,
        onPrimary = androidx.compose.ui.graphics.Color.White,
        background = Canvas,
        surface = androidx.compose.ui.graphics.Color.White,
        secondaryContainer = Mint
    )

    MaterialTheme(colorScheme = colors) {
        Scaffold(
            containerColor = Canvas,
            bottomBar = {
                if (selectedScanId == null && !showOcr) {
                    NavigationBar(containerColor = androidx.compose.ui.graphics.Color.White) {
                        tabs.forEach { item ->
                            NavigationBarItem(
                                selected = tab == item.route,
                                onClick = { tab = item.route },
                                icon = { Text(item.symbol, style = MaterialTheme.typography.titleLarge) },
                                label = { Text(item.label) },
                                alwaysShowLabel = true
                            )
                        }
                    }
                }
            }
        ) { safePadding ->
            Box(modifier = Modifier.fillMaxSize().padding(safePadding)) {
                when {
                    showOcr -> IngredientOcrScreen(
                        notes = notes,
                        onSaveNote = viewModel::saveOcrNote,
                        onDeleteNote = viewModel::deleteOcrNote,
                        onBack = { showOcr = false }
                    )
                    selectedScanId != null -> DetailsScreen(
                        scan = viewModel.findScan(selectedScanId!!),
                        onBack = { selectedScanId = null },
                        onDelete = { viewModel.deleteScan(selectedScanId!!) }
                    )
                    tab == "home" -> HomeScreen(
                        scans = scans,
                        ocrNoteCount = notes.size,
                        onScan = { tab = "scan" },
                        onOcr = { showOcr = true },
                        onHistory = { tab = "history" },
                        onInsights = { tab = "insights" },
                        onOpenScan = { selectedScanId = it }
                    )
                    tab == "scan" -> ScanScreen(
                        onRecordBarcode = viewModel::recordBarcode,
                        onOpenResult = { selectedScanId = it },
                        onOcr = { showOcr = true }
                    )
                    tab == "history" -> HistoryScreen(
                        scans = scans,
                        savedOcrCount = notes.size,
                        onOpenOcr = { showOcr = true },
                        onOpenScan = { selectedScanId = it },
                        onScan = { tab = "scan" }
                    )
                    tab == "insights" -> InsightsScreen(scans = scans, notes = notes)
                    tab == "settings" -> SettingsScreen(
                        savedCount = scans.size,
                        ocrSavedCount = notes.size,
                        onClearHistory = viewModel::clearHistory,
                        onClearOcr = viewModel::clearOcrNotes
                    )
                }
            }
        }
    }
}
