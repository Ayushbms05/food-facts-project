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
        CompactInsightsSections.bind(view)
        FixtureInsightsCard.bind(this, view)
        collectFlow(viewModel.stats) { state ->
            binding.tvError.setVisible(state is LoadState.Failed)
            binding.localAnalysisSection.setVisible(state is LoadState.Loaded)
            binding.insightSummary.setVisible(state is LoadState.Loaded)
            binding.insightLocalDetails.setVisible(state is LoadState.Loaded)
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
        binding.insightScans.text = stats.totalScans.toString()
        row(binding.rowUnique, getString(R.string.insights_unique_gtins), stats.uniqueGtins)
        row(binding.rowRecent, getString(R.string.insights_recent_scans, Stats.RECENT_DAYS), stats.recentScans)
        row(binding.rowCamera, getString(R.string.insights_camera_scans), stats.cameraScans)
        row(binding.rowManual, getString(R.string.insights_manual_scans), stats.manualScans)
        binding.insightNotes.text = stats.ocrNotes.toString()
        binding.insightSaved.text = stats.products.toString()
        val local = stats.localAnalyses
        binding.insightFavorites.text = local.favorites.toString()
        row(binding.rowAnalyses, getString(R.string.local_valid_analyses), local.total)
        row(binding.rowTextOnly, getString(R.string.local_without_prediction), local.withoutPrediction)
        binding.tvAnalysisEmpty.setVisible(local.total == 0)
        binding.localNovaRows.setVisible(local.total > 0)
        listOf(binding.rowNova1, binding.rowNova2, binding.rowNova3, binding.rowNova4)
            .forEachIndexed { index, item ->
                val count = local.counts[index]
                item.label.text = getString(R.string.local_nova_group, index + 1)
                item.value.text = getString(R.string.local_nova_count, count,
                    if (local.total == 0) 0.0 else 100.0 * count / local.total)
                val bars = listOf(binding.scopeNovaBar1, binding.scopeNovaBar2,
                    binding.scopeNovaBar3, binding.scopeNovaBar4)
                bars[index].progress = if (local.total == 0) 0 else
                    (10000.0 * count / local.total + 0.5).toInt().coerceIn(0, 10000)
            }
    }

    override fun onDestroyView() {
        _binding = null
        super.onDestroyView()
    }
}
