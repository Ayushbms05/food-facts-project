package com.example.foodfact.ui

import android.graphics.BitmapFactory
import android.graphics.Typeface
import android.os.Bundle
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.method.LinkMovementMethod
import android.text.style.URLSpan
import android.view.Gravity
import android.view.View
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import com.example.foodfact.R
import com.example.foodfact.network.*
import com.google.android.material.button.MaterialButton
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/** Separate read-only catalogue comparison. Existing library comparison is unchanged. */
class CatalogueComparisonFragment : Fragment(R.layout.fragment_catalogue_comparison) {
    private var root: LinearLayout? = null
    private var load: Job? = null
    private var creditsDialog: AlertDialog? = null
    private var generation = 0L
    private fun dp(n: Int) = (n * resources.displayMetrics.density + 0.5f).toInt()
    private fun allowed(base: String) = context?.let { ScopeEndpoint.enabled(it) && ScopeEndpoint.current(it) == base && ExplorerDestination.eligible(base) } == true
    private fun label(value: CharSequence, size: Float = 14f, bold: Boolean = false) = TextView(requireContext()).apply {
        text = value; textSize = size
        if (bold) setTypeface(typeface, Typeface.BOLD)
        setPadding(0, dp(4), 0, dp(4))
    }
    private fun button(text: String, action: () -> Unit) = MaterialButton(requireContext(), null, com.google.android.material.R.attr.materialButtonOutlinedStyle).apply {
        this.text = text; isAllCaps = false; minimumHeight = dp(48); setOnClickListener { action() }
    }
    private fun filledChatButton(text: String, action: () -> Unit) = MaterialButton(requireContext()).apply {
        this.text = text; isAllCaps = false; minimumHeight = dp(48)
        backgroundTintList = android.content.res.ColorStateList(
            arrayOf(intArrayOf(-android.R.attr.state_enabled), intArrayOf()),
            intArrayOf(android.graphics.Color.rgb(110,125,115), android.graphics.Color.rgb(35,91,67)))
        setTextColor(android.graphics.Color.WHITE); setOnClickListener { action() }
    }
    private fun column() = LinearLayout(requireContext()).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(10),dp(8),dp(10),dp(8)) }
    private fun card() = column().apply { setBackgroundResource(R.drawable.scope_product_card) }
    private fun append(parent: LinearLayout, child: View) = parent.addView(child, LinearLayout.LayoutParams(-1,-2).apply { bottomMargin = dp(10) })
    private fun pair(parent: LinearLayout, a: View, b: View) {
        val row = LinearLayout(requireContext()).apply { orientation = LinearLayout.HORIZONTAL; setBaselineAligned(false); gravity = Gravity.TOP }
        row.addView(a, LinearLayout.LayoutParams(0,-1,1f).apply { marginEnd = dp(4) })
        row.addView(b, LinearLayout.LayoutParams(0,-1,1f).apply { marginStart = dp(4) })
        append(parent,row)
    }
    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        root = view.findViewById(R.id.catalogueComparisonContent)
        val args = arguments
        val base = args?.getString("comparisonOrigin").orEmpty()
        val requests = runCatching {
            val input = requireNotNull(args)
            listOf(ExplorerDetailRequest(input.getLong("firstRecord"), input.getString("firstGtin").orEmpty(), false),
                ExplorerDetailRequest(input.getLong("secondRecord"), input.getString("secondGtin").orEmpty(), false)).also {
                require(it.all { r -> r.recordId > 0 } && it[0].recordId != it[1].recordId && it[0].gtin14 != it[1].gtin14)
            }
        }.getOrNull()
        if (requests == null || !allowed(base)) { root?.addView(label("Comparison unavailable. Return to Food Explorer and select two products.")); return }
        fetch(base, requests)
    }
    private fun fetch(base: String, requests: List<ExplorerDetailRequest>) {
        val parent = root ?: return
        val ticket = ++generation
        load?.cancel(); parent.removeAllViews()
        if (!allowed(base)) { parent.addView(label("Your configured server changed. Return to Food Explorer.")); return }
        parent.addView(label("Loading product information…", 18f, true))
        parent.addView(ProgressBar(requireContext()))
        load = viewLifecycleOwner.lifecycleScope.launch {
            val details = mutableListOf<ExplorerDetail>()
            for (r in requests) {
                if (!current(parent, ticket, base)) return@launch
                val result = ExplorerDetailApi.fetch(base,r)
                if (!current(parent, ticket, base)) return@launch
                if (result is ExplorerDetailApi.Result.Found) details.add(result.detail) else {
                    parent.removeAllViews()
                    parent.addView(label("Could not verify both products (${(result as ExplorerDetailApi.Result.Problem).name.lowercase()}). No comparison shown."))
                    parent.addView(button("Retry comparison") { fetch(base,requests) })
                    return@launch
                }
            }
            parent.removeAllViews()
            val panels = details.mapIndexed { i,d -> photoPanel(d,i+1) }
            pair(parent,panels[0].container,panels[1].container)
            append(parent,filledChatButton("Ask AI about these products") { openProductChat(base,details[0],details[1]) })
            append(parent,label("Recorded source data. NOVA describes processing, not overall nutritional quality. Missing data does not establish absence.", 12f))
            section(parent,"Overview",CatalogueComparisonFields.overview(details[0],details[1]))
            val nutrition = CatalogueComparisonFields.nutritionSections(details[0],details[1])
            val nutritionCard = card()
            nutritionCard.addView(label("Nutrition information",18f,true))
            nutritionCard.addView(label("Recorded 100g fields; original units. Check source basis in Overview. Serving-based or differently measured values may not be comparable. No conversion or ranking.",12f))
            table(nutritionCard,nutrition.common)
            if (nutrition.additional.isNotEmpty()) expandable(nutritionCard,"Additional nutrients and source fields",nutrition.additional)
            append(parent,nutritionCard)
            section(parent,"Ingredients and declarations",CatalogueComparisonFields.declarations(details[0],details[1]), wideValues = true)
            // Cache first, at most one new upstream request in flight. No automatic retries.
            val app = requireContext().applicationContext
            for (p in panels) {
                if (!current(parent,ticket,base)) return@launch
                val cached = CatalogueThumbnailMemory.get(base,p.detail.recordId,p.detail.gtin14)
                if (cached != null) showPhoto(p,cached,base)
                else if (GeneralCatalogueImage.supported(p.detail.recordId,p.detail.gtin14)) p.status.text = "Photograph not loaded"
            }
            for (p in panels) {
                if (!current(parent,ticket,base)) return@launch
                if (p.loaded || !GeneralCatalogueImage.supported(p.detail.recordId,p.detail.gtin14)) continue
                p.status.text = "Loading photograph…"
                val result = GeneralCatalogueImageApi.fetch(app,base,p.detail.recordId,p.detail.gtin14)
                if (!current(parent,ticket,base)) return@launch
                if (result is GeneralCatalogueImageApi.Result.Found) {
                    CatalogueThumbnailMemory.put(base,result.image); showPhoto(p,result.image,base)
                } else {
                    p.status.text = "Photograph unavailable"
                    // A transport/limit failure can leave an upstream operation running. Do not queue another miss.
                    if (result != GeneralCatalogueImageApi.Result.Problem.NOT_FOUND) break
                }
                delay(2200L)
            }
        }
    }
    private fun current(parent: LinearLayout, ticket: Long, base: String): Boolean {
        if (root !== parent || generation != ticket) return false
        if (!allowed(base)) { parent.removeAllViews(); parent.addView(label("Your configured server changed. Return to Food Explorer.")); return false }
        return true
    }
    private data class PhotoPanel(val detail: ExplorerDetail,val container: LinearLayout,val image: ImageView,val status: TextView,val credits: MaterialButton,var loaded: Boolean = false)
    private fun photoPanel(d: ExplorerDetail, index: Int): PhotoPanel {
        val c = card(); c.addView(label("PRODUCT $index", 12f,true))
        val image = ImageView(requireContext()).apply {
            scaleType = ImageView.ScaleType.FIT_CENTER; setImageResource(R.drawable.ic_explorer_package)
            contentDescription = "Product $index photograph"; setPadding(dp(10),dp(10),dp(10),dp(10))
        }
        c.addView(image,LinearLayout.LayoutParams(-1,dp(132)))
        val status = label("Photograph unavailable",12f); c.addView(status)
        val credit = button("Photo credits") {}; credit.visibility = View.GONE; credit.textSize = 12f; c.addView(credit)
        c.addView(label(d.name ?: "Name not recorded",16f,true)); c.addView(label(d.brands ?: "Brand not recorded",13f))
        c.addView(label(d.gtin14,12f)); return PhotoPanel(d,c,image,status,credit)
    }
    private fun showPhoto(p: PhotoPanel, photo: GeneralCatalogueImage, base: String) {
        val bytes = photo.jpeg(); val bitmap = BitmapFactory.decodeByteArray(bytes,0,bytes.size) ?: return
        p.image.setImageBitmap(bitmap); p.loaded = true; p.status.visibility = View.GONE; p.credits.visibility = View.VISIBLE
        p.credits.setOnClickListener {
            if (!allowed(base) || root == null || creditsDialog?.isShowing == true) return@setOnClickListener
            val s = SpannableStringBuilder("Photo: ${photo.uploaderCredit}\nOpen Food Facts · CC BY-SA 3.0\n")
            fun link(label: String, url: String) { val start = s.length; s.append(label); s.setSpan(URLSpan(url),start,s.length,Spanned.SPAN_EXCLUSIVE_EXCLUSIVE) }
            link("Original photograph",photo.url); s.append(" · "); link("Source product",photo.productUrl); s.append(" · "); link("Licence",ReviewedImageContract.LICENCE)
            s.append("\n").append(ReviewedImageContract.NOTICE)
            val body = label(s).apply { movementMethod = LinkMovementMethod.getInstance(); setPadding(dp(24),dp(12),dp(24),dp(12)) }
            val dialog = MaterialAlertDialogBuilder(requireContext()).setTitle("Photograph attribution").setView(body).setPositiveButton(android.R.string.ok,null).create()
            creditsDialog = dialog; dialog.setOnDismissListener { if (creditsDialog === dialog) creditsDialog = null }; dialog.show()
        }
    }
    private fun divider(parent: LinearLayout) {
        parent.addView(View(requireContext()).apply {
            // Theme-aware subdued divider (default text colour, reduced opacity).
            setBackgroundColor(label("").currentTextColor); alpha = 0.13f
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        },LinearLayout.LayoutParams(-1,dp(1).coerceAtLeast(1)))
    }
    private fun cells(parent: LinearLayout, values: List<String>, weights: List<Float>, header: Boolean = false) {
        val row = LinearLayout(requireContext()).apply { orientation = LinearLayout.HORIZONTAL; setBaselineAligned(false); gravity = Gravity.TOP }
        values.forEachIndexed { i,value ->
            val v = label(value,if (header) 12f else 14f,header || (values.size == 3 && i == 0)).apply {
                setPadding(dp(4),dp(7),dp(4),dp(7))
                if (!header && values.size == 3 && i > 0) contentDescription = "${values[0]}, Product $i: $value"
            }
            row.addView(v,LinearLayout.LayoutParams(0,-2,weights[i]))
        }
        parent.addView(row,LinearLayout.LayoutParams(-1,-2))
    }
    private fun table(parent: LinearLayout, rows: List<CatalogueComparisonFields.Row>, wideValues: Boolean = false) {
        if (rows.isEmpty()) { parent.addView(label("No entries recorded in this section",13f)); return }
        val weights = listOf(1.15f,1f,1f)
        if (wideValues) cells(parent,listOf("Product 1","Product 2"),listOf(1f,1f),true)
        else cells(parent,listOf("Field","Product 1","Product 2"),weights,true)
        for (r in rows.take(64)) {
            divider(parent)
            if (wideValues) {
                parent.addView(label(r.label,14f,true))
                cells(parent,listOf(r.first,r.second),listOf(1f,1f))
            } else cells(parent,listOf(r.label,r.first,r.second),weights)
        }
        if (rows.size > 64) parent.addView(label("Showing 64 source fields in this section; see individual product details for remaining fields.",12f))
    }
    private fun expandable(parent: LinearLayout, title: String, rows: List<CatalogueComparisonFields.Row>) {
        val body = LinearLayout(requireContext()).apply { orientation = LinearLayout.VERTICAL; visibility = View.GONE }
        val toggle = button("$title (${rows.size}) +") {}
        toggle.textSize = 13f
        append(parent,toggle)
        // Build only on first expansion to keep the initial screen lightweight.
        toggle.setOnClickListener {
            val opening = body.visibility != View.VISIBLE
            if (opening && body.childCount == 0) table(body,rows)
            body.visibility = if (opening) View.VISIBLE else View.GONE
            toggle.text = "$title (${rows.size}) ${if (opening) "−" else "+"}"
        }
        parent.addView(body,LinearLayout.LayoutParams(-1,-2))
    }
    private fun section(parent: LinearLayout, title: String, rows: List<CatalogueComparisonFields.Row>, wideValues: Boolean = false) {
        val c = card(); c.addView(label(title,18f,true)); table(c,rows,wideValues); append(parent,c)
    }
    private var chatDialog: android.app.Dialog? = null
    private var chatJob: Job? = null
    @Suppress("DEPRECATION") // Resize is also needed for IME inset dispatch on older Android versions.
    private fun openProductChat(base: String, first: ExplorerDetail, second: ExplorerDetail) {
        if (!allowed(base) || root == null || chatDialog?.isShowing == true) return
        val dialog = android.app.Dialog(requireContext(), R.style.Theme_FOODFACT)
        val surface = com.google.android.material.color.MaterialColors.getColor(requireContext(), com.google.android.material.R.attr.colorSurface, android.graphics.Color.WHITE)
        val onSurface = com.google.android.material.color.MaterialColors.getColor(requireContext(), com.google.android.material.R.attr.colorOnSurface, android.graphics.Color.BLACK)
        val secondary = com.google.android.material.color.MaterialColors.getColor(requireContext(), com.google.android.material.R.attr.colorOnSurfaceVariant, onSurface)
        val variant = com.google.android.material.color.MaterialColors.getColor(requireContext(), com.google.android.material.R.attr.colorSurfaceVariant, surface)
        val green = android.graphics.Color.rgb(35,91,67)
        fun rounded(color: Int) = android.graphics.drawable.GradientDrawable().apply { setColor(color); cornerRadius = dp(16).toFloat() }
        val panel = LinearLayout(requireContext()).apply {
            orientation = LinearLayout.VERTICAL; setBackgroundColor(surface)
            isFocusableInTouchMode = true
        }
        val header = LinearLayout(requireContext()).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(16),dp(4),dp(12),dp(4))
        }
        header.addView(label("IngrediScope AI",22f,true).apply { setTextColor(onSurface) },LinearLayout.LayoutParams(0,-2,1f))
        header.addView(button("Close") { dialog.dismiss() },LinearLayout.LayoutParams(-2,-2))
        panel.addView(header,LinearLayout.LayoutParams(-1,-2))
        val contextLine = label("1. ${first.name ?: first.gtin14}\n2. ${second.name ?: second.gtin14}",13f,true).apply {
            setTextColor(secondary); maxLines = 2; ellipsize = android.text.TextUtils.TruncateAt.END
            setPadding(dp(16),0,dp(16),dp(8))
        }
        panel.addView(contextLine,LinearLayout.LayoutParams(-1,-2))
        val transcript = LinearLayout(requireContext()).apply {
            orientation = LinearLayout.VERTICAL; setPadding(dp(12),dp(8),dp(12),dp(12))
        }
        val scroll = android.widget.ScrollView(requireContext()).apply {
            addView(transcript, android.widget.FrameLayout.LayoutParams(-1,-2)); isFillViewport = true
            clipToPadding = false; isFocusable = false
        }
        // Only the transcript gets the remaining height. Header and composer are never children of the scroll view.
        panel.addView(scroll,LinearLayout.LayoutParams(-1,0,1f))
        val composer = LinearLayout(requireContext()).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(12),dp(6),dp(12),dp(8)); setBackgroundColor(surface)
        }
        val input = android.widget.EditText(requireContext()).apply {
            hint = "Ask about these products"; setSingleLine(true); textSize = 16f
            setTextColor(onSurface); setHintTextColor(secondary)
            background = rounded(variant); setPadding(dp(12),dp(12),dp(12),dp(12))
            minHeight = dp(48); filters = arrayOf(android.text.InputFilter.LengthFilter(256))
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
            // setInputType can reset single-line settings on some Android versions.
            setSingleLine(true)
            imeOptions = android.view.inputmethod.EditorInfo.IME_ACTION_SEND or android.view.inputmethod.EditorInfo.IME_FLAG_NO_EXTRACT_UI
        }
        composer.addView(input,LinearLayout.LayoutParams(0,-2,1f))
        val send = filledChatButton("Send") {}
        composer.addView(send,LinearLayout.LayoutParams(-2,-2).apply { marginStart = dp(8) })
        panel.addView(composer,LinearLayout.LayoutParams(-1,-2))
        fun bottom() {
            // Do not use fullScroll(FOCUS_DOWN): it can move focus away from the composer.
            scroll.post { if (chatDialog === dialog) scroll.scrollTo(0,maxOf(0,transcript.height-scroll.height)) }
        }
        fun message(who: String, value: String) {
            val mine = who == "You"
            val bubble = LinearLayout(requireContext()).apply {
                orientation = LinearLayout.VERTICAL; background = rounded(if(mine) green else variant)
                setPadding(dp(12),dp(8),dp(12),dp(8))
            }
            val foreground = if(mine) android.graphics.Color.WHITE else onSurface
            bubble.addView(label(who,12f,true).apply { setTextColor(foreground) })
            bubble.addView(label(value,15f).apply { setTextColor(foreground); setTextIsSelectable(true) })
            transcript.addView(bubble,LinearLayout.LayoutParams(-1,-2).apply {
                bottomMargin = dp(10); if(mine) marginStart = dp(38) else marginEnd = dp(24)
            })
            bottom()
        }
        message("IngrediScope AI","Ask about recorded ingredients, NOVA, declarations or nutrient fields. Try protein, sugar or fibre, then a follow-up such as “What about product 2?” No personal details, please. Missing records do not establish absence.")
        val suggestions = LinearLayout(requireContext()).apply { orientation = LinearLayout.VERTICAL }
        suggestions.addView(label("Try a question",12f,true).apply { setTextColor(secondary) })
        val prompts = listOf("What ingredients are listed?", "What are their NOVA classifications?", "How much protein is there in each product?")
        val chips = prompts.map { q -> button(q) { input.setText(q); input.setSelection(input.text.length); input.requestFocus() }.also { suggestions.addView(it,LinearLayout.LayoutParams(-1,-2)) } }
        transcript.addView(suggestions,LinearLayout.LayoutParams(-1,-2))
        var count = 0
        var nutrientContext: String? = null
        var busy = false
        fun refresh() {
            val available = count < 12 && allowed(base)
            input.isEnabled = available
            send.isEnabled = available && !busy && input.text.isNotBlank()
            chips.forEach { it.isEnabled = available && !busy }
        }
        input.addTextChangedListener(object : android.text.TextWatcher {
            override fun beforeTextChanged(s: CharSequence?,start: Int,count: Int,after: Int) {}
            override fun onTextChanged(s: CharSequence?,start: Int,before: Int,count: Int) { refresh() }
            override fun afterTextChanged(s: android.text.Editable?) {}
        })
        fun submit() {
            if (!allowed(base) || chatDialog !== dialog || busy || chatJob?.isActive == true || count >= 12) return
            val q = input.text.toString().trim()
            if(q.isEmpty()) return
            count++; busy = true; suggestions.visibility = View.GONE
            message("You",q); input.text.clear(); refresh()
            val pending = label("Checking recorded information…",13f).apply { setTextColor(secondary) }
            transcript.addView(pending); bottom()
            chatJob = viewLifecycleOwner.lifecycleScope.launch {
                val response = ProductChatApi.ask(base,first,second,q,nutrientContext)
                if(chatDialog !== dialog || !dialog.isShowing || root==null) return@launch
                transcript.removeView(pending); busy = false
                if (!allowed(base)) { message("IngrediScope AI","Server changed. Close this chat and reopen comparison."); refresh(); return@launch }
                nutrientContext = response?.nutrientContext
                message("IngrediScope AI",response?.text ?: "Chat unavailable. Check that the private product-chat server and Ollama are running. No automatic retry.")
                if(count>=12) message("IngrediScope AI","This chat has reached its 12-question limit.")
                refresh()
            }
        }
        send.setOnClickListener { submit() }
        input.setOnEditorActionListener { _, actionId, _ ->
            if (actionId == android.view.inputmethod.EditorInfo.IME_ACTION_SEND) { submit(); true } else false
        }
        chatDialog = dialog
        dialog.setOnDismissListener { if(chatDialog===dialog) { chatJob?.cancel(); chatJob=null; chatDialog=null } }
        dialog.setContentView(panel)
        val window = requireNotNull(dialog.window)
        androidx.core.view.WindowCompat.setDecorFitsSystemWindows(window,false)
        window.setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE or android.view.WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_HIDDEN)
        androidx.core.view.ViewCompat.setOnApplyWindowInsetsListener(panel) { view, insets ->
            val bars = insets.getInsets(androidx.core.view.WindowInsetsCompat.Type.systemBars() or androidx.core.view.WindowInsetsCompat.Type.displayCutout())
            val ime = insets.getInsets(androidx.core.view.WindowInsetsCompat.Type.ime())
            view.setPadding(bars.left,bars.top,bars.right,maxOf(bars.bottom,ime.bottom))
            androidx.core.view.WindowInsetsCompat.CONSUMED
        }
        scroll.addOnLayoutChangeListener { _, _, top, _, end, _, oldTop, _, oldEnd ->
            if (end-top != oldEnd-oldTop && input.hasFocus()) bottom()
        }
        dialog.show()
        window.setLayout(-1,-1)
        val light = (resources.configuration.uiMode and android.content.res.Configuration.UI_MODE_NIGHT_MASK) != android.content.res.Configuration.UI_MODE_NIGHT_YES
        androidx.core.view.WindowCompat.getInsetsController(window,panel).apply {
            isAppearanceLightStatusBars = light; isAppearanceLightNavigationBars = light
        }
        panel.requestFocus(); androidx.core.view.ViewCompat.requestApplyInsets(panel); refresh()
    }
    override fun onDestroyView() {
        chatJob?.cancel(); chatJob=null; chatDialog?.dismiss(); chatDialog=null
        generation++; load?.cancel(); load = null; creditsDialog?.dismiss(); creditsDialog = null; root = null
        super.onDestroyView()
    }
}
