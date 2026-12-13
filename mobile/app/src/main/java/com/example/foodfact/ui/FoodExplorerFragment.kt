package com.example.foodfact.ui

import android.os.Bundle
import android.graphics.BitmapFactory
import android.widget.ImageView
import com.example.foodfact.network.CatalogueThumbnailMemory
import com.example.foodfact.network.CatalogueComparisonSelection
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.AdapterView
import android.widget.ArrayAdapter
import android.widget.BaseAdapter
import android.widget.TextView
import androidx.core.widget.doAfterTextChanged
import androidx.fragment.app.Fragment
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.appcompat.app.AlertDialog
import com.example.foodfact.network.BrowseDestination
import com.example.foodfact.network.BrowseQuery
import com.example.foodfact.network.BrowseShortcut
import com.example.foodfact.network.BrowseState
import com.example.foodfact.network.ExplorerBrowseApi
import androidx.navigation.fragment.findNavController
import com.example.foodfact.network.ExplorerDetailRequest
import com.example.foodfact.R
import com.example.foodfact.databinding.FragmentFoodExplorerBinding
import com.example.foodfact.network.ExplorerItem
import com.example.foodfact.network.ExplorerQuery
import com.example.foodfact.network.ExplorerScope
import com.example.foodfact.network.ExplorerSearchApi
import com.example.foodfact.network.ExplorerState
import com.example.foodfact.network.ScopeEndpoint
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch

/** View-scoped, explicit catalogue searches. No telemetry or saved query history. */
class FoodExplorerFragment : Fragment(R.layout.fragment_food_explorer) {
    private var binding: FragmentFoodExplorerBinding? = null
    private val state = ExplorerState()
    private val comparison = CatalogueComparisonSelection()
    private var compareMode = false
    private val browse = BrowseState()
    private var selected: BrowseShortcut? = null
    private var submittedBrowse: BrowseQuery? = null
    private var categoryMessage: Int? = null
    private var chooser: AlertDialog? = null
    private val busy get() = state.active != null || browse.pageTicket != null || browse.shortcutTicket != null
    private val items get() = if (selected == null) state.items else browse.items
    private val cursor get() = if (selected == null) state.cursor else browse.cursor
    private val loaded get() = if (selected == null) state.hasLoaded else browse.hasLoaded
    private val cap get() = if (selected == null) state.reachedLocalCap else browse.reachedLocalCap
    private val canMore get() = if (selected == null) state.canLoadMore else browse.canLoadMore
    private var job: Job? = null
    private var origin: String? = null
    private var submitted: ExplorerQuery? = null
    private var message = R.string.explorer_prompt
    private var rows: ResultAdapter? = null
    // Retain only in-memory results while this fragment is on the details back stack.
    private var returningFromDetail = false
    private var listPosition = 0
    private var listTop = 0

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        val b = FragmentFoodExplorerBinding.bind(view)
        binding = b
        val restore = returningFromDetail && origin != null && origin == allowedOrigin() && (submitted != null || submittedBrowse != null)
        returningFromDetail = false
        if (!restore) {
            clear()
            listPosition = 0; listTop = 0
        }
        origin = allowedOrigin()
        fun spinner(values: Int) = ArrayAdapter.createFromResource(requireContext(), values,
            android.R.layout.simple_spinner_item).also {
            it.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)
        }
        b.explorerScope.adapter = spinner(R.array.explorer_scopes)
        b.explorerNova.adapter = spinner(R.array.explorer_nova_options)
        rows = ResultAdapter(); b.explorerResults.adapter = rows
        if (restore) {
            b.explorerQuery.setText(submittedBrowse?.text ?: submitted?.text.orEmpty())
            b.explorerScope.setSelection((submittedBrowse?.scope ?: submitted?.scope ?: ExplorerScope.ALL).ordinal)
            b.explorerNova.setSelection(submittedBrowse?.nova ?: submitted?.nova ?: 0)
            b.explorerIndia.isChecked = submittedBrowse?.indiaOnly ?: submitted?.indiaOnly ?: false
        }
        b.explorerCategory.setOnClickListener { chooseCategory() }
        b.explorerCategoryClear.setOnClickListener {
            if (!busy) { clearProducts(); selected = null; categoryMessage = null; render() }
        }
        b.explorerFiltersToggle.setOnClickListener {
            val show = b.explorerFilters.visibility != View.VISIBLE
            b.explorerFilters.visibility = if (show) View.VISIBLE else View.GONE
            updateFilterLabel()
        }
        b.explorerInfo.setOnClickListener {
            MaterialAlertDialogBuilder(requireContext())
                .setTitle(R.string.refine_explorer_info_title)
                .setMessage(R.string.explorer_browse_info)
                .setPositiveButton(android.R.string.ok, null).show()
        }
        b.explorerQuery.doAfterTextChanged { inputsChanged() }
        val listener = object : AdapterView.OnItemSelectedListener {
            override fun onItemSelected(parent: AdapterView<*>?, view: View?, position: Int, id: Long) = inputsChanged()
            override fun onNothingSelected(parent: AdapterView<*>?) = inputsChanged()
        }
        b.explorerScope.onItemSelectedListener = listener
        b.explorerNova.onItemSelectedListener = listener
        b.explorerIndia.setOnCheckedChangeListener { _, _ -> inputsChanged() }
        b.explorerSearch.setOnClickListener { search(false) }
        b.explorerMore.setOnClickListener { search(true) }
        b.explorerQuery.setOnEditorActionListener { _, action, _ ->
            if (action == android.view.inputmethod.EditorInfo.IME_ACTION_SEARCH) { search(false); true } else false
        }
        b.explorerCompareMode.setOnClickListener {
            if (!busy && allowedOrigin() == origin && origin != null) {
                compareMode = !compareMode
                if (!compareMode) comparison.clear()
                render()
            }
        }
        b.explorerCompareOpen.setOnClickListener { openComparison() }
        b.explorerCompareClear.setOnClickListener { comparison.clear(); render() }
        b.explorerResults.setOnItemClickListener { _, _, position, _ ->
            items.getOrNull(position)?.let { if (compareMode) toggleComparison(it) else openDetail(it) }
        }
        render()
        if (restore) b.explorerResults.setSelectionFromTop(listPosition, listTop)
    }

    private fun allowedOrigin(): String? {
        val c = context ?: return null
        return ScopeEndpoint.current(c).takeIf { ScopeEndpoint.enabled(c) && BrowseDestination.eligible(it) }
    }

    override fun onResume() {
        super.onResume()
        if (origin != allowedOrigin()) {
            origin = allowedOrigin(); clear(); render()
        }
    }

    private fun query(): ExplorerQuery? {
        val b = binding ?: return null
        return try {
            ExplorerQuery(b.explorerQuery.text.toString().trim(),
                ExplorerScope.entries[b.explorerScope.selectedItemPosition.coerceIn(0, 2)],
                b.explorerNova.selectedItemPosition.takeIf { it in 1..4 }, b.explorerIndia.isChecked)
        } catch (_: IllegalArgumentException) { null }
    }

    private fun clear() {
        chooser?.dismiss(); chooser = null
        clearProducts(); browse.reset(); selected = null; categoryMessage = null
        comparison.clear(); compareMode = false
    }

    private fun clearProducts() {
        job?.cancel(); job = null; state.reset(); browse.resetProducts()
        browse.shortcutTicket?.let { browse.failShortcuts(it) }
        submitted = null; submittedBrowse = null; message = R.string.explorer_prompt
    }

    private fun browseQuery(): BrowseQuery? {
        val b = binding ?: return null
        val category = selected?.category ?: return null
        return try {
            BrowseQuery(category, b.explorerQuery.text.toString().trim().takeIf { it.isNotEmpty() },
                ExplorerScope.entries[b.explorerScope.selectedItemPosition.coerceIn(0, 2)],
                b.explorerNova.selectedItemPosition.takeIf { it in 1..4 }, b.explorerIndia.isChecked)
        } catch (_: IllegalArgumentException) { null }
    }

    private fun browseProblem(p: ExplorerBrowseApi.Result.Problem): Int = when (p) {
        ExplorerBrowseApi.Result.Problem.INVALID -> R.string.explorer_invalid
        ExplorerBrowseApi.Result.Problem.NOT_FOUND -> R.string.explorer_browse_missing
        ExplorerBrowseApi.Result.Problem.DISABLED -> R.string.explorer_browse_disabled
        ExplorerBrowseApi.Result.Problem.TIMEOUT -> R.string.explorer_timeout
        ExplorerBrowseApi.Result.Problem.DATABASE -> R.string.explorer_database
        ExplorerBrowseApi.Result.Problem.CONNECTION -> R.string.explorer_connection
        ExplorerBrowseApi.Result.Problem.UNEXPECTED -> R.string.explorer_unexpected
    }

    private fun chooseCategory() {
        val b = binding ?: return
        if (busy) return
        val current = allowedOrigin()
        if (current != origin) { clear(); origin = current }
        if (current == null) { render(); return }
        // Fetch fresh shortcuts only on explicit user action. A failed fetch leaves current results intact.
        val ticket = browse.startShortcuts(current)
        categoryMessage = null; render()
        job = viewLifecycleOwner.lifecycleScope.launch {
            val result = ExplorerBrowseApi.fetchShortcuts(ticket.base)
            if (binding !== b || browse.shortcutTicket !== ticket) return@launch
            if (allowedOrigin() != ticket.base) { origin = allowedOrigin(); clear(); render(); return@launch }
            when (result) {
                is ExplorerBrowseApi.Result.Found -> {
                    val old = browse.shortcuts
                    try {
                        if (!browse.acceptShortcuts(ticket, result.value)) return@launch
                    } catch (_: IllegalArgumentException) {
                        browse.failShortcuts(ticket); categoryMessage = R.string.explorer_unexpected; render(); return@launch
                    }
                    if (selected != null && old != browse.shortcuts) {
                        // Changed snapshot identity: do not keep or silently relabel old results.
                        state.reset(); browse.resetProducts(); submitted = null; submittedBrowse = null
                        selected = null; message = R.string.explorer_prompt
                    }
                    render()
                    if (viewLifecycleOwner.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) showCategories()
                }
                is ExplorerBrowseApi.Result.Problem -> {
                    if (browse.failShortcuts(ticket)) categoryMessage = browseProblem(result)
                    render()
                }
            }
        }
    }

    private fun showCategories() {
        val b = binding ?: return
        val base = origin ?: return
        val choices = browse.shortcuts.toList()
        if (choices.isEmpty()) return
        chooser?.dismiss()
        val labels = choices.map { it.displayName }.toTypedArray()
        chooser = MaterialAlertDialogBuilder(requireContext())
            .setTitle(R.string.explorer_browse_choose)
            .setSingleChoiceItems(labels, choices.indexOfFirst { it == selected }) { dialog, which ->
                dialog.dismiss()
                if (binding !== b || busy) return@setSingleChoiceItems
                if (allowedOrigin() != base || origin != base) { origin = allowedOrigin(); clear(); render(); return@setSingleChoiceItems }
                clearProducts(); selected = choices[which]; categoryMessage = null
                render(); search(false)
            }
            .setNegativeButton(android.R.string.cancel, null).create().also { it.show() }
    }

    private fun browseProducts(more: Boolean, current: String) {
        val b = binding ?: return
        val q = browseQuery()
        if (q == null) { clearProducts(); message = R.string.explorer_invalid; render(); return }
        val ticket = if (more) browse.more(current, q) ?: return else browse.start(current, q)
        submittedBrowse = q; submitted = null; state.reset(); message = R.string.explorer_loading
        hideKeyboard(b, more); render()
        job = viewLifecycleOwner.lifecycleScope.launch {
            val result = ExplorerBrowseApi.fetchProducts(ticket.base, ticket.request)
            if (binding !== b || browse.pageTicket !== ticket) return@launch
            if (allowedOrigin() != ticket.base) { origin = allowedOrigin(); clear(); render(); return@launch }
            when (result) {
                is ExplorerBrowseApi.Result.Found -> try {
                    if (browse.accept(ticket, result.value)) message = R.string.explorer_prompt
                } catch (_: IllegalArgumentException) {
                    browse.fail(ticket); message = R.string.explorer_unexpected
                }
                is ExplorerBrowseApi.Result.Problem -> if (browse.fail(ticket)) message = browseProblem(result)
            }
            render()
            if (!more) b.explorerResults.setSelection(0)
        }
    }

    private fun updateFilterLabel() {
        val b = binding ?: return
        val count = (if (b.explorerScope.selectedItemPosition > 0) 1 else 0) +
            (if (b.explorerNova.selectedItemPosition > 0) 1 else 0) +
            (if (b.explorerIndia.isChecked) 1 else 0)
        val open = b.explorerFilters.visibility == View.VISIBLE
        val label = getString(if (open) R.string.explorer_hide_filters else R.string.explorer_show_filters)
        b.explorerFiltersToggle.text = if (count == 0) label else getString(R.string.refine_filter_count, label, count)
    }

    private fun inputsChanged() {
        if ((submitted != null && query() != submitted) ||
            (submittedBrowse != null && browseQuery() != submittedBrowse)) { clearProducts(); render() }
        else if (submitted == null && submittedBrowse == null && message != R.string.explorer_prompt) {
            message = R.string.explorer_prompt; render()
        } else updateFilterLabel()
    }

    private fun search(more: Boolean) {
        val b = binding ?: return
        if (busy) return
        val current = allowedOrigin()
        if (current != origin) { clear(); origin = current }
        if (current == null) { render(); return }
        if (selected != null) { browseProducts(more, current); return }
        val q = query()
        if (q == null) { clearProducts(); message = R.string.explorer_invalid; render(); return }
        val ticket = if (more) state.more(current, q) ?: return else state.start(current, q)
        submitted = q; message = R.string.explorer_loading
        hideKeyboard(b, more)
        render()
        job = viewLifecycleOwner.lifecycleScope.launch {
            val result = ExplorerSearchApi.fetch(ticket.base, ticket.request)
            if (binding !== b || state.active !== ticket) return@launch
            if (allowedOrigin() != ticket.base) { origin = allowedOrigin(); clear(); render(); return@launch }
            when (result) {
                is ExplorerSearchApi.Result.Found -> {
                    try {
                        if (state.accept(ticket, result.page)) message = R.string.explorer_prompt
                    } catch (_: IllegalArgumentException) {
                        state.fail(ticket); message = R.string.explorer_unexpected
                    }
                }
                is ExplorerSearchApi.Result.Problem -> {
                    if (state.fail(ticket)) message = when (result) {
                        ExplorerSearchApi.Result.Problem.INVALID -> R.string.explorer_invalid
                        ExplorerSearchApi.Result.Problem.TIMEOUT -> R.string.explorer_timeout
                        ExplorerSearchApi.Result.Problem.DATABASE -> R.string.explorer_database
                        ExplorerSearchApi.Result.Problem.CONNECTION -> R.string.explorer_connection
                        ExplorerSearchApi.Result.Problem.UNEXPECTED -> R.string.explorer_unexpected
                    }
                }
            }
            render()
            if (!more) b.explorerResults.setSelection(0)
        }
    }

    private fun hideKeyboard(b: FragmentFoodExplorerBinding, more: Boolean) {
        val keyboard = requireContext().getSystemService(android.content.Context.INPUT_METHOD_SERVICE) as? android.view.inputmethod.InputMethodManager
        keyboard?.hideSoftInputFromWindow(b.explorerQuery.windowToken, 0)
        b.explorerQuery.clearFocus()
        if (!more) b.explorerFilters.visibility = View.GONE
    }

    private fun render() {
        val b = binding ?: return
        b.explorerCategory.isEnabled = origin != null && !busy
        b.explorerCategory.text = selected?.displayName ?: getString(R.string.explorer_browse_choose)
        b.explorerCategoryClear.visibility = if (selected != null) View.VISIBLE else View.GONE
        b.explorerCategoryClear.isEnabled = !busy
        b.explorerCategoryStatus.visibility = if (categoryMessage != null) View.VISIBLE else View.GONE
        b.explorerCategoryStatus.text = if (browse.shortcutTicket != null) getString(R.string.explorer_browse_loading_categories)
            else categoryMessage?.let { getString(it) }.orEmpty()
        b.explorerField.hint = getString(if (selected == null) R.string.explorer_hint else R.string.explorer_browse_hint)
        b.explorerSearch.text = getString(if (selected == null) R.string.explorer_search else R.string.explorer_browse_apply)
        b.explorerSearch.isEnabled = origin != null && !busy
        b.explorerField.isEnabled = !busy
        b.explorerQuery.isEnabled = !busy; b.explorerScope.isEnabled = !busy
        b.explorerFiltersToggle.isEnabled = !busy
        updateFilterLabel()
        b.explorerNova.isEnabled = !busy; b.explorerIndia.isEnabled = !busy
        b.explorerProgress.visibility = if (busy) View.VISIBLE else View.GONE
        b.explorerMore.visibility = if (cursor != null) View.VISIBLE else View.GONE
        b.explorerMore.isEnabled = origin != null && canMore && !busy
        b.explorerStatus.text = when {
            origin == null -> getString(R.string.explorer_private_backend)
            busy -> getString(if (browse.shortcutTicket != null) R.string.explorer_browse_loading_categories else if (selected != null) R.string.explorer_browse_loading else R.string.explorer_loading)
            message != R.string.explorer_prompt -> getString(message)
            cap -> getString(R.string.explorer_cap)
            loaded && items.isEmpty() -> getString(if (selected == null) R.string.explorer_empty else R.string.explorer_browse_empty)
            loaded && cursor == null -> getString(R.string.refine_results_end, items.size)
            loaded -> getString(R.string.explorer_loaded, items.size)
            else -> getString(if (selected == null) R.string.explorer_prompt else R.string.explorer_browse_prompt)
        }
        val empty = !busy && items.isEmpty()
        b.explorerEmptyMessage.text = b.explorerStatus.text
        b.explorerEmptyState.visibility = if (empty) View.VISIBLE else View.GONE
        b.explorerStatus.visibility = if (empty) View.GONE else View.VISIBLE
        b.explorerResults.visibility = if (items.isEmpty()) View.GONE else View.VISIBLE
        b.explorerCompareMode.text = getString(if (compareMode) R.string.catalogue_compare_cancel else R.string.catalogue_compare_start)
        b.explorerCompareMode.isEnabled = origin != null && !busy
        b.explorerCompareBar.visibility = if (compareMode) View.VISIBLE else View.GONE
        b.explorerCompareStatus.text = if (comparison.items.isEmpty()) getString(R.string.catalogue_compare_prompt)
            else comparison.items.mapIndexed { i, item -> "${i+1}. ${title(item)}" }.joinToString("\n")
        b.explorerCompareOpen.text = getString(R.string.catalogue_compare_count, comparison.items.size)
        b.explorerCompareOpen.isEnabled = origin != null && !busy && comparison.items.size == 2
        b.explorerCompareClear.isEnabled = comparison.items.isNotEmpty() && !busy
        rows?.notifyDataSetChanged()
    }

    private fun title(item: ExplorerItem) = item.productName?.takeIf { it.isNotBlank() } ?: getString(R.string.explorer_unknown_name)
    private fun brand(item: ExplorerItem) = item.brands?.takeIf { it.isNotBlank() } ?: getString(R.string.explorer_unknown_brand)
    private fun metadata(item: ExplorerItem): String = listOfNotNull(
        item.recordedNova?.let { getString(R.string.explorer_nova_value, it) } ?: getString(R.string.explorer_unknown_nova),
        if (item.indiaTagged == true) getString(R.string.explorer_india) else null,
        if (item.barcodeConflict) getString(R.string.explorer_conflict) else null
    ).joinToString(" · ")

    private fun toggleComparison(item: ExplorerItem) {
        if (busy) return
        val base = allowedOrigin()
        if (base == null || base != origin) { origin = base; clear(); render(); return }
        val message = when (comparison.toggle(item)) {
            CatalogueComparisonSelection.Outcome.INVALID -> R.string.catalogue_compare_invalid
            CatalogueComparisonSelection.Outcome.FULL -> R.string.catalogue_compare_full
            else -> null
        }
        if (message != null) MaterialAlertDialogBuilder(requireContext()).setMessage(message)
            .setPositiveButton(android.R.string.ok,null).show()
        render()
    }

    private fun openComparison() {
        val b = binding ?: return
        val base = allowedOrigin()
        if (base == null || base != origin) { origin = base; clear(); render(); return }
        val chosen = comparison.items
        if (busy || !compareMode || chosen.size != 2) return
        val nav = findNavController()
        if (nav.currentDestination?.id != R.id.foodExplorerFragment) return
        listPosition = b.explorerResults.firstVisiblePosition
        listTop = b.explorerResults.getChildAt(0)?.top ?: 0
        val args = Bundle().apply {
            putLong("firstRecord",chosen[0].recordId); putString("firstGtin",chosen[0].gtin14)
            putLong("secondRecord",chosen[1].recordId); putString("secondGtin",chosen[1].gtin14)
            putString("comparisonOrigin",base)
        }
        returningFromDetail = true
        try { nav.navigate(R.id.catalogueComparisonFragment,args) }
        catch (e: IllegalArgumentException) { returningFromDetail = false; throw e }
    }

    private fun openDetail(item: ExplorerItem) {
        val b = binding ?: return
        if (busy) return
        val base = allowedOrigin()
        if (base == null || base != origin) { origin = base; clear(); render(); return }
        val nav = findNavController()
        if (nav.currentDestination?.id != R.id.foodExplorerFragment) return
        if (item.barcodeConflict) {
            MaterialAlertDialogBuilder(requireContext()).setTitle(R.string.detail_ambiguous_title)
                .setMessage(R.string.detail_ambiguous).setPositiveButton(android.R.string.ok, null).show()
            return
        }
        try { ExplorerDetailRequest(item.recordId, item.gtin14, false) }
        catch (_: IllegalArgumentException) {
            MaterialAlertDialogBuilder(requireContext()).setMessage(R.string.detail_invalid)
                .setPositiveButton(android.R.string.ok, null).show()
            return
        }
        listPosition = b.explorerResults.firstVisiblePosition
        listTop = b.explorerResults.getChildAt(0)?.top ?: 0
        val args = Bundle().apply {
            putLong("recordId", item.recordId)
            putString("gtin14", item.gtin14)
            putString("detailOrigin", base)
        }
        returningFromDetail = true
        try { nav.navigate(R.id.explorerDetailFragment, args) }
        catch (e: IllegalArgumentException) { returningFromDetail = false; throw e }
    }

    private inner class ResultAdapter : BaseAdapter() {
        override fun getCount() = items.size
        override fun getItem(position: Int) = items[position]
        override fun getItemId(position: Int) = getItem(position).recordId
        override fun hasStableIds() = true
        override fun getView(position: Int, convertView: View?, parent: ViewGroup): View {
            val v = convertView ?: LayoutInflater.from(parent.context).inflate(R.layout.view_explorer_result, parent, false)
            val item = getItem(position)
            v.findViewById<TextView>(R.id.explorerItemName).text = title(item)
            v.findViewById<TextView>(R.id.explorerItemBrand).text = brand(item)
            v.findViewById<TextView>(R.id.explorerItemMeta).text = metadata(item)
            val marker = v.findViewById<TextView>(R.id.explorerItemCompare)
            marker.visibility = if (compareMode) View.VISIBLE else View.GONE
            marker.text = getString(if (comparison.contains(item)) R.string.catalogue_compare_selected else if (item.barcodeConflict) R.string.catalogue_compare_unavailable else R.string.catalogue_compare_select)
            val thumb=v.findViewById<ImageView>(R.id.explorerItemThumbnail)
            val placeholder=v.findViewById<ImageView>(R.id.explorerItemPlaceholder)
            val credit=v.findViewById<TextView>(R.id.explorerItemPhotoCredit)
            thumb.setImageDrawable(null);thumb.visibility=View.GONE;placeholder.visibility=View.VISIBLE
            credit.text="";credit.visibility=View.GONE
            val photo=if (!item.barcodeConflict) CatalogueThumbnailMemory.get(allowedOrigin(),item.recordId,item.gtin14) else null
            if (photo!=null) {
                val bytes=photo.jpeg()
                val bitmap=BitmapFactory.decodeByteArray(bytes,0,bytes.size,BitmapFactory.Options().apply { inSampleSize=2 })
                if (bitmap!=null) {
                    thumb.setImageBitmap(bitmap);thumb.visibility=View.VISIBLE;placeholder.visibility=View.GONE
                    credit.text=getString(R.string.general_thumbnail_credit,photo.uploaderCredit);credit.visibility=View.VISIBLE
                }
            }
            return v
        }
    }

    override fun onDestroyView() {
        chooser?.dismiss(); chooser = null
        if (returningFromDetail) {
            job?.cancel(); job = null
        } else { clear(); CatalogueThumbnailMemory.clear() }
        binding?.explorerResults?.adapter = null; rows = null; binding = null
        super.onDestroyView()
    }
}
