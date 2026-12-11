package com.example.foodfact.ui

import android.os.Bundle
import android.view.View
import android.widget.LinearLayout
import android.widget.TextView
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import androidx.navigation.fragment.findNavController
import com.example.foodfact.FoodFactsApp
import com.example.foodfact.data.CatalogueSave
import kotlinx.coroutines.CancellationException
import com.example.foodfact.R
import com.example.foodfact.databinding.FragmentExplorerDetailBinding
import com.example.foodfact.network.*
import com.google.android.material.button.MaterialButton
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch

/** Verified catalogue details; explicit local save and reviewed ingredient handoff only. */
class ExplorerDetailFragment : Fragment(R.layout.fragment_explorer_detail) {
    private var binding: FragmentExplorerDetailBinding? = null
    private var job: Job? = null
    private var saveJob: Job? = null
    private var loadedOrigin: String? = null
    private var request: ExplorerDetailRequest? = null
    private var selectedOrigin: String? = null

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        val b = FragmentExplorerDetailBinding.bind(view)
        binding = b
        val args = arguments
        selectedOrigin = args?.getString("detailOrigin")
        request = try {
            require(args != null && args.containsKey("recordId"))
            ExplorerDetailRequest(args.getLong("recordId"), args.getString("gtin14") ?: "", false)
        } catch (_: IllegalArgumentException) { null }
        b.detailRetry.setOnClickListener { load() }
        load()
    }

    private fun allowedOrigin(): String? {
        val c = context ?: return null
        return ScopeEndpoint.current(c).takeIf { ScopeEndpoint.enabled(c) && ExplorerDestination.eligible(it) }
    }

    override fun onResume() {
        super.onResume()
        if (loadedOrigin != null && loadedOrigin != allowedOrigin()) {
            job?.cancel(); job = null; saveJob?.cancel(); saveJob = null; loadedOrigin = null
            problem(R.string.detail_origin_changed, false)
        }
    }

    private fun problem(message: Int, retry: Boolean) {
        val b = binding ?: return
        b.detailContent.removeAllViews()
        b.detailContent.visibility = View.GONE
        b.detailProgress.visibility = View.GONE
        b.detailStatus.visibility = View.VISIBLE
        b.detailStatus.setText(message)
        b.detailRetry.visibility = if (retry) View.VISIBLE else View.GONE
    }

    private fun load() {
        val b = binding ?: return
        job?.cancel(); job = null
        saveJob?.cancel(); saveJob = null
        val r = request ?: return problem(R.string.detail_invalid, false)
        val base = allowedOrigin()
        if (base == null || base != selectedOrigin) return problem(R.string.detail_origin_changed, false)
        loadedOrigin = base
        b.detailContent.removeAllViews(); b.detailContent.visibility = View.GONE
        b.detailProgress.visibility = View.VISIBLE
        b.detailStatus.visibility = View.VISIBLE; b.detailStatus.setText(R.string.detail_loading)
        b.detailRetry.visibility = View.GONE
        job = viewLifecycleOwner.lifecycleScope.launch {
            val result = ExplorerDetailApi.fetch(base, r)
            if (binding !== b) return@launch
            if (allowedOrigin() != base) { loadedOrigin = null; problem(R.string.detail_origin_changed, false); return@launch }
            when (result) {
                is ExplorerDetailApi.Result.Found -> render(b, result.detail)
                is ExplorerDetailApi.Result.Problem -> when (result) {
                    ExplorerDetailApi.Result.Problem.INVALID -> problem(R.string.detail_invalid, false)
                    ExplorerDetailApi.Result.Problem.AMBIGUOUS -> problem(R.string.detail_ambiguous, false)
                    ExplorerDetailApi.Result.Problem.NOT_FOUND -> problem(R.string.detail_not_found, false)
                    ExplorerDetailApi.Result.Problem.TIMEOUT -> problem(R.string.detail_timeout, true)
                    ExplorerDetailApi.Result.Problem.DATABASE -> problem(R.string.detail_database, true)
                    ExplorerDetailApi.Result.Problem.CONNECTION -> problem(R.string.detail_connection, true)
                    ExplorerDetailApi.Result.Problem.UNEXPECTED -> problem(R.string.detail_unexpected, true)
                }
            }
        }
    }

    private fun dp(n: Int) = (n * resources.displayMetrics.density + .5f).toInt()
    private fun text(value: String, headline: Boolean = false): TextView = TextView(requireContext()).apply {
        this.text = value
        val attr = android.util.TypedValue()
        val style = if (headline) com.google.android.material.R.attr.textAppearanceTitleLarge else com.google.android.material.R.attr.textAppearanceBodyMedium
        if (context.theme.resolveAttribute(style, attr, true) && attr.resourceId != 0) setTextAppearance(attr.resourceId)
        setPadding(0, dp(4), 0, dp(6))
        setTextIsSelectable(true)
    }
    private fun label(value: String?) = value ?: getString(R.string.detail_missing)
    private fun line(title: String, value: String?) = "$title: ${label(value)}"
    private fun tags(values: DetailList<String>): String = when (values.availability) {
        DetailAvailability.PRESENT -> values.items.joinToString("\n")
        DetailAvailability.MISSING -> getString(R.string.detail_missing)
        DetailAvailability.EMPTY -> getString(R.string.detail_empty_tags)
        DetailAvailability.INVALID -> getString(R.string.detail_invalid_metadata)
    }
    private fun section(parent: LinearLayout, title: String, body: () -> String) {
        val ctx = requireContext()
        val button = MaterialButton(ctx, null, com.google.android.material.R.attr.materialButtonOutlinedStyle).apply {
            text = "$title  +"
            minHeight = dp(48)
            isAllCaps = false
        }
        val content = text("").apply {
            visibility = View.GONE; setPadding(dp(12), dp(8), dp(12), dp(14))
        }
        parent.addView(button, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(6) })
        parent.addView(content, LinearLayout.LayoutParams(-1, -2))
        button.setOnClickListener {
            val open = content.visibility != View.VISIBLE
            if (open && content.text.isEmpty()) content.text = body()
            content.visibility = if (open) View.VISIBLE else View.GONE
            button.text = if (open) "$title  −" else "$title  +"
        }
    }
    private fun nutrientText(d: ExplorerDetail): String {
        val n = d.nutrients
        if (n.availability != DetailAvailability.PRESENT) return when (n.availability) {
            DetailAvailability.EMPTY -> getString(R.string.detail_empty_nutrients)
            DetailAvailability.INVALID -> getString(R.string.detail_invalid_metadata)
            else -> getString(R.string.detail_missing)
        }
        val entries = n.items.map { item ->
            val values = mutableListOf<String>()
            fun add(basis: String, v: String?, u: String?) { if (v != null) values.add("$basis: $v ${u ?: getString(R.string.detail_unit_missing)}") }
            add("Source value", item.value, item.unit)
            add("100g field", item.per100g, item.unit)
            add("Serving field", item.serving, item.unit)
            add("Prepared source value", item.preparedValue, item.preparedUnit)
            add("Prepared 100g field", item.prepared100g, item.preparedUnit)
            add("Prepared serving field", item.preparedServing, item.preparedUnit)
            item.name + "\n" + (if (values.isEmpty()) getString(R.string.detail_missing) else values.joinToString("\n"))
        }
        return line("Source nutrition basis", d.nutritionDataPer) + "\n\n" + getString(R.string.detail_nutrient_note) + "\n\n" + entries.joinToString("\n\n")
    }

    private fun render(b: FragmentExplorerDetailBinding, d: ExplorerDetail) {
        b.detailProgress.visibility = View.GONE; b.detailStatus.visibility = View.GONE; b.detailRetry.visibility = View.GONE
        val p = b.detailContent
        p.removeAllViews()
        p.addView(text(d.name ?: getString(R.string.detail_name_missing), true))
        p.addView(text(line("Brand", d.brands) + "\n" + line("Barcode", d.gtin14)))
        p.addView(text(getString(R.string.detail_recorded_nova, d.recordedNova?.toString() ?: getString(R.string.detail_missing)), true))
        p.addView(text(getString(R.string.detail_nova_note)))
        p.addView(text(getString(R.string.detail_ingredients), true))
        p.addView(text(if (d.ingredientsEn != null) getString(R.string.detail_english_text) else line("Source language", d.ingredientsLanguage)))
        p.addView(text(label(d.ingredientsEn ?: d.ingredientsRaw)))
        if (d.ingredientsRaw != null && d.ingredientsEn != null && d.ingredientsRaw != d.ingredientsEn) {
            section(p, getString(R.string.explorer_detail_original_ingredients)) { d.ingredientsRaw }
        }
        section(p, getString(R.string.detail_nutrition)) { nutrientText(d) }
        section(p, getString(R.string.detail_allergens)) {
            getString(R.string.detail_allergen_note) + "\n\nAllergen tags\n" + tags(d.allergens) + "\n\nTrace tags\n" + tags(d.traces)
        }
        section(p, getString(R.string.detail_additives)) { tags(d.additives) }
        section(p, getString(R.string.detail_packaging)) { line("Quantity", d.quantity) + "\n" + line("Serving size", d.servingSize) }
        section(p, getString(R.string.detail_sources)) {
            val s = d.sourceComparison
            line("Source", "Open Food Facts") + "\n" + line("Ingredient language", d.ingredientsLanguage) +
                "\nIndia source tag: " + (when(d.indiaTagged) { true -> "Present"; false -> "Not present"; null -> getString(R.string.detail_missing) }) +
                "\n\nCountry tags\n" + tags(d.countries) + "\n\n" +
                (if (s == null) getString(R.string.detail_no_comparison) else getString(R.string.detail_comparison_note) + "\n" +
                    listOf(line("USDA description", s.usdaDescription), line("USDA brand", s.usdaBrand), line("USDA ingredients", s.usdaIngredients), line("Source date", s.usdaDate), line("Agreement category", s.agreementCategory)).joinToString("\n"))
        }
        p.addView(text(getString(R.string.detail_catalogue_note)))
        addActions(b, d, p)
        p.visibility = View.VISIBLE
    }

    private fun addActions(b: FragmentExplorerDetailBinding, d: ExplorerDetail, parent: LinearLayout) {
        val base = loadedOrigin ?: return
        val ingredients = (d.ingredientsEn ?: d.ingredientsRaw).orEmpty()
        val prefill = ingredients.trim().takeIf { it.isNotEmpty() && it.length <= 4000 }
        val save = MaterialButton(requireContext()).apply {
            setText(R.string.catalogue_save)
            minHeight = dp(48); isAllCaps = false
        }
        val analyze = MaterialButton(requireContext(), null, com.google.android.material.R.attr.materialButtonOutlinedStyle).apply {
            setText(if (prefill != null) R.string.catalogue_analyze else R.string.catalogue_analyze_manual)
            minHeight = dp(48); isAllCaps = false
        }
        val status = text("").apply {
            visibility = View.GONE
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }
        val library = MaterialButton(requireContext(), null, com.google.android.material.R.attr.materialButtonOutlinedStyle).apply {
            setText(R.string.catalogue_open_library)
            minHeight = dp(48); isAllCaps = false; visibility = View.GONE
        }
        fun current() = binding === b && loadedOrigin == base && allowedOrigin() == base &&
            findNavController().currentDestination?.id == R.id.explorerDetailFragment
        // These actions appear only after an identity-verified singleton response.
        fun addButton(button: MaterialButton) {
            parent.addView(button, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(6) })
        }
        addButton(analyze)
        addButton(save)
        parent.addView(status, LinearLayout.LayoutParams(-1, -2))
        addButton(library)
        analyze.setOnClickListener {
            if (!current() || saveJob?.isActive == true) return@setOnClickListener
            // Transfer text locally, never auto-predict or mark it reviewed.
            val args = Bundle().apply { putString("catalogueIngredients", prefill) }
            findNavController().navigate(R.id.ocrFragment, args)
        }
        library.setOnClickListener {
            if (current()) findNavController().navigate(R.id.libraryFragment)
        }
        save.setOnClickListener {
            if (!current() || saveJob?.isActive == true) return@setOnClickListener
            val name = d.name?.takeIf { it.isNotBlank() } ?: getString(R.string.catalogue_save_unnamed, d.gtin14)
            val repository = (requireActivity().application as FoodFactsApp).repository
            save.isEnabled = false; analyze.isEnabled = false
            status.visibility = View.VISIBLE; status.setText(R.string.catalogue_save_pending)
            saveJob = viewLifecycleOwner.lifecycleScope.launch {
                try {
                    val result = CatalogueSave.save(repository, d.gtin14, name, ingredients, d.brands, d.recordedNova)
                    if (current()) {
                        status.setText(when (result) {
                            CatalogueSave.Outcome.INSERTED -> R.string.catalogue_saved
                            CatalogueSave.Outcome.ENRICHED -> R.string.catalogue_enriched
                            CatalogueSave.Outcome.EXISTS -> R.string.catalogue_already_saved
                        })
                        save.visibility = View.GONE
                        library.visibility = View.VISIBLE
                    }
                } catch (e: CancellationException) {
                    throw e
                } catch (_: Exception) {
                    if (current()) status.setText(R.string.catalogue_save_failed)
                } finally {
                    if (current()) { save.isEnabled = true; analyze.isEnabled = true }
                }
            }
        }
    }

    override fun onDestroyView() {
        job?.cancel(); job = null; saveJob?.cancel(); saveJob = null; binding = null; loadedOrigin = null
        super.onDestroyView()
    }
}
