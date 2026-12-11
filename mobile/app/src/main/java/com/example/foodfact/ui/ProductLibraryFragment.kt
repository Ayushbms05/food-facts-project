package com.example.foodfact.ui

import android.os.Bundle
import android.view.View
import androidx.core.widget.doAfterTextChanged
import androidx.fragment.app.Fragment
import androidx.fragment.app.viewModels
import androidx.navigation.fragment.findNavController
import androidx.recyclerview.widget.LinearLayoutManager
import com.example.foodfact.R
import com.example.foodfact.databinding.FragmentProductLibraryBinding
import com.example.foodfact.util.LoadState
import com.example.foodfact.util.collectEvents
import com.example.foodfact.util.collectFlow
import com.example.foodfact.util.confirmDialog
import com.example.foodfact.util.openProductEditor
import com.example.foodfact.util.setVisible
import com.example.foodfact.util.stringArgs

/** Saved product drafts: search, favorite, delete, open, and tick exactly two to compare. */
class ProductLibraryFragment : Fragment(R.layout.fragment_product_library) {
    private var _binding: FragmentProductLibraryBinding? = null
    private val binding get() = _binding!!
    private val viewModel: LibraryViewModel by viewModels()

    private lateinit var adapter: ProductAdapter
    private var selectedIds: List<String> = emptyList()

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        _binding = FragmentProductLibraryBinding.bind(view)

        adapter = ProductAdapter(
            onOpen = { openProductEditor(productId = it.product.id) },
            onToggleSelected = { viewModel.toggleSelected(it.product.id) },
            onToggleFavorite = { viewModel.toggleFavorite(it.product) },
            onDelete = { row ->
                confirmDialog(R.string.delete_product_title, R.string.delete_product_message, R.string.delete) {
                    viewModel.delete(row.product)
                }
            }
        )
        binding.list.layoutManager = LinearLayoutManager(requireContext())
        binding.list.adapter = adapter

        binding.editSearch.setText(viewModel.query.value)
        binding.editSearch.doAfterTextChanged { viewModel.setQuery(it?.toString().orEmpty()) }
        binding.btnNewProduct.setOnClickListener { openProductEditor() }
        binding.btnCompare.setOnClickListener {
            if (selectedIds.size == 2) {
                findNavController().navigate(
                    R.id.compareFragment, stringArgs("firstId" to selectedIds[0], "secondId" to selectedIds[1])
                )
            }
        }

        collectFlow(viewModel.ui) { state ->
            binding.progress.setVisible(state is LoadState.Loading)
            binding.tvLibraryCount.setVisible(state is LoadState.Loaded)
            if (state !is LoadState.Loaded) {
                selectedIds = emptyList()
                binding.btnCompare.isEnabled = false
                binding.btnCompare.text = getString(R.string.library_compare_count, 0)
                binding.tvCompareHint.text = getString(R.string.scope_library_select_hint)
            }
            when (state) {
                is LoadState.Loaded -> {
                    selectedIds = state.data.selectedIds
                    adapter.submitList(state.data.rows)
                    binding.tvLibraryCount.text = getString(R.string.scope_library_count, state.data.rows.size, state.data.totalProducts)
                    binding.tvMessage.setVisible(state.data.rows.isEmpty())
                    binding.tvMessage.text = getString(
                        if (state.data.totalProducts == 0) R.string.scope_library_empty_products else R.string.library_no_match
                    )
                    binding.btnCompare.isEnabled = selectedIds.size == 2
                    binding.btnCompare.text = getString(R.string.library_compare_count, selectedIds.size)
                    binding.tvCompareHint.text = getString(when (selectedIds.size) {
                        0 -> R.string.scope_library_select_hint
                        1 -> R.string.scope_library_select_one
                        else -> R.string.scope_library_select_ready
                    })
                }
                is LoadState.Failed -> {
                    adapter.submitList(emptyList())
                    binding.tvMessage.setVisible(true)
                    binding.tvMessage.text = getString(R.string.error_load, state.message)
                }
                LoadState.Loading -> {
                    adapter.submitList(emptyList())
                    binding.tvMessage.setVisible(false)
                }
            }
        }
        collectEvents(viewModel.events)
    }

    override fun onDestroyView() {
        binding.list.adapter = null
        _binding = null
        super.onDestroyView()
    }
}
