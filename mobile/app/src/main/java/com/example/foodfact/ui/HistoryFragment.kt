package com.example.foodfact.ui

import android.os.Bundle
import android.view.View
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

    private lateinit var adapter: RecordAdapter

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        _binding = FragmentHistoryBinding.bind(view)
        val nav = findNavController()

        adapter = RecordAdapter(
            onOpen = { id ->
                if (viewModel.showNotes.value) nav.navigate(R.id.ocrFragment, stringArgs("noteId" to id))
                else nav.navigate(R.id.scanDetailFragment, stringArgs("scanId" to id))
            },
            onDelete = { id ->
                if (viewModel.showNotes.value) {
                    confirmDialog(R.string.delete_note_title, R.string.delete_note_message, R.string.delete) { viewModel.deleteNote(id) }
                } else {
                    confirmDialog(R.string.delete_scan_title, R.string.delete_scan_message, R.string.delete) { viewModel.deleteScan(id) }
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

        val state: LoadState<List<RecordRow>> = if (showNotes) {
            when (val s = viewModel.notes.value) {
                is LoadState.Loaded -> LoadState.Loaded(s.data.map { note ->
                    RecordRow(
                        id = note.id,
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
                    RecordRow(
                        id = scan.id,
                        title = scan.gtin14,
                        subtitle = getString(R.string.scan_row_subtitle, scan.originalBarcode, getString(entryMethodLabel(scan.entryMethod))),
                        caption = formatDateTime(scan.scannedAt)
                    )
                })
                is LoadState.Failed -> s
                LoadState.Loading -> LoadState.Loading
            }
        }

        binding.progress.setVisible(state is LoadState.Loading)
        when (state) {
            is LoadState.Loaded -> {
                adapter.submitList(state.data)
                binding.tvMessage.setVisible(state.data.isEmpty())
                binding.tvMessage.text = getString(if (showNotes) R.string.history_empty_notes else R.string.history_empty_scans)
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
