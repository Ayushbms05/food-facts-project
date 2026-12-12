package com.example.foodfact.network

import org.json.JSONObject
import org.json.JSONTokener
import org.json.JSONException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.net.Proxy
import java.net.SocketTimeoutException
import java.net.URL
import javax.net.ssl.HttpsURLConnection

/** Explicit read only, private HTTPS, no pilot headers, redirects, cache, logs or retries. */
internal object ExplorerBrowseApi {
    sealed interface Result<out T> {
        data class Found<T>(val value: T): Result<T>
        enum class Problem: Result<Nothing> { INVALID, NOT_FOUND, DISABLED, TIMEOUT, DATABASE, CONNECTION, UNEXPECTED }
    }
    private val categoryKeys = setOf("namespace", "category_hash", "category_value", "snapshot_product_count")
    private fun exact(o: JSONObject, keys: Set<String>) { require(o.keys().asSequence().toSet() == keys) }
    private fun integer(v: Any): Long { require(v is Int || v is Long); return (v as Number).toLong() }
    private fun string(v: Any): String = v as? String ?: throw IllegalArgumentException()
    private fun bool(v: Any): Boolean = v as? Boolean ?: throw IllegalArgumentException()
    private fun nullableText(o: JSONObject,k: String) = o.get(k).let { if (it === JSONObject.NULL) null else string(it) }
    private fun root(text: String): JSONObject {
        val tok = JSONTokener(text)
        val o = tok.nextValue() as? JSONObject ?: throw IllegalArgumentException()
        require(tok.nextClean() == '\u0000')
        return o
    }
    private fun envelope(o: JSONObject, keys: Set<String>) {
        exact(o, keys + setOf("status", "schema_version", "count_basis"))
        require(o.get("status") == "ok" && integer(o.get("schema_version")) == 1L && o.get("count_basis") == BROWSE_COUNT_BASIS)
    }
    private fun category(o: JSONObject): BrowseCategory {
        val ns = BrowseNamespace.entries.firstOrNull { it.wire == string(o.get("namespace")) } ?: throw IllegalArgumentException()
        return BrowseCategory(ns, string(o.get("category_hash")), string(o.get("category_value")), integer(o.get("snapshot_product_count")))
    }
    internal fun decodeShortcuts(text: String): List<BrowseShortcut> {
        val o = root(text); envelope(o, setOf("items"))
        val a = o.getJSONArray("items"); require(a.length() == 8)
        return verifyBrowseShortcuts((0 until a.length()).map { i ->
            val row = a.getJSONObject(i); exact(row, categoryKeys + setOf("display_order", "display_name"))
            val order = integer(row.get("display_order")); require(order in 1L..8L)
            BrowseShortcut(order.toInt(), string(row.get("display_name")), category(row))
        })
    }
    internal fun decodeProducts(text: String, request: BrowseRequest): BrowsePage {
        val o = root(text); envelope(o, setOf("category", "items", "has_more", "next_after_id"))
        val c = o.getJSONObject("category"); exact(c, categoryKeys)
        val a = o.getJSONArray("items"); require(a.length() <= request.limit)
        val rows = (0 until a.length()).map { i ->
            val row = a.getJSONObject(i)
            exact(row, setOf("record_id","gtin14","product_name","brands","recorded_nova","india_tagged","barcode_conflict"))
            val n = row.get("recorded_nova").let { if (it === JSONObject.NULL) null else integer(it).also { x -> require(x in 1L..4L) }.toInt() }
            val india = row.get("india_tagged").let { if (it === JSONObject.NULL) null else bool(it) }
            ExplorerItem(integer(row.get("record_id")), string(row.get("gtin14")), browseSummary(nullableText(row,"product_name")),
                browseSummary(nullableText(row,"brands")), n, india, bool(row.get("barcode_conflict")))
        }
        val next = o.get("next_after_id").let { if (it === JSONObject.NULL) null else integer(it) }
        return BrowsePage(category(c), rows, bool(o.get("has_more")), next).verify(request)
    }
    internal fun problem(code: Int, status: String?): Result.Problem = when (code) {
        400,422 -> Result.Problem.INVALID
        404 -> if (status == "category_not_found") Result.Problem.NOT_FOUND else Result.Problem.UNEXPECTED
        503 -> when (status) {
            "category_browse_disabled" -> Result.Problem.DISABLED
            "category_browse_timeout" -> Result.Problem.TIMEOUT
            "database_unavailable" -> Result.Problem.DATABASE
            else -> Result.Problem.UNEXPECTED
        }
        else -> Result.Problem.UNEXPECTED
    }
    suspend fun fetchShortcuts(base: String): Result<List<BrowseShortcut>> {
        if (!BrowseDestination.eligible(base)) return Result.Problem.INVALID
        return fetch(BrowseDestination.categories(base), ::decodeShortcuts)
    }
    suspend fun fetchProducts(base: String, request: BrowseRequest): Result<BrowsePage> {
        if (!BrowseDestination.eligible(base)) return Result.Problem.INVALID
        return fetch(BrowseDestination.products(base,request)) { decodeProducts(it, request) }
    }
    private suspend fun <T> fetch(url: URL, decode: (String)->T): Result<T> = withContext(Dispatchers.IO) {
        var conn: HttpsURLConnection? = null
        try {
            currentCoroutineContext().ensureActive()
            val c = url.openConnection(Proxy.NO_PROXY) as HttpsURLConnection
            conn = c; c.instanceFollowRedirects = false; c.requestMethod = "GET"
            c.connectTimeout = 5000; c.readTimeout = 8000; c.useCaches = false
            c.setRequestProperty("Accept", "application/json")
            val code = c.responseCode
            if (code != 200) {
                if (code == 400 || code == 422) return@withContext Result.Problem.INVALID
                if (code != 404 && code != 503) return@withContext Result.Problem.UNEXPECTED
            }
            require(c.contentType?.substringBefore(';')?.trim()?.equals("application/json",true) == true)
            val cap = if (code == 200) 512 * 1024 else 8192
            val out = ByteArrayOutputStream()
            val stream = if (code == 200) c.inputStream else c.errorStream ?: return@withContext Result.Problem.UNEXPECTED
            stream.use { input ->
                val buffer = ByteArray(4096)
                while (true) {
                    currentCoroutineContext().ensureActive()
                    val n = input.read(buffer); if (n < 0) break
                    require(out.size() + n <= cap); out.write(buffer,0,n)
                }
            }
            val body = Charsets.UTF_8.newDecoder().decode(java.nio.ByteBuffer.wrap(out.toByteArray())).toString()
            currentCoroutineContext().ensureActive()
            if (code == 200) Result.Found(decode(body)) else {
                val error = root(body); exact(error, setOf("status")); problem(code,string(error.get("status")))
            }
        } catch (e: CancellationException) { throw e }
          catch (_: SocketTimeoutException) { Result.Problem.TIMEOUT }
          catch (_: java.nio.charset.CharacterCodingException) { Result.Problem.UNEXPECTED }
          catch (_: IOException) { Result.Problem.CONNECTION }
          catch (_: SecurityException) { Result.Problem.CONNECTION }
          catch (_: JSONException) { Result.Problem.UNEXPECTED }
          catch (_: IllegalArgumentException) { Result.Problem.UNEXPECTED }
        finally { conn?.disconnect() }
    }
}
