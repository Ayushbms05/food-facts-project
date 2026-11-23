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
    var showProducts by rememberSaveable { mutableStateOf(false) }
    var prefillBarcode by rememberSaveable { mutableStateOf("") }
    var prefillIngredients by rememberSaveable { mutableStateOf("") }
    var prefillSource by rememberSaveable { mutableStateOf("manual") }

    val scans = viewModel.scans
    val notes = viewModel.ocrNotes
    val products = viewModel.savedProducts

    fun openProducts(barcode: String = "", ingredients: String = "", source: String = "manual") {
        prefillBarcode = barcode
        prefillIngredients = ingredients
        prefillSource = source
        showOcr = false
        selectedScanId = null
        showProducts = true
    }

    BackHandler(enabled = showProducts || showOcr || selectedScanId != null || tab != "home") {
        when {
            showProducts -> showProducts = false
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
                if (selectedScanId == null && !showOcr && !showProducts) {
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
                    showProducts -> SavedProductsScreen(
                        products = products,
                        loading = viewModel.savedProductsLoading,
                        storageError = viewModel.productStorageError,
                        onSave = viewModel::saveProduct,
                        onDelete = viewModel::deleteProduct,
                        onFavorite = viewModel::toggleFavoriteProduct,
                        onBack = { showProducts = false },
                        prefillBarcode = prefillBarcode,
                        prefillIngredients = prefillIngredients,
                        prefillSource = prefillSource
                    )
                    showOcr -> IngredientOcrScreen(
                        notes = notes,
                        onSaveNote = viewModel::saveOcrNote,
                        onDeleteNote = viewModel::deleteOcrNote,
                        onCreateProductFromText = { openProducts(ingredients = it, source = "ocr_reviewed") },
                        onBack = { showOcr = false }
                    )
                    selectedScanId != null -> DetailsScreen(
                        scan = viewModel.findScan(selectedScanId!!),
                        onBack = { selectedScanId = null },
                        onDelete = { viewModel.deleteScan(selectedScanId!!) },
                        onCreateProduct = { openProducts(barcode = it) }
                    )
                    tab == "home" -> HomeScreen(
                        scans = scans,
                        ocrNoteCount = notes.size,
                        savedProductCount = products.size,
                        onScan = { tab = "scan" },
                        onOcr = { showOcr = true },
                        onSavedProducts = { openProducts() },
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
                        savedProductCount = products.size,
                        onOpenOcr = { showOcr = true },
                        onOpenProducts = { openProducts() },
                        onOpenScan = { selectedScanId = it },
                        onScan = { tab = "scan" }
                    )
                    tab == "insights" -> InsightsScreen(scans = scans, notes = notes)
                    tab == "settings" -> SettingsScreen(
                        savedCount = scans.size,
                        ocrSavedCount = notes.size,
                        productCount = products.size,
                        onClearHistory = viewModel::clearHistory,
                        onClearOcr = viewModel::clearOcrNotes,
                        onClearProducts = viewModel::clearProducts
                    )
                }
            }
        }
    }
}
