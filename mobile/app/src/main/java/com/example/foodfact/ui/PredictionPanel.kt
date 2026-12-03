package com.example.foodfact.ui

import android.content.pm.ApplicationInfo
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.content.ContextCompat
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import com.example.foodfact.R
import com.example.foodfact.data.SavedAnalysis
import com.example.foodfact.databinding.FragmentOcrBinding
import com.example.foodfact.network.CatalogueApi
import com.example.foodfact.network.ScopeEndpoint
import com.example.foodfact.network.ScopeOrigin
import com.example.foodfact.network.PredictionApi
import com.example.foodfact.util.setVisible
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch

/** View-scoped inference; edits revoke confirmation and invalidate in-flight results. */
internal class PredictionPanel(
    private val fragment: Fragment,
    private val binding: FragmentOcrBinding,
    private val vm: OcrViewModel,
    private val requestPermission: () -> Unit
) {
    private val enabled = (fragment.requireContext().applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE) != 0
    private var job: Job? = null
    private var fresh: SavedAnalysis? = null
    private var generation = 0L
    private var awaitingPermission = false
    private val liveCard = PredictionResultCard(binding.scopeLivePrediction)
    private val savedCard = PredictionResultCard(binding.scopeSavedPrediction)
    init {
        binding.predictionPanel.setVisible(enabled)
        binding.checkPredictionReview.isChecked = false
        binding.checkPredictionReview.setOnCheckedChangeListener { _, checked ->
            if (!checked) clearResult() else refresh()
        }
        binding.btnPredictNova.setOnClickListener { submit() }
        refresh()
    }
    fun invalidate() {
        binding.checkPredictionReview.isChecked = false
        clearResult()
    }
    private fun clearResult() {
        fresh = null
        generation++
        job?.cancel()
        job = null
        binding.tvPredictionResult.setText(R.string.prediction_idle)
        refresh()
    }
    fun refresh() {
        val ready = enabled && vm.ready.value && vm.status.value != OcrStatus.Reading
        binding.checkPredictionReview.isEnabled = ready
        binding.btnPredictNova.isEnabled = ready && binding.checkPredictionReview.isChecked &&
            binding.editReviewed.text?.isNotBlank() == true && job?.isActive != true && !awaitingPermission
        val text = binding.editReviewed.text?.toString()?.trim().orEmpty()
        val stored = vm.savedNote.value?.let(SavedAnalysis::from)
        val matching = stored?.takeIf { it.matches(text, vm.predictionSource()) &&
            vm.savedNote.value?.originalText == vm.originalText.value }
        val candidate = fresh?.takeIf { it.matches(text, vm.predictionSource()) && binding.checkPredictionReview.isChecked }
        // Keep the status TextView for idle, loading and errors; never show stale live scores.
        binding.tvPredictionResult.setVisible(candidate == null &&
            binding.tvPredictionResult.text.toString() != fragment.getString(R.string.prediction_idle))
        binding.tvSavedAnalysis.setVisible(false)
        binding.tvSavedAnalysis.text = ""
        val alreadySaved = candidate != null && candidate == matching
        liveCard.show(candidate, if (alreadySaved) R.string.scope_prediction_saved else R.string.scope_prediction_live)
        savedCard.show(matching?.takeUnless { alreadySaved }, R.string.scope_prediction_saved)
        binding.btnSaveNote.setText(when {
            candidate != null -> R.string.analysis_save
            matching != null -> R.string.analysis_keep
            else -> R.string.analysis_save_text
        })
        binding.btnSaveNote.isEnabled = vm.ready.value && vm.status.value != OcrStatus.Reading &&
            !vm.saving.value && text.isNotBlank() && job?.isActive != true
    }
    fun save() {
        val text = binding.editReviewed.text?.toString()?.trim().orEmpty()
        val candidate = fresh?.takeIf { it.matches(text, vm.predictionSource()) && binding.checkPredictionReview.isChecked }
        vm.save(candidate)
    }
    fun permissionResult(granted: Boolean) {
        if (!awaitingPermission) return
        awaitingPermission = false
        binding.tvPredictionResult.setText(if (granted) R.string.prediction_permission_allowed else R.string.prediction_permission_denied)
        refresh()
    }
    private fun submit() {
        if (!enabled || !vm.ready.value || vm.status.value == OcrStatus.Reading ||
            !binding.checkPredictionReview.isChecked || job?.isActive == true || awaitingPermission) return
        val text = binding.editReviewed.text?.toString()?.trim().orEmpty()
        fresh = null
        if (text.isBlank() || text.length > 4000) {
            binding.tvPredictionResult.setText(R.string.prediction_invalid)
            refresh()
            return
        }
        val context = fragment.requireContext()
        val base = ScopeEndpoint.current(context)
        if (base == ScopeOrigin.EMULATOR && Build.VERSION.SDK_INT >= 37 && ContextCompat.checkSelfPermission(context,
                CatalogueApi.LOCAL_PERMISSION) != PackageManager.PERMISSION_GRANTED) {
            awaitingPermission = true
            binding.tvPredictionResult.setText(R.string.prediction_permission_prompt)
            refresh()
            requestPermission()
            return
        }
        // Conservatively treat text derived from any existing OCR capture as OCR even if edited.
        val source = vm.predictionSource()
        val ticket = ++generation
        binding.tvPredictionResult.setText(R.string.prediction_loading)
        binding.btnPredictNova.isEnabled = false
        job = fragment.viewLifecycleOwner.lifecycleScope.launch {
            try {
                val result = PredictionApi.predict(text, source, source == "ocr", base)
                if (ticket == generation && text == binding.editReviewed.text?.toString()?.trim() &&
                    binding.checkPredictionReview.isChecked) {
                    fresh = (result as? PredictionApi.Result.Predicted)?.let {
                        SavedAnalysis(text, source, it.nova, it.confidence, it.scores.toList(), System.currentTimeMillis())
                    }
                    render(result)
                }
            } finally {
                if (ticket == generation) { job = null; refresh() }
            }
        }
        refresh()
    }
    private fun render(result: PredictionApi.Result) {
        when (result) {
            is PredictionApi.Result.Predicted -> binding.tvPredictionResult.text = fragment.getString(
                R.string.prediction_success, result.nova, result.confidence,
                result.scores[0], result.scores[1], result.scores[2], result.scores[3])
            is PredictionApi.Result.Problem -> binding.tvPredictionResult.setText(when (result) {
                PredictionApi.Result.Problem.INVALID -> R.string.prediction_invalid
                PredictionApi.Result.Problem.REVIEW -> R.string.prediction_review
                PredictionApi.Result.Problem.REQUEST -> R.string.prediction_request
                PredictionApi.Result.Problem.MODEL -> R.string.prediction_model
                PredictionApi.Result.Problem.TIMEOUT -> R.string.prediction_timeout
                PredictionApi.Result.Problem.CONNECTION -> R.string.prediction_connection
                PredictionApi.Result.Problem.UNEXPECTED -> R.string.prediction_unexpected
            })
        }
    }
    fun dispose() {
        generation++
        job?.cancel()
        job = null
        awaitingPermission = false
        binding.btnPredictNova.setOnClickListener(null)
        binding.checkPredictionReview.setOnCheckedChangeListener(null)
    }
}
