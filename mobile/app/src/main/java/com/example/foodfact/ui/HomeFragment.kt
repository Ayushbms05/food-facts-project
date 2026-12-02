package com.example.foodfact.ui

import android.os.Bundle
import android.view.View
import androidx.fragment.app.Fragment
import androidx.fragment.app.viewModels
import androidx.navigation.fragment.findNavController
import com.example.foodfact.R
import com.example.foodfact.databinding.FragmentHomeBinding
import com.example.foodfact.databinding.ViewDashboardCardBinding
import com.example.foodfact.util.LoadState
import com.example.foodfact.util.collectFlow
import com.example.foodfact.util.navigateToTab
import com.example.foodfact.util.setVisible

/** Home: real counts from Room and shortcuts to the main features. */
class HomeFragment : Fragment(R.layout.fragment_home) {
    private var _binding: FragmentHomeBinding? = null
    private val binding get() = _binding!!
    private val viewModel: StatsViewModel by viewModels()

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        _binding = FragmentHomeBinding.bind(view)
        val nav = findNavController()
        // Each tile = icon + title + hint + what happens on tap.
        setUpTile(binding.cardScan, R.drawable.ic_scope_scan, R.string.home_scan, R.string.home_scan_hint) {
            nav.navigateToTab(R.id.scanFragment)
        }
        setUpTile(binding.cardOcr, R.drawable.ic_scope_analysis, R.string.home_ocr, R.string.home_ocr_hint) {
            nav.navigate(R.id.ocrFragment)
        }
        setUpTile(binding.cardProducts, R.drawable.ic_scope_bookmark, R.string.home_products, R.string.home_products_hint) {
            nav.navigate(R.id.libraryFragment)
        }
        setUpTile(binding.cardHistory, R.drawable.ic_scope_history, R.string.home_history, R.string.home_history_hint) {
            nav.navigateToTab(R.id.historyFragment)
        }

        collectFlow(viewModel.stats) { state ->
            binding.tvError.setVisible(state is LoadState.Failed)
            when (state) {
                is LoadState.Loaded -> {
                    binding.tvScanCount.text = state.data.totalScans.toString()
                    binding.tvNoteCount.text = state.data.ocrNotes.toString()
                    binding.tvProductCount.text = state.data.products.toString()
                }
                is LoadState.Failed -> binding.tvError.text = getString(R.string.error_load, state.message)
                LoadState.Loading -> Unit
            }
        }
    }

    private fun setUpTile(tile: ViewDashboardCardBinding, iconRes: Int, titleRes: Int, hintRes: Int, onClick: () -> Unit) {
        tile.icon.setImageResource(iconRes)
        tile.tvTitle.setText(titleRes)
        tile.tvSubtitle.setText(hintRes)
        tile.root.setOnClickListener { onClick() }
    }

    override fun onDestroyView() {
        _binding = null          // release the views so the destroyed Fragment view can be garbage collected
        super.onDestroyView()
    }
}
