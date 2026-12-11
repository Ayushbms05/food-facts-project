package com.example.foodfact.ui

import android.view.View
import com.example.foodfact.R
import com.google.android.material.button.MaterialButton

/** Presentation only: chart expansion does not trigger any requests or change metrics. */
internal object CompactInsightsSections {
    fun bind(root: View) {
        for (index in 0..3) {
            val toggle = requireNotNull(root.findViewWithTag<MaterialButton>("compact_insight_toggle_$index"))
            val body = requireNotNull(root.findViewWithTag<View>("compact_insight_body_$index"))
            fun render(expanded: Boolean) {
                body.visibility = if (expanded) View.VISIBLE else View.GONE
                toggle.setIconResource(if (expanded) R.drawable.ic_ui_expand_up else R.drawable.ic_ui_expand_down)
                toggle.contentDescription = root.context.getString(
                    if (expanded) R.string.settings_section_hide_description else R.string.settings_section_show_description,
                    toggle.text
                )
            }
            render(false)
            toggle.setOnClickListener { render(body.visibility != View.VISIBLE) }
        }
    }
}
