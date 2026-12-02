package com.example.foodfact.ui

import android.os.Bundle
import android.view.View
import androidx.fragment.app.Fragment
import androidx.fragment.app.viewModels
import androidx.navigation.fragment.findNavController
import com.example.foodfact.R
import com.example.foodfact.data.ProductSource
import com.example.foodfact.databinding.FragmentScanDetailBinding
import com.example.foodfact.util.collectEvents
import com.example.foodfact.util.collectFlow
import com.example.foodfact.util.confirmDialog
import com.example.foodfact.util.entryMethodLabel
import com.example.foodfact.util.formatDateTime
import com.example.foodfact.util.openProductEditor
import com.example.foodfact.util.setVisible

/** One saved scan: reopen it, start a product draft from it, or delete it. */
class ScanDetailFragment : Fragment(R.layout.fragment_scan_detail) {
    private var _binding: FragmentScanDetailBinding? = null
    private val binding get() = _binding!!
    private val viewModel: HistoryViewModel by viewModels()

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        _binding = FragmentScanDetailBinding.bind(view)
        val scanId = requireArguments().getString("scanId").orEmpty()

        collectFlow(viewModel.observeScan(scanId)) { scan ->
            binding.content.setVisible(scan != null)
            binding.tvNotFound.setVisible(scan == null)
            if (scan == null) return@collectFlow
            binding.tvGtin.text = scan.gtin14
            binding.tvOriginal.text = scan.originalBarcode
            binding.tvMethod.text = getString(entryMethodLabel(scan.entryMethod))
            binding.tvTime.text = formatDateTime(scan.scannedAt)
            binding.btnCreateProduct.setOnClickListener {
                openProductEditor(gtin14 = scan.gtin14, source = ProductSource.BARCODE)
            }
        }
        binding.btnDelete.setOnClickListener {
            confirmDialog(R.string.delete_scan_title, R.string.delete_scan_message, R.string.delete) {
                viewModel.deleteScan(scanId, leaveScreenAfter = true)
            }
        }
        collectEvents(viewModel.events) { findNavController().popBackStack() }
    }

    override fun onDestroyView() {
        _binding = null
        super.onDestroyView()
    }
}
