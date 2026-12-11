package com.example.foodfact.network

import org.json.JSONException
import org.json.JSONObject
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.IOException
import java.net.HttpURLConnection
import java.net.Proxy
import java.net.SocketTimeoutException
import java.net.URL

/** Debug catalogue over emulator or approved HTTPS origin; no database credentials, redirects or automatic retries; optional restricted pilot headers. */
internal object CatalogueApi {
    const val LOCAL_PERMISSION = "android.permission.ACCESS_LOCAL_NETWORK"
    private const val MAX_CHARS = 1_000_000

    data class Product(val name: String?, val brands: String?, val ingredients: String?, val recordedNova: Int?)
    sealed interface Result {
        data class Found(val product: Product) : Result
        enum class Problem : Result {
            INVALID, NOT_FOUND, AMBIGUOUS, DATABASE, INCONSISTENT, TIMEOUT, CONNECTION, UNEXPECTED
        }
    }

    suspend fun lookup(gtin: String, base: String): Result = withContext(Dispatchers.IO) {
        if (gtin.length != 14 || !gtin.all { it in '0'..'9' } || gtin.all { it == '0' }) {
            Result.Problem.INVALID
        } else request(gtin, base)
    }

    private fun request(gtin: String, base: String): Result {
        var connection: HttpURLConnection? = null
        return try {
            val conn = URL("$base/products/$gtin").openConnection(Proxy.NO_PROXY) as HttpURLConnection
            connection = conn
            conn.requestMethod = "GET"
            conn.connectTimeout = 5000
            conn.readTimeout = 10000
            conn.instanceFollowRedirects = false
            conn.useCaches = false
            conn.setRequestProperty("Accept", "application/json")
            MobilePilot.session.applyTo(conn, base)
            val code = conn.responseCode
            val stream = if (code == 200) conn.inputStream else conn.errorStream
            val text = stream?.bufferedReader(Charsets.UTF_8)?.use { reader ->
                val buffer = CharArray(4096)
                val out = StringBuilder()
                while (true) {
                    val n = reader.read(buffer)
                    if (n < 0) break
                    if (out.length + n > MAX_CHARS) return Result.Problem.UNEXPECTED
                    out.append(buffer, 0, n)
                }
                out.toString()
            } ?: return Result.Problem.UNEXPECTED
            parse(code, JSONObject(text), gtin)
        } catch (_: SocketTimeoutException) {
            Result.Problem.TIMEOUT
        } catch (_: IOException) {
            Result.Problem.CONNECTION
        } catch (_: SecurityException) {
            Result.Problem.CONNECTION
        } catch (_: JSONException) {
            Result.Problem.UNEXPECTED
        } finally {
            connection?.disconnect()
        }
    }

    // Validate status/code together. An unavailable backend must never become a missing product.
    internal fun parse(code: Int, body: JSONObject, gtin: String): Result {
        val status = body.opt("status") as? String ?: return Result.Problem.UNEXPECTED
        if (code != 200) {
            if (!body.isNull("product")) return Result.Problem.UNEXPECTED
            return when (code to status) {
                400 to "invalid_barcode" -> Result.Problem.INVALID
                404 to "not_found" -> Result.Problem.NOT_FOUND
                409 to "ambiguous" -> Result.Problem.AMBIGUOUS
                503 to "database_unavailable" -> Result.Problem.DATABASE
                500 to "catalogue_inconsistent" -> Result.Problem.INCONSISTENT
                else -> Result.Problem.UNEXPECTED
            }
        }
        if (status != "found" || body.opt("gtin14") != gtin ||
            (body.opt("matching_rows") as? Number)?.toDouble() != 1.0) return Result.Problem.UNEXPECTED
        val p = body.optJSONObject("product") ?: return Result.Problem.UNEXPECTED
        if (p.has("gtin14") && p.opt("gtin14") != gtin) return Result.Problem.UNEXPECTED
        if (!p.has("recorded_nova")) return Result.Problem.UNEXPECTED
        val nova = if (p.isNull("recorded_nova")) null else {
            val n = (p.opt("recorded_nova") as? Number)?.toDouble() ?: return Result.Problem.UNEXPECTED
            if (n !in listOf(1.0, 2.0, 3.0, 4.0)) return Result.Problem.UNEXPECTED
            n.toInt()
        }
        fun text(key: String) = (p.opt(key) as? String)?.trim()?.takeIf { it.isNotEmpty() }
        return Result.Found(Product(text("product_name"), text("brands"),
            text("ingredients_en") ?: text("ingredients_raw"), nova))
    }
}
