package com.example.foodfacts

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import com.example.foodfacts.data.local.ScanRepository
import com.example.foodfacts.data.local.OcrNoteRepository
import com.example.foodfacts.data.local.SavedProductRepository
import com.example.foodfacts.ui.FoodFactsApp
import com.example.foodfacts.ui.FoodFactsViewModel

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val appViewModel = ViewModelProvider(
            this,
            object : ViewModelProvider.Factory {
                override fun <T : ViewModel> create(modelClass: Class<T>): T {
                    require(modelClass.isAssignableFrom(FoodFactsViewModel::class.java))
                    @Suppress("UNCHECKED_CAST")
                    return FoodFactsViewModel(
                        ScanRepository(applicationContext),
                        OcrNoteRepository(applicationContext),
                        SavedProductRepository(applicationContext)
                    ) as T
                }
            }
        )[FoodFactsViewModel::class.java]

        setContent { FoodFactsApp(appViewModel) }
    }
}
