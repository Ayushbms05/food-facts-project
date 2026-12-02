package com.example.foodfact.ui

import android.content.pm.ApplicationInfo
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.content.ContextCompat
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import com.example.foodfact.R
import com.example.foodfact.databinding.FragmentScanBinding
import com.example.foodfact.network.CatalogueApi
import com.example.foodfact.util.setVisible
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch

/** View-lifetime lookup panel: an accepted camera or manual input starts a lookup independently of Room. */
internal class CatalogueLookupPanel(
    private val fragment: Fragment,
    private val binding: FragmentScanBinding,
    private val requestPermission: () -> Unit
) {
    val isEnabled = (fragment.requireContext().applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE) != 0
    private var scanId: String? = null
    private var gtin: String? = null
    private var job: Job? = null
    private var generation = 0L
    private var awaitingPermission = false

    init {
        binding.cataloguePanel.setVisible(false)
        binding.btnCatalogueLookup.setOnClickListener { lookup() }
        binding.btnCatalogueLookup.setVisible(false)
    }

    fun showRequest(id: String?, code: String?) {
        binding.cataloguePanel.setVisible(isEnabled && id != null && code != null)
        if (!isEnabled || id == scanId && code == gtin) return
        generation++
        job?.cancel()
        job = null
        scanId = id
        gtin = code
        binding.btnCatalogueLookup.setVisible(false)
        if (code == null) return
        binding.tvCatalogueCode.text = fragment.getString(R.string.catalogue_result_code, code)
        binding.tvCatalogueResult.setText(R.string.catalogue_idle)
        lookup()
    }

    fun permissionResult(granted: Boolean) {
        if (!awaitingPermission) return
        awaitingPermission = false
        if (granted) lookup() else {
            binding.tvCatalogueResult.setText(R.string.catalogue_permission_denied)
            binding.btnCatalogueLookup.setVisible(true)
            binding.btnCatalogueLookup.isEnabled = true
        }
    }

    private fun lookup() {
        val code = gtin ?: return
        if (!isEnabled || job?.isActive == true || awaitingPermission) return
        val context = fragment.requireContext()
        if (Build.VERSION.SDK_INT >= 37 && ContextCompat.checkSelfPermission(context,
                CatalogueApi.LOCAL_PERMISSION) != PackageManager.PERMISSION_GRANTED) {
            awaitingPermission = true
            binding.btnCatalogueLookup.isEnabled = false
            binding.tvCatalogueResult.setText(R.string.catalogue_permission_prompt)
            requestPermission()
            return
        }
        val ticket = ++generation
        binding.btnCatalogueLookup.setVisible(false)
        binding.btnCatalogueLookup.isEnabled = false
        binding.tvCatalogueResult.setText(R.string.catalogue_loading)
        job = fragment.viewLifecycleOwner.lifecycleScope.launch {
            try {
                val result = CatalogueApi.lookup(code)
                if (ticket == generation) render(result)
            } finally {
                if (ticket == generation) binding.btnCatalogueLookup.isEnabled = true
            }
        }
    }

    private fun render(result: CatalogueApi.Result) {
        when (result) {
            is CatalogueApi.Result.Found -> {
                val p = result.product
                val missing = fragment.getString(R.string.catalogue_unavailable)
                val nova = p.recordedNova?.let { fragment.getString(R.string.catalogue_nova_value, it) } ?: missing
                binding.tvCatalogueResult.text = fragment.getString(R.string.catalogue_found,
                    p.name ?: missing, p.brands ?: missing, nova, p.ingredients ?: missing)
            }
            is CatalogueApi.Result.Problem -> {
                binding.btnCatalogueLookup.setVisible(result in setOf(
                    CatalogueApi.Result.Problem.DATABASE, CatalogueApi.Result.Problem.INCONSISTENT,
                    CatalogueApi.Result.Problem.TIMEOUT, CatalogueApi.Result.Problem.CONNECTION,
                    CatalogueApi.Result.Problem.UNEXPECTED))
                binding.tvCatalogueResult.setText(when (result) {
                CatalogueApi.Result.Problem.INVALID -> R.string.catalogue_invalid
                CatalogueApi.Result.Problem.NOT_FOUND -> R.string.catalogue_not_found
                CatalogueApi.Result.Problem.AMBIGUOUS -> R.string.catalogue_ambiguous
                CatalogueApi.Result.Problem.DATABASE -> R.string.catalogue_database
                CatalogueApi.Result.Problem.INCONSISTENT -> R.string.catalogue_inconsistent
                CatalogueApi.Result.Problem.TIMEOUT -> R.string.catalogue_timeout
                CatalogueApi.Result.Problem.CONNECTION -> R.string.catalogue_connection
                CatalogueApi.Result.Problem.UNEXPECTED -> R.string.catalogue_unexpected
                })
            }
        }
    }

    fun dispose() {
        generation++
        job?.cancel()
        job = null
        awaitingPermission = false
        binding.btnCatalogueLookup.setOnClickListener(null)
    }
}
