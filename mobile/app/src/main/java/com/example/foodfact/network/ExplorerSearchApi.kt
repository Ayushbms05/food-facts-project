package com.example.foodfact.network

import org.json.JSONObject
import org.json.JSONException
import org.json.JSONTokener
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.net.Proxy
import java.net.SocketTimeoutException
import javax.net.ssl.HttpsURLConnection

/** Private, bounded, read-only search. No pilot headers, credentials, logs or automatic retries. */
internal object ExplorerSearchApi {
    sealed interface Result {
        data class Found(val page: ExplorerPage) : Result
        enum class Problem : Result { INVALID, TIMEOUT, DATABASE, CONNECTION, UNEXPECTED }
    }
    private fun keys(o: JSONObject, expected: Set<String>) { require(o.keys().asSequence().toSet() == expected) }
    private fun integer(v: Any): Long { require(v is Int || v is Long); return (v as Number).toLong() }
    private fun nullableText(o: JSONObject, key: String): String? =
        o.get(key).let { if (it === JSONObject.NULL) null else it as? String ?: throw IllegalArgumentException() }
    private fun nullableBoolean(o: JSONObject, key: String): Boolean? =
        o.get(key).let { if (it === JSONObject.NULL) null else it as? Boolean ?: throw IllegalArgumentException() }
    internal fun decode(text: String, request: ExplorerRequest): ExplorerPage {
        val tok = JSONTokener(text)
        val o = tok.nextValue() as? JSONObject ?: throw IllegalArgumentException()
        require(tok.nextClean() == '\u0000')
        keys(o, setOf("status", "items", "has_more", "next_after_id"))
        require(o.get("status") == "ok")
        val array = o.getJSONArray("items")
        require(array.length() <= request.limit)
        val rows = (0 until array.length()).map { i ->
            val row = array.getJSONObject(i)
            keys(row, setOf("record_id", "gtin14", "product_name", "brands", "recorded_nova", "india_tagged", "barcode_conflict"))
            val n = row.get("recorded_nova").let { if (it === JSONObject.NULL) null else integer(it).also { x -> require(x in 1L..4L) }.toInt() }
            ExplorerItem(integer(row.get("record_id")), row.get("gtin14") as? String ?: throw IllegalArgumentException(),
                nullableText(row,"product_name"), nullableText(row,"brands"), n, nullableBoolean(row,"india_tagged"),
                row.get("barcode_conflict") as? Boolean ?: throw IllegalArgumentException())
        }
        val next = o.get("next_after_id").let { if (it === JSONObject.NULL) null else integer(it) }
        return ExplorerPage(rows, o.get("has_more") as? Boolean ?: throw IllegalArgumentException(), next).verify(request)
    }
    suspend fun fetch(base: String, request: ExplorerRequest): Result = withContext(Dispatchers.IO) {
        if (!ExplorerDestination.eligible(base) || ScopeOrigin.remote(base) != base) return@withContext Result.Problem.INVALID
        var conn: HttpsURLConnection? = null
        try {
            val c = ExplorerDestination.url(base, request).openConnection(Proxy.NO_PROXY) as HttpsURLConnection
            conn = c
            c.instanceFollowRedirects = false; c.requestMethod = "GET"
            c.connectTimeout = 5000; c.readTimeout = 8000; c.useCaches = false
            c.setRequestProperty("Accept", "application/json")
            val code = c.responseCode
            if (code != 200) return@withContext when (code) {
                400, 422 -> Result.Problem.INVALID
                503 -> Result.Problem.DATABASE
                else -> Result.Problem.UNEXPECTED
            }
            require(c.contentType?.substringBefore(';')?.trim()?.equals("application/json", true) == true)
            val out = ByteArrayOutputStream()
            c.inputStream.use { input ->
                val buffer = ByteArray(4096)
                while (true) {
                    val n = input.read(buffer)
                    if (n < 0) break
                    require(out.size() + n <= 512 * 1024)
                    out.write(buffer, 0, n)
                }
            }
            Result.Found(decode(Charsets.UTF_8.newDecoder().decode(java.nio.ByteBuffer.wrap(out.toByteArray())).toString(), request))
        } catch (_: SocketTimeoutException) { Result.Problem.TIMEOUT }
          catch (_: IOException) { Result.Problem.CONNECTION }
          catch (_: SecurityException) { Result.Problem.CONNECTION }
          catch (_: JSONException) { Result.Problem.UNEXPECTED }
          catch (_: IllegalArgumentException) { Result.Problem.UNEXPECTED }
        finally { conn?.disconnect() }
    }
}
