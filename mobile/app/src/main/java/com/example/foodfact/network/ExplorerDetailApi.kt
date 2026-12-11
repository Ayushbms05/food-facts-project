package com.example.foodfact.network

import org.json.JSONArray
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

/** Read-only detail retrieval. No opt-in headers, logs, retries, or persistent caching. */
internal object ExplorerDetailApi {
    sealed interface Result {
        data class Found(val detail: ExplorerDetail) : Result
        enum class Problem : Result { INVALID, AMBIGUOUS, NOT_FOUND, TIMEOUT, DATABASE, CONNECTION, UNEXPECTED }
    }
    private fun parse(text: String): Any {
        val t = JSONTokener(text)
        val v = t.nextValue()
        require(t.nextClean() == '\u0000')
        return v
    }
    private fun integer(v: Any?): Long {
        require(v is Int || v is Long)
        return (v as Number).toLong()
    }
    private fun nullableBoolean(o: JSONObject, key: String): Boolean? {
        val v = o.get(key)
        return if (v === JSONObject.NULL) null else v as? Boolean ?: throw IllegalArgumentException()
    }
    private fun text(o: JSONObject, key: String, max: Int = 32768): String? {
        val v = o.opt(key)
        return (v as? String)?.takeIf { it.isNotBlank() && it.length <= max }
    }
    private fun scalar(o: JSONObject, key: String): String? = when(val v = o.opt(key)) {
        is String -> v.takeIf { it.isNotBlank() && it.length <= 128 }
        is Number -> v.toString().takeIf { v.toDouble().isFinite() && it.length <= 128 }
        else -> null
    }
    private fun <T> list(o: JSONObject, key: String, cap: Int, read: (Any) -> T): DetailList<T> {
        val raw = o.opt(key)
        if (raw == null || raw === JSONObject.NULL) return DetailList(DetailAvailability.MISSING)
        return try {
            val a = parse(raw as? String ?: throw IllegalArgumentException()) as? JSONArray ?: throw IllegalArgumentException()
            require(a.length() <= cap)
            DetailList.of((0 until a.length()).map { read(a.get(it)) })
        } catch (_: JSONException) { DetailList(DetailAvailability.INVALID) }
          catch (_: IllegalArgumentException) { DetailList(DetailAvailability.INVALID) }
    }
    private fun tags(o: JSONObject, key: String) = list(o, key, 512) {
        require(it is String && it.isNotBlank() && it.length <= 512); it
    }
    internal fun decode(body: String, request: ExplorerDetailRequest): ExplorerDetail {
        val root = parse(body) as? JSONObject ?: throw IllegalArgumentException()
        require(root.get("status") == "found")
        val p = root.getJSONObject("product")
        val id = integer(p.get("record_id"))
        val gtin = p.get("gtin14") as? String ?: throw IllegalArgumentException()
        request.verifyIdentity(id, root.get("gtin14") as? String ?: throw IllegalArgumentException(), gtin,
            integer(root.get("matching_rows")), nullableBoolean(p,"obsolete"))
        val nova = p.get("recorded_nova").let { if (it === JSONObject.NULL) null else integer(it).also { n -> require(n in 1L..4L) }.toInt() }
        val link = root.get("curated_link_status") as? String ?: throw IllegalArgumentException()
        require(link.isNotBlank() && link.length <= 128)
        val rawComparison = root.get("source_comparison")
        val comparison = if (rawComparison === JSONObject.NULL) null else {
            require(rawComparison is JSONObject && link == "consistent_checked_fields")
            require(rawComparison.get("gtin14") == gtin && rawComparison.get("link_status") == link && integer(rawComparison.get("record_count")) == 1L)
            ExplorerSourceComparison(text(rawComparison,"usda_description"), text(rawComparison,"usda_brand"),
                text(rawComparison,"usda_ingredients"), text(rawComparison,"usda_date"), text(rawComparison,"agreement_category"))
        }
        val nutrients = list(p,"nutrients_json",256) { v ->
            require(v is JSONObject)
            ExplorerNutrient(text(v,"name",256) ?: throw IllegalArgumentException(), text(v,"unit",128), scalar(v,"value"),
                scalar(v,"100g"), scalar(v,"serving"), text(v,"prepared_unit",128), scalar(v,"prepared_value"),
                scalar(v,"prepared_100g"), scalar(v,"prepared_serving"))
        }
        return ExplorerDetail(id,gtin,text(p,"product_name"),text(p,"brands"),text(p,"ingredients_raw"),
            text(p,"ingredients_en"),text(p,"ingredients_language"),nova,nullableBoolean(p,"india_tagged"),
            text(p,"quantity"),text(p,"serving_size"),text(p,"nutrition_data_per"),tags(p,"country_tags_json"),
            tags(p,"allergen_tags_json"),tags(p,"trace_tags_json"),tags(p,"additive_tags_json"),nutrients,link,comparison)
    }
    suspend fun fetch(base: String, request: ExplorerDetailRequest): Result = withContext(Dispatchers.IO) {
        if (request.barcodeConflict) return@withContext Result.Problem.AMBIGUOUS
        if (!ExplorerDestination.eligible(base) || ScopeOrigin.remote(base) != base) return@withContext Result.Problem.INVALID
        var connection: HttpsURLConnection? = null
        try {
            val c = request.url(base).openConnection(Proxy.NO_PROXY) as HttpsURLConnection
            connection = c
            c.instanceFollowRedirects = false; c.requestMethod = "GET"
            c.connectTimeout = 5000; c.readTimeout = 8000; c.useCaches = false
            c.setRequestProperty("Accept", "application/json")
            val code = c.responseCode
            if (code != 200) return@withContext when (code) {
                400,422 -> Result.Problem.INVALID
                404 -> Result.Problem.NOT_FOUND
                409 -> Result.Problem.AMBIGUOUS
                503 -> Result.Problem.DATABASE
                else -> Result.Problem.UNEXPECTED
            }
            require(c.contentType?.substringBefore(';')?.trim()?.equals("application/json",true) == true)
            val out = ByteArrayOutputStream()
            c.inputStream.use { input ->
                val buffer = ByteArray(4096)
                while (true) {
                    val n = input.read(buffer); if (n < 0) break
                    require(out.size() + n <= 4 * 1024 * 1024)
                    out.write(buffer,0,n)
                }
            }
            val body = Charsets.UTF_8.newDecoder().decode(java.nio.ByteBuffer.wrap(out.toByteArray())).toString()
            Result.Found(decode(body,request))
        } catch (_: SocketTimeoutException) { Result.Problem.TIMEOUT }
          catch (_: IOException) { Result.Problem.CONNECTION }
          catch (_: SecurityException) { Result.Problem.CONNECTION }
          catch (_: JSONException) { Result.Problem.UNEXPECTED }
          catch (_: IllegalArgumentException) { Result.Problem.UNEXPECTED }
        finally { connection?.disconnect() }
    }
}
