package com.example.foodfact.ui

import android.content.pm.ApplicationInfo
import android.view.View
import androidx.fragment.app.Fragment
import com.example.foodfact.R
import com.example.foodfact.databinding.FragmentSettingsBinding
import com.example.foodfact.network.MobilePilot
import com.example.foodfact.network.ScopeEndpoint
import com.example.foodfact.network.ScopeOrigin

/** Restricted, optional adult research pilot. No credential or consent saved to disk. */
internal object MobilePilotSettings {
    private fun allowed(fragment: Fragment): Boolean {
        val context = fragment.requireContext().applicationContext
        return (context.applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE) != 0 &&
            ScopeEndpoint.enabled(context)
    }

    fun refresh(fragment: Fragment, binding: FragmentSettingsBinding) {
        val context = fragment.requireContext().applicationContext
        val session = MobilePilot.session
        val debug = allowed(fragment)
        val base = ScopeEndpoint.current(context)
        val eligible = debug && ScopeOrigin.remote(base) == base && session.eligible(base)
        if (!eligible) session.disable()
        binding.scopePilotCard.visibility = if (debug) View.VISIBLE else View.GONE
        val active = eligible && session.activeFor(base)
        binding.scopePilotStatus.setText(when {
            !eligible -> R.string.scope_pilot_private_only
            active -> R.string.scope_pilot_active
            else -> R.string.scope_pilot_off
        })
        binding.scopePilotConsent.isEnabled = eligible && !active
        binding.scopePilotToken.isEnabled = eligible && !active
        binding.scopePilotEnable.isEnabled = eligible && !active && binding.scopePilotConsent.isChecked
        binding.scopePilotDisable.isEnabled = active
    }

    fun bind(fragment: Fragment, binding: FragmentSettingsBinding) {
        val session = MobilePilot.session
        binding.scopePilotToken.setText("")
        binding.scopePilotConsent.isChecked = false
        binding.scopePilotConsent.setOnCheckedChangeListener { _, _ -> refresh(fragment, binding) }
        binding.scopePilotEnable.setOnClickListener {
            val base = ScopeEndpoint.current(fragment.requireContext().applicationContext)
            val value = binding.scopePilotToken.text?.toString().orEmpty()
            val ok = allowed(fragment) && ScopeOrigin.remote(base) == base &&
                session.enable(base, value, binding.scopePilotConsent.isChecked)
            binding.scopePilotToken.setText("")
            binding.scopePilotConsent.isChecked = false
            refresh(fragment, binding)
            if (!ok) binding.scopePilotStatus.setText(R.string.scope_pilot_invalid)
        }
        binding.scopePilotDisable.setOnClickListener {
            session.disable()
            binding.scopePilotToken.setText("")
            binding.scopePilotConsent.isChecked = false
            refresh(fragment, binding)
        }
        refresh(fragment, binding)
    }

    fun serverChanged(fragment: Fragment, binding: FragmentSettingsBinding) {
        MobilePilot.session.disable()
        binding.scopePilotToken.setText("")
        binding.scopePilotConsent.isChecked = false
        refresh(fragment, binding)
    }
}
