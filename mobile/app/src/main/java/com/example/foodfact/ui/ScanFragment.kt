package com.example.foodfact.ui

import android.os.Bundle
import androidx.activity.result.contract.ActivityResultContracts
import com.example.foodfact.network.CatalogueApi
import android.view.View
import android.view.inputmethod.EditorInfo
import androidx.core.widget.doAfterTextChanged
import androidx.fragment.app.Fragment
import androidx.fragment.app.viewModels
import androidx.navigation.fragment.findNavController
import com.example.foodfact.R
import com.example.foodfact.data.EntryMethod
import com.example.foodfact.data.ProductSource
import com.example.foodfact.databinding.FragmentScanBinding
import com.example.foodfact.util.collectEvents
import com.example.foodfact.util.collectFlow
import com.example.foodfact.util.entryMethodLabel
import com.example.foodfact.util.formatDateTime
import com.example.foodfact.util.hideKeyboard
import com.example.foodfact.util.messageRes
import com.example.foodfact.util.openProductEditor
import com.example.foodfact.util.setVisible
import com.example.foodfact.util.stringArgs
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.codescanner.GmsBarcodeScannerOptions
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning

/** Scan tab: Google's ready-made camera scanner, or type a code by hand. */
class ScanFragment : Fragment(R.layout.fragment_scan) {
    private var _binding: FragmentScanBinding? = null
    private val binding get() = _binding!!
    private val viewModel: ScanViewModel by viewModels()
    private var cataloguePanel: CatalogueLookupPanel? = null
    private val localNetworkPermission = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        cataloguePanel?.permissionResult(granted)
    }

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        _binding = FragmentScanBinding.bind(view)
        cataloguePanel = CatalogueLookupPanel(this, binding) {
            localNetworkPermission.launch(CatalogueApi.LOCAL_PERMISSION)
        }

        binding.btnScanExplorer.setOnClickListener {
            findNavController().navigate(R.id.foodExplorerFragment)
        }
        binding.btnCamera.setOnClickListener { startCameraScan() }
        binding.btnSaveBarcode.setOnClickListener { submitTypedBarcode() }
        if (cataloguePanel?.isEnabled == true) binding.btnSaveBarcode.setText(R.string.catalogue_search)
        binding.editBarcode.setOnEditorActionListener { _, actionId, _ ->
            if (actionId == EditorInfo.IME_ACTION_DONE) { submitTypedBarcode(); true } else false
        }
        binding.editBarcode.doAfterTextChanged { binding.inputBarcode.error = null }

        collectFlow(viewModel.busy) { busy ->
            binding.btnCamera.isEnabled = !busy
            binding.btnSaveBarcode.isEnabled = !busy
            binding.progress.setVisible(busy)
        }
        collectFlow(viewModel.catalogueRequest) { request ->
            cataloguePanel?.showRequest(request?.id, request?.gtin14)
        }
        collectFlow(viewModel.lastScan) { scan ->
            binding.cardLast.setVisible(scan != null && cataloguePanel?.isEnabled != true)
            if (scan == null) return@collectFlow
            binding.tvLastGtin.text = scan.gtin14
            binding.tvLastDetails.text = getString(
                R.string.scan_latest_details, scan.originalBarcode,
                getString(entryMethodLabel(scan.entryMethod)), formatDateTime(scan.scannedAt)
            )
            binding.cardLast.setOnClickListener {
                findNavController().navigate(R.id.scanDetailFragment, stringArgs("scanId" to scan.id))
            }
            binding.btnCreateProduct.setOnClickListener {
                openProductEditor(gtin14 = scan.gtin14, source = ProductSource.BARCODE)
            }
        }
        collectEvents(viewModel.events)
    }

    private fun submitTypedBarcode() {
        val error = viewModel.submit(binding.editBarcode.text.toString(), EntryMethod.MANUAL)
        if (error != null) binding.inputBarcode.error = getString(error.messageRes())
        else binding.root.hideKeyboard()
    }

    private fun startCameraScan() {
        // Only the ViewModel is captured below (not the Fragment), so a destroyed screen is never kept alive.
        val vm = viewModel
        val options = GmsBarcodeScannerOptions.Builder()
            // UPC-E is left out on purpose: its 8 digits use a compressed form that GTIN-8 rules cannot check.
            .setBarcodeFormats(Barcode.FORMAT_EAN_13, Barcode.FORMAT_EAN_8, Barcode.FORMAT_UPC_A, Barcode.FORMAT_ITF)
            .build()
        vm.scannerOpened()
        GmsBarcodeScanning.getClient(requireContext(), options).startScan()
            .addOnSuccessListener { barcode ->
                vm.scannerClosed()
                val raw = barcode.rawValue
                if (raw == null) vm.message(R.string.scan_unreadable)
                else vm.submit(raw, EntryMethod.CAMERA)?.let { vm.message(it.messageRes()) }
            }
            .addOnCanceledListener {
                vm.scannerClosed()
                vm.message(R.string.scan_cancelled)
            }
            .addOnFailureListener {
                vm.scannerClosed()
                vm.message(R.string.scan_unavailable)   // e.g. Google Play services missing or scanner module not installed
            }
    }

    override fun onDestroyView() {
        cataloguePanel?.dispose()
        cataloguePanel = null
        _binding = null
        super.onDestroyView()
    }
}
