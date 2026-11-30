package com.example.foodfact.ui

import android.os.Bundle
import android.view.View
import androidx.fragment.app.Fragment
import androidx.fragment.app.viewModels
import com.example.foodfact.R
import com.example.foodfact.databinding.FragmentInsightsBinding
import com.example.foodfact.databinding.ViewStatRowBinding
import com.example.foodfact.util.LoadState
import com.example.foodfact.util.Stats
import com.example.foodfact.util.collectFlow
import com.example.foodfact.util.setVisible

/** Plain numbers calculated from what is really stored. */
class InsightsFragment : Fragment(R.layout.fragment_insights) {
    private var _binding: FragmentInsightsBinding? = null
    private val binding get() = _binding!!
    private val viewModel: StatsViewModel by viewModels()

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        _binding = FragmentInsightsBinding.bind(view)
        collectFlow(viewModel.stats) { state ->
            binding.tvError.setVisible(state is LoadState.Failed)
            when (state) {
                is LoadState.Loaded -> show(state.data)
                is LoadState.Failed -> binding.tvError.text = getString(R.string.error_load, state.message)
                LoadState.Loading -> Unit
            }
        }
    }

    private fun show(stats: Stats) {
        fun row(row: ViewStatRowBinding, label: String, value: Int) {
            row.label.text = label
            row.value.text = value.toString()
        }
        row(binding.rowTotal, getString(R.string.insights_total_scans), stats.totalScans)
        row(binding.rowUnique, getString(R.string.insights_unique_gtins), stats.uniqueGtins)
        row(binding.rowRecent, getString(R.string.insights_recent_scans, Stats.RECENT_DAYS), stats.recentScans)
        row(binding.rowCamera, getString(R.string.insights_camera_scans), stats.cameraScans)
        row(binding.rowManual, getString(R.string.insights_manual_scans), stats.manualScans)
        row(binding.rowNotes, getString(R.string.insights_ocr_notes), stats.ocrNotes)
        row(binding.rowProducts, getString(R.string.insights_products), stats.products)
    }

    override fun onDestroyView() {
        _binding = null
        super.onDestroyView()
    }
}
