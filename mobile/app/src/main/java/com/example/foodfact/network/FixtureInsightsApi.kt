package com.example.foodfact.network

import org.json.JSONObject
import javax.net.ssl.HttpsURLConnection

internal object FixtureInsightsApi {
    private fun integer(o: JSONObject, key: String): Int {
        val v = o.get(key)
        require(v is Int || v is Long)
        val n = (v as Number).toLong()
        require(n in 0..Int.MAX_VALUE.toLong())
        return n.toInt()
    }
    private fun rate(o: JSONObject, key: String): Double? {
        val v = o.get(key)
        if (v === JSONObject.NULL) return null
        require(v is Number)
        return v.toDouble()
    }
    internal fun decode(text: String): FixtureInsightsModel {
        val o = JSONObject(text)
        require(o.get("status") == "ok" && o.get("data_source") == "development_fixture")
        require(integer(o, "schema_version") == 1 && integer(o, "window_minutes") == 5)
        val t = o.getJSONObject("totals")
        val c = o.getJSONObject("counts")
        val r = c.getJSONObject("recorded_nova")
        val p = c.getJSONObject("predicted_nova")
        val model = FixtureInsightsModel(o.get("topic") as String, integer(o,"revision"),
            integer(t,"requests"), integer(t,"lookups"), integer(t,"found"),
            integer(t,"predictions"), integer(t,"predicted"), integer(t,"manual"), integer(t,"ocr"),
            (1..4).map { integer(r,it.toString()) }, integer(r,"unknown"),
            (1..4).map { integer(p,it.toString()) }, rate(o,"lookup_success_pct"), rate(o,"prediction_completion_pct"))
        val types = c.getJSONObject("event_type")
        val sources = c.getJSONObject("input_source")
        val look = c.getJSONObject("lookup_status")
        val pred = c.getJSONObject("prediction_status")
        require(integer(c.getJSONObject("requests"),"all") == model.requests)
        require(integer(types,"barcode_scan") == model.lookups && integer(types,"nova_prediction") == model.predictions)
        require(integer(sources,"manual") == model.manual && integer(sources,"ocr") == model.ocr)
        require(integer(look,"found") == model.found && integer(pred,"predicted") == model.predicted)
        require(listOf("ambiguous","database_unavailable","found","invalid_barcode","not_found").sumOf { integer(look,it).toLong() } == model.lookups.toLong())
        require(listOf("invalid_ingredients","model_unavailable","needs_review","predicted").sumOf { integer(pred,it).toLong() } == model.predictions.toLong())
        return model
    }
    /** A bounded private GET; no analytics opt-in headers, tokens, redirects or retries. */
    fun fetch(base: String): FixtureInsightsModel {
        val conn = FixtureInsightsDestination.url(base).openConnection() as HttpsURLConnection
        try {
            conn.instanceFollowRedirects = false
            conn.requestMethod = "GET"
            conn.connectTimeout = 5000
            conn.readTimeout = 5000
            conn.useCaches = false
            conn.setRequestProperty("Accept", "application/json")
            require(conn.responseCode == 200)
            require(conn.contentType?.substringBefore(';')?.trim()?.equals("application/json", true) == true)
            val out = java.io.ByteArrayOutputStream()
            conn.inputStream.use { input ->
                val buffer = ByteArray(4096)
                while (true) {
                    val n = input.read(buffer)
                    if (n < 0) break
                    require(out.size() + n <= 32768)
                    out.write(buffer, 0, n)
                }
            }
            return decode(out.toString("UTF-8"))
        } finally { conn.disconnect() }
    }
}
