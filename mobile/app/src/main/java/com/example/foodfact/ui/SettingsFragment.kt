package com.example.foodfact.ui

import android.os.Bundle
import android.view.View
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
        _binding = null
        super.onDestroyView()
    }
}
