package com.example.foodfact

import android.app.Application
import com.example.foodfact.data.AppDatabase
import com.example.foodfact.data.FoodRepository

/** Holds the one database + repository for the whole app (created on first use). */
class FoodFactsApp : Application() {
    override fun onCreate() {
        super.onCreate()
        com.example.foodfact.util.ScopeTheme.apply(this)
    }

    val repository: FoodRepository by lazy { FoodRepository(AppDatabase.build(this)) }
}
