package com.example.foodfact.network

import android.content.Context
import android.content.pm.ApplicationInfo
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.Proxy
import java.net.URL
import java.net.SocketTimeoutException
import java.io.IOException
import org.json.JSONException

internal object ScopeEndpoint {
    fun enabled(context: Context) = (context.applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE) != 0
    private fun prefs(context: Context) = context.getSharedPreferences("scope_endpoint", Context.MODE_PRIVATE)
    fun current(context: Context): String = ScopeOrigin.remote(prefs(context).getString("origin", "").orEmpty()) ?: ScopeOrigin.EMULATOR
    fun select(context: Context, origin: String): Boolean {
        if (!enabled(context)) return false
        val safe = if (origin == ScopeOrigin.EMULATOR) origin else ScopeOrigin.remote(origin) ?: return false
        return prefs(context).edit().putString("origin", safe).commit()
    }
    enum class Health { READY, UNAVAILABLE, TIMEOUT, CONNECTION, UNEXPECTED }
    suspend fun health(base: String): Health = withContext(Dispatchers.IO) {
        if (base != ScopeOrigin.EMULATOR && ScopeOrigin.remote(base) != base) return@withContext Health.UNEXPECTED
        var conn: HttpURLConnection? = null
        try {
            val request = URL("$base/health").openConnection(Proxy.NO_PROXY) as HttpURLConnection
            conn = request
            request.requestMethod = "GET"
            request.connectTimeout = 5000
            request.readTimeout = 10000
            request.instanceFollowRedirects = false
            request.useCaches = false
            request.setRequestProperty("Accept", "application/json")
            val code = request.responseCode
            val stream = if (code == 200) request.inputStream else request.errorStream
            val text = stream?.bufferedReader(Charsets.UTF_8)?.use { reader ->
                val out = StringBuilder()
                val buffer = CharArray(1024)
                while (true) {
                    val n = reader.read(buffer)
                    if (n < 0) break
                    if (out.length + n > 16384) return@withContext Health.UNEXPECTED
                    out.append(buffer, 0, n)
                }
                out.toString()
            } ?: return@withContext Health.UNEXPECTED
            val body = JSONObject(text)
            when {
                code == 200 && body.opt("status") == "ok" && body.opt("database") == "ready" -> Health.READY
                code == 503 && body.opt("status") == "database_unavailable" -> Health.UNAVAILABLE
                else -> Health.UNEXPECTED
            }
        } catch (_: SocketTimeoutException) { Health.TIMEOUT }
        catch (_: IOException) { Health.CONNECTION }
        catch (_: SecurityException) { Health.CONNECTION }
        catch (_: JSONException) { Health.UNEXPECTED }
        finally { conn?.disconnect() }
    }
}
