package com.example.foodfact.ui

import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.AdapterView
import android.widget.ArrayAdapter
import android.widget.BaseAdapter
import android.widget.TextView
import androidx.core.widget.doAfterTextChanged
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import androidx.navigation.fragment.findNavController
import com.example.foodfact.network.ExplorerDetailRequest
import com.example.foodfact.R
import com.example.foodfact.databinding.FragmentFoodExplorerBinding
import com.example.foodfact.network.ExplorerDestination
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
        val restore = returningFromDetail && origin != null && origin == allowedOrigin() && submitted != null
        returningFromDetail = false
        if (!restore) {
            state.reset(); submitted = null; message = R.string.explorer_prompt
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
        if (restore) submitted?.let { q ->
            b.explorerQuery.setText(q.text)
            b.explorerScope.setSelection(q.scope.ordinal)
            b.explorerNova.setSelection(q.nova ?: 0)
            b.explorerIndia.isChecked = q.indiaOnly
        }
        b.explorerFiltersToggle.setOnClickListener {
            val show = b.explorerFilters.visibility != View.VISIBLE
            b.explorerFilters.visibility = if (show) View.VISIBLE else View.GONE
            updateFilterLabel()
        }
        b.explorerInfo.setOnClickListener {
            MaterialAlertDialogBuilder(requireContext())
                .setTitle(R.string.refine_explorer_info_title)
                .setMessage(R.string.refine_explorer_info_body)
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
        b.explorerResults.setOnItemClickListener { _, _, position, _ ->
            state.items.getOrNull(position)?.let { openDetail(it) }
        }
        render()
        if (restore) b.explorerResults.setSelectionFromTop(listPosition, listTop)
    }

    private fun allowedOrigin(): String? {
        val c = context ?: return null
        return ScopeEndpoint.current(c).takeIf { ScopeEndpoint.enabled(c) && ExplorerDestination.eligible(it) }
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
        job?.cancel(); job = null; state.reset(); submitted = null; message = R.string.explorer_prompt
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
        if (submitted != null && query() != submitted) { clear(); render() }
        else if (submitted == null && message != R.string.explorer_prompt) { message = R.string.explorer_prompt; render() }
        else updateFilterLabel()
    }

    private fun search(more: Boolean) {
        val b = binding ?: return
        if (state.active != null) return
        val current = allowedOrigin()
        if (current != origin) { clear(); origin = current }
        if (current == null) { render(); return }
        val q = query()
        if (q == null) { clear(); message = R.string.explorer_invalid; render(); return }
        val ticket = if (more) state.more(current, q) ?: return else state.start(current, q)
        submitted = q; message = R.string.explorer_loading
        val keyboard = requireContext().getSystemService(android.content.Context.INPUT_METHOD_SERVICE) as? android.view.inputmethod.InputMethodManager
        keyboard?.hideSoftInputFromWindow(b.explorerQuery.windowToken, 0)
        b.explorerQuery.clearFocus()
        if (!more) b.explorerFilters.visibility = View.GONE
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

    private fun render() {
        val b = binding ?: return
        val busy = state.active != null
        b.explorerSearch.isEnabled = origin != null && !busy
        b.explorerField.isEnabled = !busy
        b.explorerQuery.isEnabled = !busy; b.explorerScope.isEnabled = !busy
        b.explorerFiltersToggle.isEnabled = !busy
        updateFilterLabel()
        b.explorerNova.isEnabled = !busy; b.explorerIndia.isEnabled = !busy
        b.explorerProgress.visibility = if (busy) View.VISIBLE else View.GONE
        b.explorerMore.visibility = if (state.cursor != null) View.VISIBLE else View.GONE
        b.explorerMore.isEnabled = origin != null && state.canLoadMore && !busy
        b.explorerStatus.text = when {
            origin == null -> getString(R.string.explorer_private_backend)
            busy -> getString(R.string.explorer_loading)
            message != R.string.explorer_prompt -> getString(message)
            state.reachedLocalCap -> getString(R.string.explorer_cap)
            state.hasLoaded && state.items.isEmpty() -> getString(R.string.explorer_empty)
            state.hasLoaded && state.cursor == null -> getString(R.string.refine_results_end, state.items.size)
            state.hasLoaded -> getString(R.string.explorer_loaded, state.items.size)
            else -> getString(R.string.explorer_prompt)
        }
        val empty = !busy && state.items.isEmpty()
        b.explorerEmptyMessage.text = b.explorerStatus.text
        b.explorerEmptyState.visibility = if (empty) View.VISIBLE else View.GONE
        b.explorerStatus.visibility = if (empty) View.GONE else View.VISIBLE
        b.explorerResults.visibility = if (state.items.isEmpty()) View.GONE else View.VISIBLE
        rows?.notifyDataSetChanged()
    }

    private fun title(item: ExplorerItem) = item.productName?.takeIf { it.isNotBlank() } ?: getString(R.string.explorer_unknown_name)
    private fun brand(item: ExplorerItem) = item.brands?.takeIf { it.isNotBlank() } ?: getString(R.string.explorer_unknown_brand)
    private fun metadata(item: ExplorerItem): String = listOfNotNull(
        item.recordedNova?.let { getString(R.string.explorer_nova_value, it) } ?: getString(R.string.explorer_unknown_nova),
        if (item.indiaTagged == true) getString(R.string.explorer_india) else null,
        if (item.barcodeConflict) getString(R.string.explorer_conflict) else null
    ).joinToString(" · ")

    private fun openDetail(item: ExplorerItem) {
        val b = binding ?: return
        if (state.active != null) return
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
        override fun getCount() = state.items.size
        override fun getItem(position: Int) = state.items[position]
        override fun getItemId(position: Int) = getItem(position).recordId
        override fun hasStableIds() = true
        override fun getView(position: Int, convertView: View?, parent: ViewGroup): View {
            val v = convertView ?: LayoutInflater.from(parent.context).inflate(R.layout.view_explorer_result, parent, false)
            val item = getItem(position)
            v.findViewById<TextView>(R.id.explorerItemName).text = title(item)
            v.findViewById<TextView>(R.id.explorerItemBrand).text = brand(item)
            v.findViewById<TextView>(R.id.explorerItemMeta).text = metadata(item)
            return v
        }
    }

    override fun onDestroyView() {
        if (returningFromDetail) {
            job?.cancel(); job = null
        } else clear()
        binding?.explorerResults?.adapter = null; rows = null; binding = null
        super.onDestroyView()
    }
}
