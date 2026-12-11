package com.example.foodfact.network

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import org.json.JSONException
import java.io.IOException
import java.net.HttpURLConnection
import java.net.Proxy
import java.net.SocketTimeoutException
import java.net.URL

/** Explicit debug inference over emulator or approved HTTPS origin. No photos, automatic retry or raw-text logging; optional restricted pilot headers. */
internal object PredictionApi {
    sealed interface Result {
        data class Predicted(val nova: Int, val confidence: Double, val scores: List<Double>) : Result
        enum class Problem : Result { INVALID, REVIEW, REQUEST, MODEL, TIMEOUT, CONNECTION, UNEXPECTED }
    }
    suspend fun predict(text: String, source: String, reviewed: Boolean, base: String): Result = withContext(Dispatchers.IO) {
        if (text.isBlank() || text.length > 4000 || source !in setOf("manual", "ocr") ||
            (source == "ocr" && !reviewed)) Result.Problem.INVALID else request(text, source, reviewed, base)
    }
    private fun request(text: String, source: String, reviewed: Boolean, base: String): Result {
        var connection: HttpURLConnection? = null
        return try {
            val conn = URL("$base/predict").openConnection(Proxy.NO_PROXY) as HttpURLConnection
            connection = conn
            conn.requestMethod = "POST"
            conn.connectTimeout = 5000
            conn.readTimeout = 20000
            conn.instanceFollowRedirects = false
            conn.useCaches = false
            conn.doOutput = true
            conn.setRequestProperty("Content-Type", "application/json; charset=utf-8")
            conn.setRequestProperty("Accept", "application/json")
            MobilePilot.session.applyTo(conn, base)
            val payload = JSONObject().put("ingredient_text", text).put("source", source)
                .put("reviewed", reviewed).toString().toByteArray(Charsets.UTF_8)
            conn.setFixedLengthStreamingMode(payload.size)
            conn.outputStream.use { it.write(payload) }
            val code = conn.responseCode
            val stream = if (code == 200) conn.inputStream else conn.errorStream
            val body = stream?.bufferedReader(Charsets.UTF_8)?.use { reader ->
                val out = StringBuilder()
                val buffer = CharArray(4096)
                while (true) {
                    val n = reader.read(buffer)
                    if (n < 0) break
                    if (out.length + n > 100_000) return Result.Problem.UNEXPECTED
                    out.append(buffer, 0, n)
                }
                out.toString()
            } ?: return Result.Problem.UNEXPECTED
            parse(code, JSONObject(body), source)
        } catch (_: SocketTimeoutException) { Result.Problem.TIMEOUT }
        catch (_: IOException) { Result.Problem.CONNECTION }
        catch (_: SecurityException) { Result.Problem.CONNECTION }
        catch (_: JSONException) { Result.Problem.UNEXPECTED }
        finally { connection?.disconnect() }
    }
    internal fun parse(code: Int, body: JSONObject, source: String): Result {
        val status = body.opt("status") as? String ?: return Result.Problem.UNEXPECTED
        if (code != 200) {
            if (!body.isNull("predicted_nova")) return Result.Problem.UNEXPECTED
            return when (code to status) {
                400 to "invalid_ingredients" -> Result.Problem.INVALID
                400 to "needs_review" -> Result.Problem.REVIEW
                422 to "invalid_request" -> Result.Problem.REQUEST
                503 to "model_unavailable" -> Result.Problem.MODEL
                else -> Result.Problem.UNEXPECTED
            }
        }
        if (status != "predicted" || body.opt("input_source") != source ||
            body.opt("prediction_mode") != "original" || body.opt("model") != "distilbert_food_nova") return Result.Problem.UNEXPECTED
        val n = (body.opt("predicted_nova") as? Number)?.toDouble() ?: return Result.Problem.UNEXPECTED
        if (n !in listOf(1.0, 2.0, 3.0, 4.0) || body.opt("label") != "NOVA ${n.toInt()}") return Result.Problem.UNEXPECTED
        fun score(v: Any?): Double? = (v as? Number)?.toDouble()?.takeIf { it.isFinite() && it in 0.0..100.0 }
        val confidence = score(body.opt("confidence")) ?: return Result.Problem.UNEXPECTED
        val obj = body.optJSONObject("class_probabilities") ?: return Result.Problem.UNEXPECTED
        val scores = (1..4).map { score(obj.opt("NOVA $it")) ?: return Result.Problem.UNEXPECTED }
        if (kotlin.math.abs(scores.sum() - 100.0) > 0.15 ||
            kotlin.math.abs(scores[n.toInt()-1] - confidence) > 0.02 || scores.any { it > confidence + 0.02 }) return Result.Problem.UNEXPECTED
        return Result.Predicted(n.toInt(), confidence, scores)
    }
}
