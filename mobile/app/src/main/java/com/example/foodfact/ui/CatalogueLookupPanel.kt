package com.example.foodfact.ui

import android.content.pm.ApplicationInfo
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.content.ContextCompat
import androidx.core.os.bundleOf
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import androidx.navigation.fragment.findNavController
import com.example.foodfact.R
import com.example.foodfact.FoodFactsApp
import com.example.foodfact.data.CatalogueSave
import com.example.foodfact.databinding.FragmentScanBinding
import com.example.foodfact.network.CatalogueApi
import com.example.foodfact.network.ScopeEndpoint
import com.example.foodfact.network.ScopeOrigin
import com.example.foodfact.util.setVisible
import kotlinx.coroutines.Job
import kotlinx.coroutines.CancellationException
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
    private var saveJob: Job? = null
    private var generation = 0L
    private var awaitingPermission = false

    init {
        binding.cataloguePanel.setVisible(false)
        binding.btnCatalogueLookup.setOnClickListener { lookup() }
        binding.btnCatalogueLookup.setVisible(false)
        clearAnalysis()
    }

    fun showRequest(id: String?, code: String?) {
        binding.cataloguePanel.setVisible(isEnabled && id != null && code != null)
        if (!isEnabled || id == scanId && code == gtin) return
        generation++
        job?.cancel()
        job = null
        clearAnalysis()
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
        clearAnalysis()
        val context = fragment.requireContext()
        val base = ScopeEndpoint.current(context)
        if (base == ScopeOrigin.EMULATOR && Build.VERSION.SDK_INT >= 37 && ContextCompat.checkSelfPermission(context,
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
                val result = CatalogueApi.lookup(code, base)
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
                binding.tvScopeProductName.text = p.name?.takeIf { it.isNotBlank() } ?: missing
                binding.tvScopeProductBrand.text = fragment.getString(R.string.scope_product_brand,
                    p.brands?.takeIf { it.isNotBlank() } ?: missing)
                binding.tvScopeRecordedNova.text = nova
                binding.tvScopeIngredients.text = p.ingredients?.takeIf { it.isNotBlank() } ?: missing
                binding.tvCatalogueResult.setVisible(false)
                binding.scopeProductDetails.setVisible(true)
                offerAnalysis(p.ingredients)
                offerSave(p)
            }
            is CatalogueApi.Result.Problem -> {
                if (result == CatalogueApi.Result.Problem.NOT_FOUND ||
                    result == CatalogueApi.Result.Problem.AMBIGUOUS) offerAnalysis(null)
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

    private fun clearAnalysis() {
        binding.scopeProductDetails.setVisible(false)
        binding.tvScopeProductName.text = ""
        binding.tvScopeProductBrand.text = ""
        binding.tvScopeRecordedNova.text = ""
        binding.tvScopeIngredients.text = ""
        binding.tvCatalogueResult.setVisible(true)
        saveJob?.cancel()
        saveJob = null
        binding.btnCatalogueSave.setVisible(false)
        binding.btnCatalogueSave.setOnClickListener(null)
        binding.tvCatalogueSaveStatus.setVisible(false)
        binding.btnCatalogueLibrary.setVisible(false)
        binding.btnCatalogueLibrary.setOnClickListener(null)
        binding.btnCatalogueAnalyze.setVisible(false)
        binding.btnCatalogueAnalyze.setOnClickListener(null)
    }

    private fun offerSave(product: CatalogueApi.Product) {
        val code = gtin ?: return
        val name = product.name?.takeIf { it.isNotBlank() }
            ?: fragment.getString(R.string.catalogue_save_unnamed, code)
        val ticket = generation
        binding.btnCatalogueSave.isEnabled = true
        binding.btnCatalogueSave.setVisible(true)
        binding.btnCatalogueSave.setOnClickListener {
            if (saveJob?.isActive == true || ticket != generation) return@setOnClickListener
            binding.btnCatalogueSave.isEnabled = false
            binding.tvCatalogueSaveStatus.setVisible(true)
            binding.tvCatalogueSaveStatus.setText(R.string.catalogue_save_pending)
            val repository = (fragment.requireActivity().application as FoodFactsApp).repository
            saveJob = fragment.viewLifecycleOwner.lifecycleScope.launch {
                try {
                    val outcome = CatalogueSave.save(repository, code, name, product.ingredients.orEmpty(), product.brands, product.recordedNova)
                    if (ticket == generation) {
                        binding.tvCatalogueSaveStatus.setText(when (outcome) {
                            CatalogueSave.Outcome.INSERTED -> R.string.catalogue_saved
                            CatalogueSave.Outcome.ENRICHED -> R.string.catalogue_enriched
                            CatalogueSave.Outcome.EXISTS -> R.string.catalogue_already_saved
                        })
                        binding.btnCatalogueSave.setVisible(false)
                        binding.btnCatalogueLibrary.setVisible(true)
                        binding.btnCatalogueLibrary.setOnClickListener {
                            val nav = fragment.findNavController()
                            if (nav.currentDestination?.id == R.id.scanFragment) nav.navigate(R.id.libraryFragment)
                        }
                    }
                } catch (e: CancellationException) {
                    throw e
                } catch (_: Exception) {
                    if (ticket == generation) binding.tvCatalogueSaveStatus.setText(R.string.catalogue_save_failed)
                } finally {
                    if (ticket == generation) binding.btnCatalogueSave.isEnabled = true
                }
            }
        }
    }

    /** Transfer only bounded text locally; never infer automatically or persist a product. */
    private fun offerAnalysis(ingredients: String?) {
        val text = ingredients?.trim()?.takeIf { it.isNotEmpty() && it.length <= 4000 }
        binding.btnCatalogueAnalyze.setText(when {
            text != null -> R.string.catalogue_analyze
            else -> R.string.catalogue_analyze_manual
        })
        binding.btnCatalogueAnalyze.setOnClickListener {
            val nav = fragment.findNavController()
            if (nav.currentDestination?.id == R.id.scanFragment) {
                nav.navigate(R.id.ocrFragment, bundleOf("catalogueIngredients" to text))
            }
        }
        binding.btnCatalogueAnalyze.setVisible(true)
    }

    fun dispose() {
        clearAnalysis()
        generation++
        job?.cancel()
        job = null
        awaitingPermission = false
        binding.btnCatalogueLookup.setOnClickListener(null)
    }
}
