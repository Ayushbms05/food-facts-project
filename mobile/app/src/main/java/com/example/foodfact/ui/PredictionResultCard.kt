package com.example.foodfact.ui

import android.view.LayoutInflater
import android.view.View
import android.widget.FrameLayout
import com.example.foodfact.R
import com.example.foodfact.data.SavedAnalysis
import com.example.foodfact.databinding.ViewScopePredictionCardBinding
import kotlin.math.roundToInt

/** Presentation only. Both fresh and stored validated snapshots use this same view. */
internal class PredictionResultCard(private val host: FrameLayout) {
    private val card = ViewScopePredictionCardBinding.inflate(LayoutInflater.from(host.context), host, true)
    fun show(analysis: SavedAnalysis?, heading: Int) {
        if (analysis == null) {
            host.visibility = View.GONE
            return
        }
        val context = host.context
        card.scopePredictionHeading.setText(heading)
        card.scopePredictionNova.text = context.getString(R.string.scope_prediction_group, analysis.nova)
        card.scopePredictionMeaning.setText(when (analysis.nova) {
            1 -> R.string.scope_nova_meaning_1
            2 -> R.string.scope_nova_meaning_2
            3 -> R.string.scope_nova_meaning_3
            else -> R.string.scope_nova_meaning_4
        })
        card.scopePredictionConfidence.text = context.getString(R.string.scope_prediction_percent, analysis.confidence)
        val labels = listOf(card.scopeScoreOne, card.scopeScoreTwo, card.scopeScoreThree, card.scopeScoreFour)
        val bars = listOf(card.scopeBarOne, card.scopeBarTwo, card.scopeBarThree, card.scopeBarFour)
        analysis.scores.forEachIndexed { index, score ->
            labels[index].text = context.getString(R.string.scope_prediction_score, index + 1, score)
            bars[index].progress = (score * 100).roundToInt().coerceIn(0, 10000)
        }
        host.visibility = View.VISIBLE
    }
}
