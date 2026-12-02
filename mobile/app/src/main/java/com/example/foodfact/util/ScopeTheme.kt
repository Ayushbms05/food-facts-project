package com.example.foodfact.util

import android.content.Context
import androidx.appcompat.app.AppCompatDelegate

object ScopeTheme {
    private const val FILE = "scope_appearance"
    private const val KEY = "night_mode"

    fun get(context: Context): Int {
        val mode = context.getSharedPreferences(FILE, Context.MODE_PRIVATE)
            .getInt(KEY, AppCompatDelegate.MODE_NIGHT_FOLLOW_SYSTEM)
        return when (mode) {
            AppCompatDelegate.MODE_NIGHT_NO, AppCompatDelegate.MODE_NIGHT_YES -> mode
            else -> AppCompatDelegate.MODE_NIGHT_FOLLOW_SYSTEM
        }
    }

    fun apply(context: Context) {
        AppCompatDelegate.setDefaultNightMode(get(context))
    }

    fun select(context: Context, mode: Int) {
        require(mode == AppCompatDelegate.MODE_NIGHT_FOLLOW_SYSTEM ||
            mode == AppCompatDelegate.MODE_NIGHT_NO || mode == AppCompatDelegate.MODE_NIGHT_YES)
        if (get(context) == mode) return
        context.getSharedPreferences(FILE, Context.MODE_PRIVATE).edit().putInt(KEY, mode).apply()
        AppCompatDelegate.setDefaultNightMode(mode)
    }
}
