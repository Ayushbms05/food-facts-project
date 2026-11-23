package com.example.foodfacts.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.example.foodfacts.data.model.SavedProduct
import com.example.foodfacts.domain.IngredientComparison
import com.example.foodfacts.ui.components.*

@Composable
fun CompareProductsScreen(first: SavedProduct, second: SavedProduct, onBack: () -> Unit) {
    val result = IngredientComparison.compare(first, second)
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp)
    ) {
        TextButton(onClick = onBack) { Text("← Back to saved products") }
        PageHeader("Compare ingredients", "Local text comparison only · not a health or NOVA score")
        Card(colors = CardDefaults.cardColors(containerColor = Mint)) {
            Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(first.name, style = MaterialTheme.typography.titleMedium)
                Text("versus", color = SoftText)
                Text(second.name, style = MaterialTheme.typography.titleMedium)
                Text("Both lists come from your saved drafts; neither is independently verified.", color = SoftText)
            }
        }
        ComparisonSection("Shared ingredient entries", result.shared)
        ComparisonSection("Only in ${first.name}", result.onlyFirst)
        ComparisonSection("Only in ${second.name}", result.onlySecond)
        Text(
            "Comparison is case-insensitive string matching after splitting by commas, semicolons and lines outside parentheses. Synonyms, ingredient percentages, formulations and OCR errors are not resolved.",
            color = SoftText,
            style = MaterialTheme.typography.bodySmall
        )
    }
}

@Composable
private fun ComparisonSection(title: String, items: List<String>) {
    Card {
        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("$title (${items.size})", style = MaterialTheme.typography.titleMedium)
            if (items.isEmpty()) Text("None detected", color = SoftText)
            else items.forEach { Text("• $it") }
        }
    }
}
