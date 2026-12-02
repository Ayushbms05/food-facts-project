package com.example.foodfact

import android.os.Bundle
import androidx.activity.enableEdgeToEdge
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.content.res.AppCompatResources
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.isVisible
import androidx.core.view.updatePadding
import androidx.navigation.fragment.NavHostFragment
import androidx.navigation.ui.setupWithNavController
import com.example.foodfact.databinding.ActivityMainBinding

/**
 * The only Activity. It hosts the toolbar, the bottom tab bar and the NavHostFragment that swaps screens.
 * Toolbar Back and the system Back button both go through onBackPressedDispatcher, so they always behave the same.
 */
class MainActivity : AppCompatActivity() {
    private lateinit var binding: ActivityMainBinding

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)
        // Decorative Home-only brand; keep real text and ordinary destination titles.
        val homeBrand = layoutInflater.inflate(R.layout.view_scope_home_brand, binding.toolbar, false)
        homeBrand.isVisible = false
        binding.toolbar.addView(homeBrand)

        // Keep content out from under the status bar, and above the keyboard / gesture bar.
        ViewCompat.setOnApplyWindowInsetsListener(binding.root) { view, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars())
            val keyboard = insets.getInsets(WindowInsetsCompat.Type.ime())
            view.updatePadding(left = bars.left, top = bars.top, right = bars.right, bottom = maxOf(bars.bottom, keyboard.bottom))
            WindowInsetsCompat.CONSUMED
        }

        val host = supportFragmentManager.findFragmentById(R.id.nav_host) as NavHostFragment
        val navController = host.navController
        binding.bottomNav.setupWithNavController(navController)

        val tabs = setOf(R.id.homeFragment, R.id.scanFragment, R.id.historyFragment, R.id.insightsFragment, R.id.settingsFragment)
        navController.addOnDestinationChangedListener { _, destination, _ ->
            val isTab = destination.id in tabs
            binding.bottomNav.isVisible = isTab                       // secondary screens get the full height
            val isHome = destination.id == R.id.homeFragment
            binding.toolbar.title = if (isHome) null else destination.label
            homeBrand.isVisible = isHome
            binding.toolbar.navigationIcon = if (isTab) null else AppCompatResources.getDrawable(this, R.drawable.ic_arrow_back)
        }
        binding.toolbar.setNavigationContentDescription(R.string.back)
        binding.toolbar.setNavigationOnClickListener { onBackPressedDispatcher.onBackPressed() }
    }
}
