package com.example.foodfact.ui

import android.content.pm.PackageManager
import android.os.Build
import android.view.View
import androidx.core.content.ContextCompat
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import com.example.foodfact.R
import com.example.foodfact.databinding.FragmentSettingsBinding
import com.example.foodfact.network.CatalogueApi
import com.example.foodfact.network.ScopeEndpoint
import com.example.foodfact.network.ScopeOrigin
import kotlinx.coroutines.launch

/** All network requests here are explicit health checks; no barcode or ingredient submission. */
internal object ScopeConnectionSettings {
    fun bind(fragment: Fragment, binding: FragmentSettingsBinding) {
        val context = fragment.requireContext().applicationContext
        if (!ScopeEndpoint.enabled(context)) {
            binding.scopeRemoteControls.visibility = View.GONE
            return
        }
        binding.scopeRemoteControls.visibility = View.VISIBLE
        fun showCurrent() {
            val base = ScopeEndpoint.current(context)
            binding.scopeActiveOrigin.text = fragment.getString(R.string.scope_active_origin, base)
            binding.scopeRemoteAddress.setText(if (base == ScopeOrigin.EMULATOR) "" else base)
        }
        fun busy(value: Boolean) {
            binding.scopeRemoteAddress.isEnabled = !value
            binding.scopeSaveRemote.isEnabled = !value
            binding.scopeUseEmulator.isEnabled = !value
            binding.scopeTestConnection.isEnabled = !value
        }
        showCurrent()
        binding.scopeConnectionStatus.setText(R.string.scope_connection_not_tested)
        binding.scopeSaveRemote.setOnClickListener {
            val base = ScopeOrigin.remote(binding.scopeRemoteAddress.text?.toString().orEmpty())
            if (base == null) {
                binding.scopeRemoteAddress.error = fragment.getString(R.string.scope_invalid_origin)
            } else if (ScopeEndpoint.select(context, base)) {
                binding.scopeRemoteAddress.error = null
                showCurrent()
                MobilePilotSettings.serverChanged(fragment, binding)
                binding.scopeConnectionStatus.setText(R.string.scope_connection_not_tested)
            } else binding.scopeConnectionStatus.setText(R.string.scope_connection_save_failed)
        }
        binding.scopeUseEmulator.setOnClickListener {
            if (ScopeEndpoint.select(context, ScopeOrigin.EMULATOR)) {
                binding.scopeRemoteAddress.error = null
                showCurrent()
                MobilePilotSettings.serverChanged(fragment, binding)
                binding.scopeConnectionStatus.setText(R.string.scope_connection_not_tested)
            } else binding.scopeConnectionStatus.setText(R.string.scope_connection_save_failed)
        }
        binding.scopeTestConnection.setOnClickListener {
            val base = ScopeEndpoint.current(context)
            if (base == ScopeOrigin.EMULATOR && Build.VERSION.SDK_INT >= 37 &&
                ContextCompat.checkSelfPermission(context, CatalogueApi.LOCAL_PERMISSION) != PackageManager.PERMISSION_GRANTED) {
                binding.scopeConnectionStatus.setText(R.string.scope_connection_local_permission)
                return@setOnClickListener
            }
            busy(true)
            binding.scopeConnectionStatus.setText(R.string.scope_connection_testing)
            fragment.viewLifecycleOwner.lifecycleScope.launch {
                try {
                    val result = ScopeEndpoint.health(base)
                    binding.scopeConnectionStatus.setText(when (result) {
                        ScopeEndpoint.Health.READY -> R.string.scope_connection_ready
                        ScopeEndpoint.Health.UNAVAILABLE -> R.string.scope_connection_database
                        ScopeEndpoint.Health.TIMEOUT -> R.string.scope_connection_timeout
                        ScopeEndpoint.Health.CONNECTION -> R.string.scope_connection_failed
                        ScopeEndpoint.Health.UNEXPECTED -> R.string.scope_connection_unexpected
                    })
                } finally { busy(false) }
            }
        }
    }
}
