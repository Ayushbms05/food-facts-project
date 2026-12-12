package com.example.foodfact.network

import org.json.JSONObject
import org.json.JSONTokener
import org.json.JSONException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.net.Proxy
import java.net.SocketTimeoutException
import javax.net.ssl.HttpsURLConnection

/** Explicit read, private HTTPS origin only, no telemetry, redirects or disk cache. */
internal object ExplorerEnrichmentApi {
    sealed interface Result {
        data class Found(val metadata: ExplorerEnrichment) : Result
        enum class Problem : Result { INVALID, AMBIGUOUS, NOT_FOUND, UNAVAILABLE, TIMEOUT, CONNECTION, UNEXPECTED }
    }
    private val tags = linkedMapOf(
        "categories_tags" to "Category tags", "food_groups_tags" to "Food group tags",
        "ingredients_tags" to "Source ingredient tags", "labels_tags" to "Source label tags",
        "packaging_tags" to "Packaging tags", "data_quality_errors_tags" to "Source data-quality flags")
    private val strings = linkedMapOf(
        "categories" to "Declared categories", "compared_to_category" to "Comparison category",
        "product_quantity" to "Source quantity", "product_quantity_unit" to "Quantity unit",
        "origins" to "Declared origins", "manufacturing_places" to "Manufacturing places")
    private val numbers = linkedMapOf("ingredients_n" to "Source ingredient count",
        "known_ingredients_n" to "Known ingredient count", "created_t" to "Source created (Unix seconds)",
        "last_modified_t" to "Source modified (Unix seconds)")
    private val packs = linkedMapOf("material" to "Material", "number_of_units" to "Number of units",
        "quantity_per_unit" to "Quantity per unit", "quantity_per_unit_unit" to "Unit",
        "quantity_per_unit_value" to "Quantity value", "recycling" to "Recycling",
        "shape" to "Shape", "weight_measured" to "Source measured weight")
    private const val MISSING = "Not recorded"
    private fun exact(o: JSONObject, keys: Set<String>) { require(o.keys().asSequence().toSet() == keys) }
    private fun integer(v: Any): Long { require(v is Int || v is Long); return (v as Number).toLong() }
    private fun string(v: Any): String = if (v === JSONObject.NULL) MISSING else {
        require(v is String); if (v.isBlank()) "Empty source field" else EnrichmentDisplay.bounded(v)
    }
    private fun scalar(v: Any): String = when (v) {
        is Number -> { require(v.toDouble().isFinite()); v.toString() }
        else -> string(v)
    }
    internal fun decode(body: String, request: ExplorerEnrichmentRequest): ExplorerEnrichment {
        val t = JSONTokener(body)
        val root = t.nextValue() as? JSONObject ?: throw IllegalArgumentException()
        require(t.nextClean() == '\u0000')
        exact(root, setOf("status","schema_version","record_id","gtin14","off_metadata","usda_metadata","has_image_candidate"))
        require(root.get("status") == "found")
        request.verify(integer(root.get("record_id")), root.get("gtin14") as? String ?: throw IllegalArgumentException(), integer(root.get("schema_version")))
        val off = root.getJSONObject("off_metadata")
        exact(off, tags.keys + strings.keys + numbers.keys + setOf("packagings"))
        val rows = mutableListOf<Pair<String,String>>()
        tags.forEach { (key,label) ->
            val raw = off.get(key)
            val value = if (raw === JSONObject.NULL) MISSING else {
                val array = off.getJSONArray(key)
                require(array.length() <= 10000)
                val entries = (0 until array.length()).map { array.get(it) as? String ?: throw IllegalArgumentException() }
                EnrichmentDisplay.tags(entries)
            }
            rows.add(label to value)
        }
        strings.forEach { (key,label) -> rows.add(label to string(off.get(key))) }
        numbers.forEach { (key,label) ->
            val v = off.get(key)
            rows.add(label to if (v === JSONObject.NULL) MISSING else integer(v).toString())
        }
        val packaging = off.get("packagings")
        val description = if (packaging === JSONObject.NULL) MISSING else {
            val array = off.getJSONArray("packagings")
            require(array.length() <= 1000)
            val entries = (0 until array.length()).map { i ->
                val p = array.getJSONObject(i); exact(p,packs.keys)
                val fields = packs.map { (key,label) -> "$label: ${scalar(p.get(key))}" }
                "Component ${i+1}\n" + fields.joinToString("\n")
            }
            if (entries.isEmpty()) "No entries recorded" else EnrichmentDisplay.bounded(entries.joinToString("\n\n"), 16000)
        }
        rows.add("Packaging components" to description)
        val usda = root.getJSONObject("usda_metadata")
        exact(usda, setOf("branded_food_category", "food_category_id"))
        rows.add("USDA branded category" to string(usda.get("branded_food_category")))
        rows.add("USDA food category ID" to string(usda.get("food_category_id")))
        val image = root.get("has_image_candidate") as? Boolean ?: throw IllegalArgumentException()
        return ExplorerEnrichment(rows.toList(), image)
    }
    suspend fun fetch(base: String, request: ExplorerEnrichmentRequest): Result = withContext(Dispatchers.IO) {
        if (!ExplorerDestination.eligible(base) || ScopeOrigin.remote(base) != base) return@withContext Result.Problem.INVALID
        var connection: HttpsURLConnection? = null
        try {
            val c = request.url(base).openConnection(Proxy.NO_PROXY) as HttpsURLConnection
            connection = c
            c.instanceFollowRedirects = false; c.requestMethod = "GET"
            c.connectTimeout = 5000; c.readTimeout = 8000; c.useCaches = false
            c.setRequestProperty("Accept", "application/json")
            val code = c.responseCode
            if (code != 200) return@withContext when(code) {
                400,422 -> Result.Problem.INVALID
                404 -> Result.Problem.NOT_FOUND
                409 -> Result.Problem.AMBIGUOUS
                503 -> Result.Problem.UNAVAILABLE
                else -> Result.Problem.UNEXPECTED
            }
            require(c.contentType?.substringBefore(';')?.trim()?.equals("application/json",true) == true)
            val out = ByteArrayOutputStream()
            c.inputStream.use { input ->
                val buffer = ByteArray(4096)
                while(true) {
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
