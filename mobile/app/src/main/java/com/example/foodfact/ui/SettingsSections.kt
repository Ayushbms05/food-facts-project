package com.example.foodfact.ui

import android.view.View
import android.widget.TextView
import com.example.foodfact.R
import com.google.android.material.button.MaterialButton

/** Presentation only. Original Settings listeners and visibility gates remain in place. */
internal object SettingsSections {
    fun bind(root: View) {
        for (index in 0 until 20) {
            val toggle = root.findViewWithTag<TextView>("scope_settings_toggle_$index") ?: break
            val body = root.findViewWithTag<View>("scope_settings_body_$index") ?: error("Missing Settings section body")
            val title = root.findViewWithTag<TextView>("scope_settings_title_$index") ?: error("Missing Settings section title")
            fun render(expanded: Boolean) {
                body.visibility = if (expanded) View.VISIBLE else View.GONE
                val label = if (expanded) R.string.settings_section_hide else R.string.settings_section_show
                if (index == 2) {
                    toggle.setText(label)
                } else {
                    (toggle as MaterialButton).setIconResource(
                        if (expanded) R.drawable.ic_ui_expand_up else R.drawable.ic_ui_expand_down
                    )
                }
                toggle.contentDescription = root.context.getString(
                    if (expanded) R.string.settings_section_hide_description else R.string.settings_section_show_description,
                    title.text
                )
            }
            render(false)
            toggle.setOnClickListener { render(body.visibility != View.VISIBLE) }
            if (index != 2) {
                title.setOnClickListener { render(body.visibility != View.VISIBLE) }
            }
        }
    }
}
