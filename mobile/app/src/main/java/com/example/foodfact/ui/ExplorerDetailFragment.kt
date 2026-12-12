package com.example.foodfact.ui

import android.os.Bundle
import android.graphics.BitmapFactory
import android.view.Gravity
import android.widget.FrameLayout
import com.google.android.material.card.MaterialCardView
import com.google.android.material.color.MaterialColors
import android.widget.ImageView
import android.view.View
import android.widget.LinearLayout
import android.widget.TextView
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.DefaultLifecycleObserver
import androidx.lifecycle.LifecycleOwner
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
    private var enrichmentJob: Job? = null
    private var imageJob: Job? = null
    private var resetImagePanel: (() -> Unit)? = null
    private var autoLoadPhotograph: (() -> Unit)? = null
    private var imageGeneration = 0L

    private fun clearPhotograph() {
        imageJob?.cancel()
        imageGeneration++
        resetImagePanel?.invoke()
    }

    override fun onPause() {
        clearPhotograph()
        super.onPause()
    }
    private var loadedOrigin: String? = null
    private var request: ExplorerDetailRequest? = null
    private var selectedOrigin: String? = null

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        val b = FragmentExplorerDetailBinding.bind(view)
        binding = b
        viewLifecycleOwner.lifecycle.addObserver(object : DefaultLifecycleObserver {
            override fun onResume(owner: LifecycleOwner) { autoLoadPhotograph?.invoke() }
        })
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
        clearPhotograph(); resetImagePanel = null; autoLoadPhotograph = null
        enrichmentJob?.cancel(); enrichmentJob = null
        val b = binding ?: return
        b.detailContent.removeAllViews()
        b.detailContent.visibility = View.GONE
        b.detailProgress.visibility = View.GONE
        b.detailStatus.visibility = View.VISIBLE
        b.detailStatus.setText(message)
        b.detailRetry.visibility = if (retry) View.VISIBLE else View.GONE
    }

    private fun load() {
        clearPhotograph(); resetImagePanel = null; autoLoadPhotograph = null
        val b = binding ?: return
        enrichmentJob?.cancel(); enrichmentJob = null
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
    private fun small(value: String): TextView = text(value).apply {
        val attr = android.util.TypedValue()
        if (context.theme.resolveAttribute(com.google.android.material.R.attr.textAppearanceBodySmall, attr, true) && attr.resourceId != 0) setTextAppearance(attr.resourceId)
        setTextColor(MaterialColors.getColor(this, com.google.android.material.R.attr.colorOnSurfaceVariant))
        setPadding(0, dp(2), 0, dp(4))
    }
    private fun heading(value: String): TextView = text(value, true).apply {
        setTypeface(typeface, android.graphics.Typeface.BOLD)
        setTextIsSelectable(false)
    }
    private fun card(parent: LinearLayout): LinearLayout {
        val outer = MaterialCardView(requireContext()).apply {
            radius = dp(18).toFloat()
            cardElevation = 0f
            strokeWidth = dp(1)
            strokeColor = MaterialColors.getColor(this, com.google.android.material.R.attr.colorOutlineVariant)
            setCardBackgroundColor(MaterialColors.getColor(this, com.google.android.material.R.attr.colorSurfaceContainerLowest))
        }
        val inner = LinearLayout(requireContext()).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(12), dp(16), dp(12))
        }
        outer.addView(inner, FrameLayout.LayoutParams(-1, -2))
        parent.addView(outer, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(12) })
        return inner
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
            gravity = Gravity.START or Gravity.CENTER_VERTICAL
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
        val hero = card(p)
        addPhotograph(b, d, hero)
        val overview = card(p)
        overview.addView(heading(d.name ?: getString(R.string.detail_name_missing)))
        overview.addView(text(label(d.brands)))
        overview.addView(small(line("Barcode", d.gtin14)))
        val nova = text(getString(R.string.detail_recorded_nova, d.recordedNova?.toString() ?: getString(R.string.detail_missing))).apply {
            setTypeface(typeface, android.graphics.Typeface.BOLD)
            setPadding(dp(12), dp(10), dp(12), dp(10))
            background = android.graphics.drawable.GradientDrawable().apply {
                cornerRadius = dp(12).toFloat()
                setColor(MaterialColors.getColor(overview, com.google.android.material.R.attr.colorSurfaceContainerLow))
            }
        }
        overview.addView(nova, LinearLayout.LayoutParams(-1,-2).apply { topMargin = dp(8) })
        overview.addView(small(getString(R.string.detail_nova_note)))
        val ingredients = card(p)
        ingredients.addView(heading(getString(R.string.detail_ingredients)))
        ingredients.addView(small(if (d.ingredientsEn != null) getString(R.string.detail_english_text) else line("Source language", d.ingredientsLanguage)))
        ingredients.addView(text(label(d.ingredientsEn ?: d.ingredientsRaw)))
        if (d.ingredientsRaw != null && d.ingredientsEn != null && d.ingredientsRaw != d.ingredientsEn) {
            section(ingredients, getString(R.string.explorer_detail_original_ingredients)) { d.ingredientsRaw }
        }
        val info = card(p)
        info.addView(heading(getString(R.string.detail_image_information_heading)))
        section(info, getString(R.string.detail_nutrition)) { nutrientText(d) }
        section(info, getString(R.string.detail_allergens)) {
            getString(R.string.detail_allergen_note) + "\n\nAllergen tags\n" + tags(d.allergens) + "\n\nTrace tags\n" + tags(d.traces)
        }
        section(info, getString(R.string.detail_additives)) { tags(d.additives) }
        section(info, getString(R.string.detail_packaging)) { line("Quantity", d.quantity) + "\n" + line("Serving size", d.servingSize) }
        section(info, getString(R.string.detail_sources)) {
            val s = d.sourceComparison
            line("Source", "Open Food Facts") + "\n" + line("Ingredient language", d.ingredientsLanguage) +
                "\nIndia source tag: " + (when(d.indiaTagged) { true -> "Present"; false -> "Not present"; null -> getString(R.string.detail_missing) }) +
                "\n\nCountry tags\n" + tags(d.countries) + "\n\n" +
                (if (s == null) getString(R.string.detail_no_comparison) else getString(R.string.detail_comparison_note) + "\n" +
                    listOf(line("USDA description", s.usdaDescription), line("USDA brand", s.usdaBrand), line("USDA ingredients", s.usdaIngredients), line("Source date", s.usdaDate), line("Agreement category", s.agreementCategory)).joinToString("\n"))
        }
        addEnrichment(b, d, info)
        info.addView(small(getString(R.string.detail_catalogue_note)))
        val actions = card(p)
        actions.addView(heading(getString(R.string.detail_image_actions_heading)))
        addActions(b, d, actions)
        p.visibility = View.VISIBLE
        autoLoadPhotograph?.invoke()
    }

    /** Cache first, one automatic attempt per foreground visit; retry only on explicit action. */
    private fun addPhotograph(b: FragmentExplorerDetailBinding, d: ExplorerDetail, parent: LinearLayout) {
        val base = loadedOrigin ?: return
        val eligible = ScopeEndpoint.enabled(requireContext()) &&
            (requireContext().applicationInfo.flags and android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) != 0 &&
            GeneralCatalogueImage.supported(d.recordId,d.gtin14)
        val attempt = DetailPhotoAttempt()
        val image = ImageView(requireContext()).apply {
            scaleType = ImageView.ScaleType.CENTER_INSIDE
            contentDescription = getString(R.string.review_image_description)
            setPadding(dp(12), dp(8), dp(12), dp(8))
            background = android.graphics.drawable.GradientDrawable().apply {
                cornerRadius = dp(12).toFloat()
                setColor(MaterialColors.getColor(parent, com.google.android.material.R.attr.colorSurfaceContainerLow))
            }
            setImageResource(R.drawable.ic_image)
        }
        val status = small(getString(R.string.detail_photo_waiting)).apply {
            gravity = Gravity.CENTER
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }
        val credit = MaterialButton(requireContext(), null, androidx.appcompat.R.attr.borderlessButtonStyle).apply {
            setText(R.string.detail_photo_credits_button)
            isAllCaps = false
            minHeight = dp(48)
            visibility = View.GONE
        }
        var creditsDialog: androidx.appcompat.app.AlertDialog? = null
        val button = MaterialButton(requireContext(), null, com.google.android.material.R.attr.materialButtonOutlinedStyle).apply {
            setText(R.string.detail_photo_retry); isAllCaps = false; minHeight = dp(48); visibility = View.GONE
        }
        parent.addView(image, LinearLayout.LayoutParams(-1,dp(216)))
        parent.addView(status, LinearLayout.LayoutParams(-1,-2))
        parent.addView(credit, LinearLayout.LayoutParams(-2,-2).apply { gravity = Gravity.END })
        parent.addView(button, LinearLayout.LayoutParams(-1,-2))
        if (!eligible) { status.setText(R.string.general_image_missing); return }
        fun placeholder() {
            image.setImageResource(R.drawable.ic_image); image.scaleType = ImageView.ScaleType.CENTER_INSIDE
            creditsDialog?.dismiss(); creditsDialog = null
            credit.setOnClickListener(null); credit.visibility = View.GONE
            button.visibility = View.GONE; button.isEnabled = true
            status.visibility = View.VISIBLE; status.setText(R.string.detail_photo_waiting)
        }
        resetImagePanel = { attempt.reset(); placeholder() }
        fun current() = binding === b && loadedOrigin == base && allowedOrigin() == base &&
            findNavController().currentDestination?.id == R.id.explorerDetailFragment &&
            image.parent === parent && viewLifecycleOwner.lifecycle.currentState.isAtLeast(androidx.lifecycle.Lifecycle.State.RESUMED)
        fun show(found: GeneralCatalogueImage): Boolean {
            val bytes = found.jpeg()
            val bitmap = BitmapFactory.decodeByteArray(bytes,0,bytes.size)
            if (bitmap == null || bitmap.width != found.width || bitmap.height != found.height) {
                bitmap?.recycle(); return false
            }
            val credits = android.text.SpannableStringBuilder()
            credits.append(getString(R.string.detail_photo_credit,found.uploaderCredit)).append("\n")
            fun link(label: String,url: String) {
                val start=credits.length; credits.append(label)
                credits.setSpan(android.text.style.URLSpan(url),start,credits.length,android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            }
            link(getString(R.string.detail_photo_original),found.url); credits.append(" · ")
            link(getString(R.string.review_image_product),found.productUrl); credits.append(" · ")
            link("CC BY-SA 3.0",ReviewedImageContract.LICENCE)
            credits.append("\n").append(ReviewedImageContract.NOTICE)
            credit.setOnClickListener {
                if (!current() || credit.visibility != View.VISIBLE || creditsDialog?.isShowing == true) return@setOnClickListener
                val body = text("").apply {
                    setTextIsSelectable(false)
                    this.text = credits
                    movementMethod = android.text.method.LinkMovementMethod.getInstance()
                    setPadding(dp(24), dp(8), dp(24), dp(16))
                }
                val scroll = android.widget.ScrollView(requireContext()).apply {
                    addView(body, FrameLayout.LayoutParams(-1, -2))
                }
                val dialog = com.google.android.material.dialog.MaterialAlertDialogBuilder(requireContext())
                    .setTitle(R.string.detail_photo_credits_title)
                    .setView(scroll)
                    .setPositiveButton(android.R.string.ok, null)
                    .create()
                creditsDialog = dialog
                dialog.setOnDismissListener { if (creditsDialog === dialog) creditsDialog = null }
                dialog.show()
            }
            image.scaleType=ImageView.ScaleType.FIT_CENTER; image.setImageBitmap(bitmap)
            credit.visibility=View.VISIBLE; button.visibility=View.GONE; status.visibility=View.GONE
            return true
        }
        fun fail(message: Int, retry: Boolean) {
            status.visibility=View.VISIBLE; status.setText(message)
            button.isEnabled=true; button.visibility=if(retry) View.VISIBLE else View.GONE
        }
        fun start(manual: Boolean) {
            if (!current() || (imageJob?.isActive == true) || !attempt.claim(manual)) return
            placeholder()
            val cached=CatalogueThumbnailMemory.get(base,d.recordId,d.gtin14)
            if(cached != null && show(cached)) return // Cache hit never renews the expiry or uses the network.
            status.setText(R.string.review_image_loading)
            val generation=++imageGeneration
            val appContext=requireContext().applicationContext
            val previous=imageJob
            imageJob=viewLifecycleOwner.lifecycleScope.launch {
                // A cancelled blocking HTTPS call may still be unwinding. Do not overlap it.
                previous?.join()
                if(generation != imageGeneration || !current()) return@launch
                val result=GeneralCatalogueImageApi.fetch(appContext,base,d.recordId,d.gtin14)
                if(generation != imageGeneration || !current()) return@launch
                var found=(result as? GeneralCatalogueImageApi.Result.Found)?.image
                val spec=DemoImageSpec.find(d.recordId,d.gtin14)
                if(result == GeneralCatalogueImageApi.Result.Problem.UNAVAILABLE && spec != null) {
                    val old=(CatalogueDemoImageApi.fetch(appContext,base,spec) as? CatalogueDemoImageApi.Result.Found)?.image
                    if(generation != imageGeneration || !current()) return@launch
                    if(old != null) found=GeneralCatalogueImage.validated(spec.record,spec.gtin,spec.key,spec.id,spec.revision,spec.width.toLong(),spec.height.toLong(),spec.url,old.jpeg(),spec.size.toLong(),spec.digest,old.uploaderCredit,ReviewedImageContract.LICENCE,spec.productUrl,ReviewedImageContract.NOTICE)
                }
                if(found != null) {
                    if(show(found)) CatalogueThumbnailMemory.put(base,found)
                    else fail(R.string.review_image_unexpected,true)
                    return@launch
                }
                fail(when(result) {
                    GeneralCatalogueImageApi.Result.Problem.INVALID -> R.string.review_image_invalid
                    GeneralCatalogueImageApi.Result.Problem.FORBIDDEN -> R.string.review_image_denied
                    GeneralCatalogueImageApi.Result.Problem.UNAVAILABLE -> R.string.review_image_unavailable
                    GeneralCatalogueImageApi.Result.Problem.TIMEOUT -> R.string.review_image_timeout
                    GeneralCatalogueImageApi.Result.Problem.CONNECTION -> R.string.review_image_connection
                    GeneralCatalogueImageApi.Result.Problem.NOT_FOUND -> R.string.general_image_missing
                    GeneralCatalogueImageApi.Result.Problem.BUSY -> R.string.general_image_busy
                    else -> R.string.review_image_unexpected
                },result != GeneralCatalogueImageApi.Result.Problem.NOT_FOUND && result != GeneralCatalogueImageApi.Result.Problem.INVALID)
            }
        }
        autoLoadPhotograph = { start(false) }
        button.setOnClickListener { start(true) }
    }

    /** Optional enrichment: independent of existing details, save and prediction handoff. */
    private fun addEnrichment(b: FragmentExplorerDetailBinding, d: ExplorerDetail, parent: LinearLayout) {
        val base = loadedOrigin ?: return
        val r = try { ExplorerEnrichmentRequest(ExplorerDetailRequest(d.recordId,d.gtin14,false)) }
            catch (_: IllegalArgumentException) { return }
        val button = MaterialButton(requireContext(), null, com.google.android.material.R.attr.materialButtonOutlinedStyle).apply {
            text = "More product information +"; isAllCaps = false; minHeight = dp(48)
            gravity = Gravity.START or Gravity.CENTER_VERTICAL
        }
        val content = LinearLayout(requireContext()).apply {
            orientation = LinearLayout.VERTICAL
            visibility = View.GONE; setPadding(dp(12), dp(8), dp(12), dp(14))
        }
        val status = text("").apply { accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE }
        content.addView(status, LinearLayout.LayoutParams(-1,-2))
        var loaded = false
        fun current() = binding === b && loadedOrigin == base && allowedOrigin() == base &&
            findNavController().currentDestination?.id == R.id.explorerDetailFragment && button.parent === parent
        parent.addView(button, LinearLayout.LayoutParams(-1,-2).apply { topMargin = dp(6) })
        parent.addView(content, LinearLayout.LayoutParams(-1,-2))
        button.setOnClickListener {
            if (!current() || enrichmentJob?.isActive == true) return@setOnClickListener
            if (loaded) {
                val open = content.visibility != View.VISIBLE
                content.visibility = if(open) View.VISIBLE else View.GONE
                button.text = if(open) "More product information −" else "More product information +"
                return@setOnClickListener
            }
            button.isEnabled = false; content.visibility = View.VISIBLE
            status.text = "Loading additional source information…"
            enrichmentJob = viewLifecycleOwner.lifecycleScope.launch {
                val result = ExplorerEnrichmentApi.fetch(base,r)
                if (!current()) return@launch
                button.isEnabled = true
                when(result) {
                    is ExplorerEnrichmentApi.Result.Found -> {
                        loaded = true
                        val m = result.metadata
                        content.removeAllViews()
                        val rows = EnrichmentDisplay.overview(m.rows)
                        fun addField(label: String, value: String) {
                            val heading = text(label).apply {
                                setTypeface(typeface, android.graphics.Typeface.BOLD)
                                setTextIsSelectable(false)
                                setPadding(0, dp(10), 0, dp(2))
                            }
                            content.addView(heading, LinearLayout.LayoutParams(-1,-2))
                            content.addView(text(value).apply { setPadding(0, 0, 0, dp(6)) }, LinearLayout.LayoutParams(-1,-2))
                        }
                        if (rows.isEmpty()) content.addView(text("No additional overview fields recorded."))
                        rows.forEach { (label, value) -> addField(label, value) }
                        addField("Product photograph", if(m.hasImageCandidate) "Source reference recorded" else "Not recorded")
                        content.addView(text("Source: Open Food Facts and checked USDA links. Missing fields are not evidence of absence.").apply {
                            val attr = android.util.TypedValue()
                            if (context.theme.resolveAttribute(com.google.android.material.R.attr.textAppearanceBodySmall, attr, true) && attr.resourceId != 0) setTextAppearance(attr.resourceId)
                            setPadding(0, dp(8), 0, dp(8))
                        })
                        section(content, "All source fields") {
                            m.rows.joinToString("\n\n") { (label,value) -> "$label\n$value" } +
                                "\n\nProduct photograph reference: " + if(m.hasImageCandidate) "Source reference recorded" else "Not recorded"
                        }
                        button.text = "More product information −"
                    }
                    is ExplorerEnrichmentApi.Result.Problem -> {
                        status.text = when(result) {
                            ExplorerEnrichmentApi.Result.Problem.INVALID -> "Invalid product or server configuration."
                            ExplorerEnrichmentApi.Result.Problem.AMBIGUOUS -> "Conflicting product identity; extended data not shown."
                            ExplorerEnrichmentApi.Result.Problem.NOT_FOUND -> "Extended information not available for this product."
                            ExplorerEnrichmentApi.Result.Problem.UNAVAILABLE -> "Extended information service unavailable."
                            ExplorerEnrichmentApi.Result.Problem.TIMEOUT -> "Extended information request timed out."
                            ExplorerEnrichmentApi.Result.Problem.CONNECTION -> "Could not connect to your configured server."
                            ExplorerEnrichmentApi.Result.Problem.UNEXPECTED -> "Extended information could not be verified."
                        }
                        button.text = "Retry additional information"
                    }
                }
            }
        }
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
        clearPhotograph(); resetImagePanel = null; autoLoadPhotograph = null
        enrichmentJob?.cancel(); enrichmentJob = null
        job?.cancel(); job = null; saveJob?.cancel(); saveJob = null; binding = null; loadedOrigin = null
        super.onDestroyView()
    }
}
