package com.example.foodfact.ui

import android.content.pm.ApplicationInfo
import android.view.View
import android.widget.TextView
import android.widget.Button
import android.widget.ProgressBar
import androidx.fragment.app.Fragment
import androidx.lifecycle.DefaultLifecycleObserver
import androidx.lifecycle.LifecycleOwner
import androidx.lifecycle.lifecycleScope
import com.example.foodfact.R
import com.example.foodfact.network.FixtureInsightsApi
import com.example.foodfact.network.FixtureInsightsState
import com.example.foodfact.network.FixtureInsightsDestination
import com.example.foodfact.network.ScopeEndpoint
import com.example.foodfact.network.ScopeOrigin
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** Separate debug fixture card; device-local statistics are not modified or transmitted. */
internal object FixtureInsightsCard {
    fun bind(fragment: Fragment, root: View) {
        val context = fragment.requireContext().applicationContext
        val card = root.findViewById<View>(R.id.fixtureInsightsCard) ?: return
        if ((context.applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE) == 0) return
        card.visibility = View.VISIBLE
        val status = card.findViewById<TextView>(R.id.fixtureInsightsStatus)
        val refresh = card.findViewById<Button>(R.id.fixtureInsightsRefresh)
        val data = card.findViewById<View>(R.id.fixtureInsightsData)
        fun text(id: Int, value: String) { card.findViewById<TextView>(id).text = value }
        fun origin(): String? {
            if (!ScopeEndpoint.enabled(context)) return null
            val base = ScopeEndpoint.current(context)
            return base.takeIf { ScopeOrigin.remote(it) == it && FixtureInsightsDestination.allowed(it) }
        }
        val state = FixtureInsightsState()
        var job: Job? = null
        val owner = fragment.viewLifecycleOwner
        val valueIds = listOf(R.id.fixtureInsightsRequests, R.id.fixtureInsightsLookup, R.id.fixtureInsightsCompletion,
                R.id.fixtureInsightsOcr, R.id.fixtureInputBarcodeValue, R.id.fixtureInputManualValue,
                R.id.fixtureInputOcrValue, R.id.fixtureRecorded1Value, R.id.fixtureRecorded2Value,
                R.id.fixtureRecorded3Value, R.id.fixtureRecorded4Value, R.id.fixtureRecordedUnknownValue,
                R.id.fixturePredicted1Value, R.id.fixturePredicted2Value, R.id.fixturePredicted3Value,
                R.id.fixturePredicted4Value)
        val barIds = listOf(R.id.fixtureInputBarcodeBar, R.id.fixtureInputManualBar, R.id.fixtureInputOcrBar,
                R.id.fixtureRecorded1Bar, R.id.fixtureRecorded2Bar, R.id.fixtureRecorded3Bar,
                R.id.fixtureRecorded4Bar, R.id.fixtureRecordedUnknownBar, R.id.fixturePredicted1Bar,
                R.id.fixturePredicted2Bar, R.id.fixturePredicted3Bar, R.id.fixturePredicted4Bar)
        fun render() {
            data.visibility = View.VISIBLE
            val m = state.snapshot
            if (m == null) {
                valueIds.forEach { text(it, context.getString(R.string.fixture_ui_placeholder)) }
                barIds.forEach { id ->
                    card.findViewById<ProgressBar>(id).apply {
                        progress = 0
                        visibility = View.INVISIBLE
                    }
                }
            } else {
                barIds.forEach { card.findViewById<ProgressBar>(it).visibility = View.VISIBLE }
                fun percent(n: Double?): String = n?.let { String.format(java.util.Locale.getDefault(), "%.1f%%", it) } ?: context.getString(R.string.fixture_insights_na)
                text(R.id.fixtureInsightsRequests, m.requests.toString())
                text(R.id.fixtureInsightsLookup, percent(m.lookupRate))
                text(R.id.fixtureInsightsCompletion, percent(m.completionRate))
                text(R.id.fixtureInsightsOcr, m.ocr.toString())
                fun countRow(valueId: Int, barId: Int, count: Int, total: Int) {
                    text(valueId, count.toString())
                    card.findViewById<ProgressBar>(barId).progress =
                        if (total == 0) 0 else (count * 10000L / total).toInt()
                }
                countRow(R.id.fixtureInputBarcodeValue, R.id.fixtureInputBarcodeBar, m.lookups, m.requests)
                countRow(R.id.fixtureInputManualValue, R.id.fixtureInputManualBar, m.manual, m.requests)
                countRow(R.id.fixtureInputOcrValue, R.id.fixtureInputOcrBar, m.ocr, m.requests)
                val recordedValues = listOf(R.id.fixtureRecorded1Value, R.id.fixtureRecorded2Value,
                    R.id.fixtureRecorded3Value, R.id.fixtureRecorded4Value, R.id.fixtureRecordedUnknownValue)
                val recordedBars = listOf(R.id.fixtureRecorded1Bar, R.id.fixtureRecorded2Bar,
                    R.id.fixtureRecorded3Bar, R.id.fixtureRecorded4Bar, R.id.fixtureRecordedUnknownBar)
                (m.recorded + m.unknown).forEachIndexed { index, count ->
                    countRow(recordedValues[index], recordedBars[index], count, m.found)
                }
                val predictedValues = listOf(R.id.fixturePredicted1Value, R.id.fixturePredicted2Value,
                    R.id.fixturePredicted3Value, R.id.fixturePredicted4Value)
                val predictedBars = listOf(R.id.fixturePredicted1Bar, R.id.fixturePredicted2Bar,
                    R.id.fixturePredicted3Bar, R.id.fixturePredicted4Bar)
                m.predictedGroups.forEachIndexed { index, count ->
                    countRow(predictedValues[index], predictedBars[index], count, m.predicted)
                }
            }
            status.text = when (state.phase) {
                FixtureInsightsState.Phase.IDLE -> context.getString(R.string.fixture_insights_ready)
                FixtureInsightsState.Phase.PRIVATE -> context.getString(R.string.fixture_insights_private)
                FixtureInsightsState.Phase.LOADING -> if (m == null) context.getString(R.string.fixture_insights_loading)
                    else context.getString(R.string.fixture_ui_refreshing_revision, m.revision)
                FixtureInsightsState.Phase.READY -> context.getString(R.string.fixture_insights_revision, requireNotNull(m).revision)
                FixtureInsightsState.Phase.UNAVAILABLE -> context.getString(R.string.fixture_insights_unavailable)
                FixtureInsightsState.Phase.STALE -> context.getString(R.string.fixture_ui_stale_revision, requireNotNull(m).revision)
            }
            refresh.isEnabled = state.phase != FixtureInsightsState.Phase.LOADING
        }
        fun load() {
            val base = origin()
            job?.cancel()
            val ticket = state.begin(base)
            render()
            if (base == null) return
            job = owner.lifecycleScope.launch {
                val result = try {
                    withContext(Dispatchers.IO) { FixtureInsightsApi.fetch(base) }
                } catch (e: CancellationException) { throw e }
                catch (_: Exception) { null }
                if (origin() != base) {
                    if (state.finish(ticket, base, null)) {
                        state.begin(null)
                        render()
                    }
                } else if (state.finish(ticket, base, result)) render()
            }
        }
        refresh.setOnClickListener { load() }
        render()
        // One automatic request per view/origin; no polling. Manual refresh remains available.
        owner.lifecycle.addObserver(object : DefaultLifecycleObserver {
            override fun onResume(owner: LifecycleOwner) {
                if (state.shouldLoad(origin())) load()
            }
        })
    }
}
