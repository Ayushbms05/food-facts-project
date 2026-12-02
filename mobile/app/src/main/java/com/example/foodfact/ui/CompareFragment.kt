package com.example.foodfact.ui

import android.os.Bundle
import android.view.View
import androidx.fragment.app.Fragment
import androidx.fragment.app.viewModels
import com.example.foodfact.R
import com.example.foodfact.databinding.FragmentCompareBinding
import com.example.foodfact.util.collectFlow
import com.example.foodfact.util.setVisible

/** Shows which ingredient entries two products share and which only one has. Text comparison only. */
class CompareFragment : Fragment(R.layout.fragment_compare) {
    private var _binding: FragmentCompareBinding? = null
    private val binding get() = _binding!!
    private val viewModel: CompareViewModel by viewModels()

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        _binding = FragmentCompareBinding.bind(view)

        collectFlow(viewModel.state) { state ->
            binding.progress.setVisible(state is CompareState.Loading)
            binding.content.setVisible(state is CompareState.Ready)
            binding.tvError.setVisible(state is CompareState.Error)
            when (state) {
                is CompareState.Error -> binding.tvError.text = getString(state.messageRes)
                is CompareState.Ready -> {
                    val diff = state.difference
                    binding.tvProducts.setText(R.string.scope_compare_heading)
                    binding.scopeCompareName1.text = state.first.name
                    binding.scopeCompareName2.text = state.second.name
                    binding.tvRecordedNova.text = catalogueMetadata(requireContext(), state.first)
                    binding.scopeCompareMetadataTwo.text = catalogueMetadata(requireContext(), state.second)
                    binding.titleShared.text = getString(R.string.compare_shared, diff.shared.size)
                    binding.titleFirst.text = getString(R.string.compare_only, state.first.name, diff.onlyFirst.size)
                    binding.titleSecond.text = getString(R.string.compare_only, state.second.name, diff.onlySecond.size)
                    binding.tvShared.text = bullets(diff.shared)
                    binding.tvFirst.text = bullets(diff.onlyFirst)
                    binding.tvSecond.text = bullets(diff.onlySecond)
                }
                CompareState.Loading -> Unit
            }
        }
    }

    private fun bullets(items: List<String>): String =
        if (items.isEmpty()) getString(R.string.compare_none) else items.joinToString("\n") { "• $it" }

    override fun onDestroyView() {
        _binding = null
        super.onDestroyView()
    }
}
