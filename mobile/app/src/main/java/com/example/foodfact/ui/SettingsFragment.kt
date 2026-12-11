package com.example.foodfact.ui

import android.os.Bundle
import android.view.View
import androidx.appcompat.app.AppCompatDelegate
import com.example.foodfact.util.ScopeTheme
import androidx.fragment.app.Fragment
import androidx.fragment.app.viewModels
import com.example.foodfact.R
import com.example.foodfact.databinding.FragmentSettingsBinding
import com.example.foodfact.util.collectEvents
import com.example.foodfact.util.confirmDialog

/** Clear each kind of data separately (always asks first) and shows honest integration status. */
class SettingsFragment : Fragment(R.layout.fragment_settings) {
    private var _binding: FragmentSettingsBinding? = null
    private val binding get() = _binding!!
    private val viewModel: SettingsViewModel by viewModels()

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        _binding = FragmentSettingsBinding.bind(view)
        ScopeConnectionSettings.bind(this, binding)
        MobilePilotSettings.bind(this, binding)
        SettingsSections.bind(binding.root)
        val checked = when (ScopeTheme.get(requireContext())) {
            AppCompatDelegate.MODE_NIGHT_NO -> R.id.scopeThemeLight
            AppCompatDelegate.MODE_NIGHT_YES -> R.id.scopeThemeDark
            else -> R.id.scopeThemeSystem
        }
        binding.scopeThemeGroup.check(checked)
        binding.scopeThemeGroup.setOnCheckedChangeListener { _, id ->
            val mode = when (id) {
                R.id.scopeThemeLight -> AppCompatDelegate.MODE_NIGHT_NO
                R.id.scopeThemeDark -> AppCompatDelegate.MODE_NIGHT_YES
                R.id.scopeThemeSystem -> AppCompatDelegate.MODE_NIGHT_FOLLOW_SYSTEM
                else -> return@setOnCheckedChangeListener
            }
            ScopeTheme.select(requireContext().applicationContext, mode)
        }

        binding.btnClearScans.setOnClickListener {
            confirmDialog(R.string.clear_scans_title, R.string.clear_scans_message, R.string.clear) { viewModel.clearScans() }
        }
        binding.btnClearNotes.setOnClickListener {
            confirmDialog(R.string.clear_notes_title, R.string.clear_notes_message, R.string.clear) { viewModel.clearNotes() }
        }
        binding.btnClearProducts.setOnClickListener {
            confirmDialog(R.string.clear_products_title, R.string.clear_products_message, R.string.clear) { viewModel.clearProducts() }
        }

        val version = runCatching {
            requireContext().packageManager.getPackageInfo(requireContext().packageName, 0).versionName
        }.getOrNull() ?: "?"
        binding.tvAbout.text = getString(R.string.settings_about_body, version)

        collectEvents(viewModel.events)
    }

    override fun onDestroyView() {
        binding.scopeThemeGroup.setOnCheckedChangeListener(null)
        _binding = null
        super.onDestroyView()
    }
}
