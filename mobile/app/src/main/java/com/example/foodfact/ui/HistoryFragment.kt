package com.example.foodfact.ui

import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.view.LayoutInflater
import androidx.appcompat.widget.PopupMenu
import androidx.recyclerview.widget.DiffUtil
import androidx.recyclerview.widget.ListAdapter
import androidx.recyclerview.widget.RecyclerView
import com.example.foodfact.databinding.ItemHistoryCompactBinding
import androidx.fragment.app.Fragment
import androidx.fragment.app.viewModels
import androidx.navigation.fragment.findNavController
import androidx.recyclerview.widget.LinearLayoutManager
import com.example.foodfact.R
import com.example.foodfact.data.SavedAnalysis
import com.example.foodfact.databinding.FragmentHistoryBinding
import com.example.foodfact.util.LoadState
import com.example.foodfact.util.collectEvents
import com.example.foodfact.util.collectFlow
import com.example.foodfact.util.confirmDialog
import com.example.foodfact.util.entryMethodLabel
import com.example.foodfact.util.formatDateTime
import com.example.foodfact.util.ocrSourceLabel
import com.example.foodfact.util.setVisible
import com.example.foodfact.util.stringArgs

/** History tab: a complete list (not just the latest few) of scans or OCR notes, switched with a toggle. */
class HistoryFragment : Fragment(R.layout.fragment_history) {
    private var _binding: FragmentHistoryBinding? = null
    private val binding get() = _binding!!
    private val viewModel: HistoryViewModel by viewModels()

    private lateinit var adapter: CompactHistoryAdapter

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        _binding = FragmentHistoryBinding.bind(view)
        val nav = findNavController()

        adapter = CompactHistoryAdapter(
            onOpen = { row ->
                if (row.isNote) nav.navigate(R.id.ocrFragment, stringArgs("noteId" to row.id))
                else nav.navigate(R.id.scanDetailFragment, stringArgs("scanId" to row.id))
            },
            onDelete = { row ->
                if (row.isNote) {
                    confirmDialog(R.string.delete_note_title, R.string.delete_note_message, R.string.delete) { viewModel.deleteNote(row.id) }
                } else {
                    confirmDialog(R.string.delete_scan_title, R.string.delete_scan_message, R.string.delete) { viewModel.deleteScan(row.id) }
                }
            }
        )
        binding.list.layoutManager = LinearLayoutManager(requireContext())
        binding.list.adapter = adapter

        binding.toggle.check(if (viewModel.showNotes.value) R.id.btnShowNotes else R.id.btnShowScans)
        binding.toggle.addOnButtonCheckedListener { _, checkedId, isChecked ->
            if (isChecked) viewModel.setShowNotes(checkedId == R.id.btnShowNotes)
        }
        binding.btnNewNote.setOnClickListener { nav.navigate(R.id.ocrFragment) }

        collectFlow(viewModel.showNotes) { render() }
        collectFlow(viewModel.scans) { render() }
        collectFlow(viewModel.notes) { render() }
        collectEvents(viewModel.events)
    }

    /** Fills the RecyclerView with whichever list is selected, handling loading / empty / error. */
    private fun render() {
        val showNotes = viewModel.showNotes.value
        binding.btnNewNote.setVisible(showNotes)

        val state: LoadState<List<CompactHistoryRow>> = if (showNotes) {
            when (val s = viewModel.notes.value) {
                is LoadState.Loaded -> LoadState.Loaded(s.data.map { note ->
                    CompactHistoryRow(
                        id = note.id,
                        isNote = true,
                        title = note.reviewedText.lineSequence().firstOrNull { it.isNotBlank() }?.trim() ?: getString(R.string.note_empty_title),
                        subtitle = SavedAnalysis.from(note)?.let { analysis ->
                            getString(R.string.history_analysis_summary, analysis.nova, analysis.confidence,
                                getString(ocrSourceLabel(note.inputSource)))
                        } ?: getString(R.string.history_text_summary, getString(ocrSourceLabel(note.inputSource))),
                        caption = formatDateTime(note.updatedAt)
                    )
                })
                is LoadState.Failed -> s
                LoadState.Loading -> LoadState.Loading
            }
        } else {
            when (val s = viewModel.scans.value) {
                is LoadState.Loaded -> LoadState.Loaded(s.data.map { scan ->
                    CompactHistoryRow(
                        id = scan.id,
                        isNote = false,
                        title = scan.gtin14,
                        subtitle = getString(R.string.scope_history_scan_meta, getString(entryMethodLabel(scan.entryMethod)), formatDateTime(scan.scannedAt)),
                        caption = if (scan.originalBarcode == scan.gtin14) "" else getString(R.string.scope_history_original, scan.originalBarcode)
                    )
                })
                is LoadState.Failed -> s
                LoadState.Loading -> LoadState.Loading
            }
        }

        binding.progress.setVisible(state is LoadState.Loading)
        binding.tvRecordCount.setVisible(state is LoadState.Loaded)
        when (state) {
            is LoadState.Loaded -> {
                adapter.submitList(state.data)
                binding.tvRecordCount.text = resources.getQuantityString(
                    if (showNotes) R.plurals.scope_library_analyses_count else R.plurals.scope_library_scans_count,
                    state.data.size, state.data.size
                )
                binding.tvMessage.setVisible(state.data.isEmpty())
                binding.tvMessage.text = getString(if (showNotes) R.string.scope_library_empty_analyses else R.string.scope_library_empty_scans)
            }
            is LoadState.Failed -> {
                adapter.submitList(emptyList())
                binding.tvMessage.setVisible(true)
                binding.tvMessage.text = getString(R.string.error_load, state.message)
            }
            LoadState.Loading -> {
                adapter.submitList(emptyList())
                binding.tvMessage.setVisible(false)
            }
        }
    }

    override fun onDestroyView() {
        binding.list.adapter = null      // detach the adapter so it does not keep the old views
        _binding = null
        super.onDestroyView()
    }
}

/** History-only row: keep record type with the ID so delayed list updates cannot target the other tab. */
private data class CompactHistoryRow(
    val id: String,
    val isNote: Boolean,
    val title: String,
    val subtitle: String,
    val caption: String
)

private class CompactHistoryAdapter(
    private val onOpen: (CompactHistoryRow) -> Unit,
    private val onDelete: (CompactHistoryRow) -> Unit
) : ListAdapter<CompactHistoryRow, CompactHistoryAdapter.Holder>(object : DiffUtil.ItemCallback<CompactHistoryRow>() {
    override fun areItemsTheSame(oldItem: CompactHistoryRow, newItem: CompactHistoryRow): Boolean =
        oldItem.id == newItem.id && oldItem.isNote == newItem.isNote
    override fun areContentsTheSame(oldItem: CompactHistoryRow, newItem: CompactHistoryRow): Boolean = oldItem == newItem
}) {
    class Holder(val binding: ItemHistoryCompactBinding) : RecyclerView.ViewHolder(binding.root)

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): Holder =
        Holder(ItemHistoryCompactBinding.inflate(LayoutInflater.from(parent.context), parent, false))

    override fun onBindViewHolder(holder: Holder, position: Int) {
        val row = getItem(position)
        val b = holder.binding
        b.historyIcon.setImageResource(if (row.isNote) R.drawable.ic_scope_analysis else R.drawable.ic_scope_scan)
        b.historyTitle.text = row.title
        b.historySubtitle.text = row.subtitle
        b.historyCaption.text = row.caption
        b.historyCaption.visibility = if (row.caption.isBlank()) View.GONE else View.VISIBLE
        b.historyOpen.setOnClickListener { onOpen(row) }
        b.historyMore.contentDescription = b.root.context.getString(R.string.scope_history_more_for, row.title)
        b.historyMore.setOnClickListener { anchor ->
            PopupMenu(anchor.context, anchor).apply {
                menu.add(R.string.delete)
                setOnMenuItemClickListener { onDelete(row); true }
                show()
            }
        }
    }
}
