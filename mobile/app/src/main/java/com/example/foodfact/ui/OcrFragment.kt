package com.example.foodfact.ui

import android.Manifest
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.provider.Settings
import android.os.Bundle
import android.view.View
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.ContextCompat
import androidx.core.widget.doAfterTextChanged
import androidx.fragment.app.Fragment
import androidx.fragment.app.viewModels
import androidx.navigation.fragment.findNavController
import com.example.foodfact.R
import com.example.foodfact.network.CatalogueApi
import com.example.foodfact.data.ProductSource
import com.example.foodfact.databinding.FragmentOcrBinding
import com.example.foodfact.util.collectEvents
import com.example.foodfact.util.collectFlow
import com.example.foodfact.util.confirmDialog
import com.example.foodfact.util.openProductEditor
import com.example.foodfact.util.setVisible
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.snackbar.Snackbar

/**
 * Ingredient OCR: take a label photo (system camera) or pick an image (system photo picker),
 * read it on the device with ML Kit, then review/edit the text and save it as a note or a product draft.
 *
 * The camera/picker callbacks only talk to the ViewModel (never to the views), so they are safe
 * even when the Activity was recreated while the camera app was open.
 */
class OcrFragment : Fragment(R.layout.fragment_ocr) {
    private var _binding: FragmentOcrBinding? = null
    private val binding get() = _binding!!
    private val viewModel: OcrViewModel by viewModels()
    private var predictionPanel: PredictionPanel? = null
    private var showRawOcr = false
    private var comparisonDialog: AlertDialog? = null
    private val localNetworkPermission = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        predictionPanel?.permissionResult(granted)
    }

    private val takePicture = registerForActivityResult(ActivityResultContracts.TakePicture()) { success ->
        viewModel.onPhotoTaken(success)
    }
    // Asked the first time the user taps "Take photo". The result only touches the ViewModel / a Snackbar.
    private val requestCamera = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) launchCamera() else onCameraPermissionDenied()
    }
    private val pickImage = registerForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        viewModel.onImagePicked(uri)
    }

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        _binding = FragmentOcrBinding.bind(view)
        binding.tvCataloguePrefillNotice.setVisible(
            arguments?.getString("catalogueIngredients")?.isNotBlank() == true &&
                arguments?.getString("noteId") == null)
        predictionPanel = PredictionPanel(this, binding, viewModel) {
            localNetworkPermission.launch(CatalogueApi.LOCAL_PERMISSION)
        }

        binding.btnTakePhoto.setOnClickListener { takePhotoWithPermission() }
        binding.btnPickImage.setOnClickListener {
            try {
                pickImage.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
            } catch (e: ActivityNotFoundException) {
                Snackbar.make(binding.root, R.string.error_no_picker, Snackbar.LENGTH_LONG).show()
            }
        }
        binding.btnCancelOcr.setOnClickListener { viewModel.cancelOcr() }
        showRawOcr = false
        binding.btnToggleRawOcr.setOnClickListener {
            showRawOcr = !showRawOcr
            renderRawOcr()
            if (showRawOcr) binding.scrollOriginalOcr.scrollTo(0, 0)
        }
        binding.btnCompareEnhanced.setOnClickListener {
            val alternative = viewModel.enhancedAlternative.value
            if (viewModel.status.value != OcrStatus.Reading) {
                if (alternative.isNotBlank()) {
                    showReadingComparison(alternative)
                } else {
                    MaterialAlertDialogBuilder(requireContext())
                        .setTitle(R.string.ocr_enhanced_unavailable_title)
                        .setMessage(R.string.ocr_enhanced_unavailable_message)
                        .setPositiveButton(android.R.string.ok, null)
                        .show()
                }
            }
        }
        collectFlow(viewModel.enhancedAlternative) {
            renderRawOcr()
        }
        binding.btnRestoreOriginal.setOnClickListener {
            MaterialAlertDialogBuilder(requireContext())
                .setTitle(R.string.ocr_region_restore_title)
                .setMessage(R.string.ocr_region_restore_message)
                .setNegativeButton(R.string.cancel, null)
                .setPositiveButton(R.string.ocr_region_restore_action) { _, _ ->
                    viewModel.restoreOriginal()
                    predictionPanel?.invalidate()
                }
                .show()
        }
        binding.editReviewed.doAfterTextChanged {
            viewModel.onReviewedTextChanged(it?.toString().orEmpty())
            predictionPanel?.invalidate()
        }
        binding.btnSaveNote.setOnClickListener { predictionPanel?.save() }
        binding.btnDeleteNote.setOnClickListener {
            confirmDialog(R.string.delete_note_title, R.string.delete_note_message, R.string.delete) { viewModel.delete() }
        }
        binding.btnCreateProduct.setOnClickListener {
            val text = binding.editReviewed.text.toString().trim()
            if (text.isEmpty()) Snackbar.make(binding.root, R.string.error_empty_ocr_text, Snackbar.LENGTH_LONG).show()
            else openProductEditor(ingredients = text, source = ProductSource.OCR)
        }

        // Back (toolbar arrow or system button) asks before throwing away unsaved text.
        val backCallback = object : OnBackPressedCallback(false) {
            override fun handleOnBackPressed() {
                MaterialAlertDialogBuilder(requireContext())
                    .setTitle(R.string.discard_title)
                    .setMessage(R.string.discard_note_message)
                    .setNegativeButton(R.string.keep_editing, null)
                    .setPositiveButton(R.string.discard) { _, _ ->
                        isEnabled = false
                        findNavController().popBackStack()
                    }
                    .show()
            }
        }
        requireActivity().onBackPressedDispatcher.addCallback(viewLifecycleOwner, backCallback)

        collectFlow(viewModel.hasUnsavedChanges) { backCallback.isEnabled = it }
        collectFlow(viewModel.reviewedText) { text ->
            if (binding.editReviewed.text.toString() != text) {
                binding.editReviewed.setText(text)
                binding.editReviewed.setSelection(text.length)
            }
        }
        collectFlow(viewModel.originalText) { text ->
            showRawOcr = false
            binding.tvOriginal.text = text
            binding.scrollOriginalOcr.scrollTo(0, 0)
            renderRawOcr()
            predictionPanel?.invalidate()
        }
        collectFlow(viewModel.selectionMode) { mode ->
            val message = when (mode) {
                "candidate" -> R.string.ocr_region_candidate
                "enhanced" -> R.string.ocr_enhanced_selected
                "needs_review" -> R.string.ocr_region_uncertain
                "raw" -> R.string.ocr_region_raw_warning
                else -> null
            }
            binding.tvIngredientSelection.setVisible(message != null)
            if (message != null) binding.tvIngredientSelection.setText(message)
            predictionPanel?.invalidate()
        }
        collectFlow(viewModel.inputSource) { predictionPanel?.invalidate() }
        collectFlow(viewModel.status) {
            renderStatus(it)
            if (it == OcrStatus.Reading) predictionPanel?.invalidate()
            predictionPanel?.refresh()
        }
        collectFlow(viewModel.ready) { ready ->
            binding.progressLoadNote.setVisible(!ready)
            binding.editReviewed.isEnabled = ready
            predictionPanel?.refresh()
        }
        collectFlow(viewModel.isSaved) { saved ->
            binding.btnDeleteNote.setVisible(saved)
            predictionPanel?.refresh()
        }
        collectFlow(viewModel.saving) { predictionPanel?.refresh() }
        collectFlow(viewModel.savedNote) { predictionPanel?.refresh() }
        collectEvents(viewModel.events) { findNavController().popBackStack() }
    }

    /** Camera permission is declared in the manifest, so it must be granted before the camera app can save to us. */
    private fun takePhotoWithPermission() {
        val granted = ContextCompat.checkSelfPermission(requireContext(), Manifest.permission.CAMERA) ==
            PackageManager.PERMISSION_GRANTED
        when {
            granted -> launchCamera()
            shouldShowRequestPermissionRationale(Manifest.permission.CAMERA) ->
                MaterialAlertDialogBuilder(requireContext())
                    .setTitle(R.string.perm_camera_title)
                    .setMessage(R.string.perm_camera_rationale)
                    .setNegativeButton(R.string.cancel, null)
                    .setPositiveButton(R.string.perm_allow) { _, _ -> requestCamera.launch(Manifest.permission.CAMERA) }
                    .show()
            else -> requestCamera.launch(Manifest.permission.CAMERA)
        }
    }

    private fun launchCamera() {
        try {
            takePicture.launch(viewModel.prepareCameraPhoto())
        } catch (e: Exception) {            // no camera app, or the temp file could not be created
            viewModel.onCameraUnavailable()
        }
    }

    private fun onCameraPermissionDenied() {
        val root = view ?: return
        // If Android will not show the dialog again, the only way to grant it is the system settings screen.
        val blockedForGood = !shouldShowRequestPermissionRationale(Manifest.permission.CAMERA)
        val snackbar = Snackbar.make(root, if (blockedForGood) R.string.perm_denied_forever else R.string.perm_denied, Snackbar.LENGTH_LONG)
        if (blockedForGood) {
            snackbar.setAction(R.string.perm_open_settings) {
                startActivity(
                    Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", requireContext().packageName, null))
                )
            }
        }
        snackbar.show()
    }

    private fun showReadingComparison(alternative: String) {
        comparisonDialog?.dismiss()
        val draft = viewModel.reviewedText.value
        val builder = MaterialAlertDialogBuilder(requireContext())
        val content = android.view.LayoutInflater.from(builder.context)
            .inflate(R.layout.dialog_ocr_readings, null, false)
        content.findViewById<TextView>(R.id.tvCompareCurrent).text = draft
        content.findViewById<TextView>(R.id.tvCompareEnhanced).text = alternative
        comparisonDialog = builder
            .setTitle(R.string.ocr_enhanced_title)
            .setView(content)
            .setNegativeButton(R.string.ocr_enhanced_keep, null)
            .setPositiveButton(R.string.ocr_enhanced_use) { _, _ ->
                if (viewModel.reviewedText.value == draft) {
                    viewModel.useEnhancedAlternative(alternative)
                    predictionPanel?.invalidate()
                }
            }.show()
    }

    private fun renderRawOcr() {
        val hasRaw = viewModel.originalText.value.isNotBlank()
        val hasAlternative = viewModel.enhancedAlternative.value.isNotBlank()
        val expanded = hasRaw && showRawOcr
        binding.cardOcrTools.setVisible(hasRaw || hasAlternative)
        binding.btnCompareEnhanced.setVisible(hasRaw || hasAlternative)
        binding.btnCompareEnhanced.setText(if (hasAlternative) R.string.ocr_enhanced_button else R.string.ocr_enhanced_unavailable_button)
        binding.tvOcrToolsHint.setVisible(false)
        binding.btnToggleRawOcr.setVisible(hasRaw)
        binding.btnToggleRawOcr.setText(if (expanded) R.string.ocr_region_hide_raw else R.string.ocr_region_show_raw)
        binding.labelOriginal.setVisible(expanded)
        binding.cardOriginal.setVisible(expanded)
        binding.btnRestoreOriginal.setVisible(expanded)
    }

    private fun renderStatus(status: OcrStatus) {
        val reading = status == OcrStatus.Reading
        binding.readingRow.setVisible(reading)
        binding.btnTakePhoto.isEnabled = !reading
        binding.btnPickImage.isEnabled = !reading
        binding.btnRestoreOriginal.isEnabled = !reading
        binding.btnCompareEnhanced.isEnabled = !reading
        val message = when (status) {
            OcrStatus.Cancelled -> getString(R.string.ocr_cancelled)
            OcrStatus.NoText -> getString(R.string.ocr_no_text)
            is OcrStatus.Failed -> getString(R.string.ocr_failed, status.message)
            else -> null
        }
        binding.tvStatus.setVisible(message != null)
        binding.tvStatus.text = message
    }

    override fun onDestroyView() {
        comparisonDialog?.dismiss()
        comparisonDialog = null
        predictionPanel?.dispose()
        predictionPanel = null
        _binding = null
        super.onDestroyView()
    }
}
