package com.example.foodfact.ui

import android.os.Bundle
import android.view.View
import androidx.activity.OnBackPressedCallback
import androidx.core.widget.doAfterTextChanged
import androidx.fragment.app.Fragment
import androidx.fragment.app.viewModels
import androidx.navigation.fragment.findNavController
import com.example.foodfact.R
import com.example.foodfact.databinding.FragmentProductEditorBinding
import com.example.foodfact.util.collectEvents
import com.example.foodfact.util.collectFlow
import com.example.foodfact.util.hideKeyboard
import com.example.foodfact.util.setVisible
import com.google.android.material.dialog.MaterialAlertDialogBuilder

/** Create or edit a product draft. Stays open until Room confirms the save; errors appear above the Save button. */
class ProductEditorFragment : Fragment(R.layout.fragment_product_editor) {
    private var _binding: FragmentProductEditorBinding? = null
    private val binding get() = _binding!!
    private val viewModel: ProductEditorViewModel by viewModels()

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        _binding = FragmentProductEditorBinding.bind(view)

        binding.editName.doAfterTextChanged { viewModel.onNameChanged(it?.toString().orEmpty()) }
        binding.editBarcode.doAfterTextChanged { viewModel.onBarcodeChanged(it?.toString().orEmpty()) }
        binding.editIngredients.doAfterTextChanged { viewModel.onIngredientsChanged(it?.toString().orEmpty()) }
        binding.btnSave.setOnClickListener {
            binding.root.hideKeyboard()
            viewModel.save()
        }

        // Back (toolbar arrow or system button) asks before throwing away a dirty draft.
        val backCallback = object : OnBackPressedCallback(false) {
            override fun handleOnBackPressed() {
                MaterialAlertDialogBuilder(requireContext())
                    .setTitle(R.string.discard_title)
                    .setMessage(R.string.discard_product_message)
                    .setNegativeButton(R.string.keep_editing, null)
                    .setPositiveButton(R.string.discard) { _, _ ->
                        isEnabled = false
                        findNavController().popBackStack()
                    }
                    .show()
            }
        }
        requireActivity().onBackPressedDispatcher.addCallback(viewLifecycleOwner, backCallback)
        collectFlow(viewModel.isDirty) { backCallback.isEnabled = it }

        // Write ViewModel text into the fields only when it differs (keeps the cursor where the user left it).
        collectFlow(viewModel.name) { if (binding.editName.text.toString() != it) binding.editName.setText(it) }
        collectFlow(viewModel.barcode) { if (binding.editBarcode.text.toString() != it) binding.editBarcode.setText(it) }
        collectFlow(viewModel.ingredients) { if (binding.editIngredients.text.toString() != it) binding.editIngredients.setText(it) }

        collectFlow(viewModel.ui) { ui ->
            val editable = ui.ready && !ui.saving
            binding.progressLoad.setVisible(!ui.ready && ui.saveError == null)
            binding.progressSave.setVisible(ui.saving)
            binding.editName.isEnabled = editable
            binding.editBarcode.isEnabled = editable
            binding.editIngredients.isEnabled = editable
            binding.btnSave.isEnabled = editable
            binding.inputName.error = ui.nameError?.let { getString(it) }
            binding.inputBarcode.error = ui.barcodeError?.let { getString(it) }
            binding.tvSaveError.setVisible(ui.saveError != null)
            binding.tvSaveError.text = ui.saveError
        }
        collectEvents(viewModel.events) { findNavController().popBackStack() }
    }

    override fun onDestroyView() {
        _binding = null
        super.onDestroyView()
    }
}
