package com.example.foodfact.ui

import android.os.Bundle
import android.view.View
import androidx.fragment.app.Fragment
import androidx.fragment.app.viewModels
import androidx.navigation.fragment.findNavController
import com.example.foodfact.R
import com.example.foodfact.databinding.FragmentHomeBinding
import com.example.foodfact.util.LoadState
import com.example.foodfact.util.collectFlow
import com.example.foodfact.util.navigateToTab
import com.example.foodfact.util.setVisible
import com.google.android.material.dialog.MaterialAlertDialogBuilder

/** Home: real counts from Room and shortcuts to the main features. */
class HomeFragment : Fragment(R.layout.fragment_home) {
    private var _binding: FragmentHomeBinding? = null
    private val binding get() = _binding!!
    private val viewModel: StatsViewModel by viewModels()

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        _binding = FragmentHomeBinding.bind(view)
        val nav = findNavController()
        binding.btnExplorer.setOnClickListener { nav.navigate(R.id.foodExplorerFragment) }
        binding.homeDataUse.setOnClickListener {
            MaterialAlertDialogBuilder(requireContext())
                .setTitle(R.string.refine_data_use)
                .setMessage(R.string.refine_data_use_body)
                .setPositiveButton(android.R.string.ok, null).show()
        }
        // A fresh Home view starts at the top, without focusing a lower card.
        if (savedInstanceState == null) {
            binding.root.requestFocus()
            binding.root.post {
                if (_binding?.root === view) binding.root.scrollTo(0, 0)
            }
        }
        binding.cardScan.setOnClickListener { nav.navigateToTab(R.id.scanFragment) }
        binding.cardOcr.setOnClickListener { nav.navigate(R.id.ocrFragment) }
        binding.cardProducts.setOnClickListener { nav.navigate(R.id.libraryFragment) }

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

    override fun onDestroyView() {
        _binding = null          // release the views so the destroyed Fragment view can be garbage collected
        super.onDestroyView()
    }
}
