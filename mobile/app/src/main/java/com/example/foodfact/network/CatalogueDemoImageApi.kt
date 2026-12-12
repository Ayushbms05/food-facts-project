package com.example.foodfact.network

import android.content.Context
import android.graphics.BitmapFactory
import android.util.Base64
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import org.json.JSONTokener
import org.json.JSONException
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.net.Proxy
import java.net.SocketTimeoutException
import javax.net.ssl.HttpsURLConnection

internal object CatalogueDemoImageApi {
    sealed interface Result {
        data class Found(val image: CatalogueDemoImage) : Result
        enum class Problem : Result { INVALID, FORBIDDEN, UNAVAILABLE, TIMEOUT, CONNECTION, UNEXPECTED }
    }
    private fun exact(o: JSONObject, keys: Set<String>) { require(o.keys().asSequence().toSet() == keys) }
    private fun string(o: JSONObject, key: String): String = o.get(key) as? String ?: throw IllegalArgumentException()
    private fun integer(o: JSONObject, key: String): Long { val v = o.get(key); require(v is Int || v is Long); return (v as Number).toLong() }
    internal fun decode(body: String, spec: DemoImageSpec): CatalogueDemoImage {
        require(body.length <= 65536)
        val t = JSONTokener(body)
        val o = t.nextValue() as? JSONObject ?: throw IllegalArgumentException()
        require(t.nextClean() == '\u0000')
        exact(o, setOf("status","schema_version","candidate","jpeg_base64","jpeg_bytes","jpeg_sha256","uploader_credit","licence_reference","source_product_url","modification_notice","legal_approval"))
        require(string(o,"status") == "reviewed_image_rehearsal" && integer(o,"schema_version") == 1L && o.get("legal_approval") == false)
        val c = o.getJSONObject("candidate")
        exact(c,setOf("record_id","gtin14","off_code","image_key","image_id","revision","width_400","height_400","candidate_url"))
        require(integer(c,"record_id") == spec.record && string(c,"gtin14") == spec.gtin && string(c,"off_code") == spec.gtin.substring(1) && string(c,"image_key") == spec.key && integer(c,"image_id") == spec.id && integer(c,"revision") == spec.revision && integer(c,"width_400") == spec.width.toLong() && integer(c,"height_400") == spec.height.toLong() && string(c,"candidate_url") == spec.url)
        val encoded = string(o,"jpeg_base64")
        require(encoded.length == ((spec.size + 2) / 3) * 4 && Regex("[A-Za-z0-9+/]+={0,2}").matches(encoded))
        val bytes = Base64.decode(encoded, Base64.NO_WRAP)
        require(Base64.encodeToString(bytes, Base64.NO_WRAP) == encoded)
        val image = CatalogueDemoImage.validated(spec,bytes,integer(o,"jpeg_bytes"),string(o,"jpeg_sha256"),string(o,"uploader_credit"),string(o,"licence_reference"),string(o,"source_product_url"),string(o,"modification_notice"))
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(bytes,0,bytes.size,bounds)
        require(bounds.outWidth == spec.width && bounds.outHeight == spec.height && bounds.outMimeType == "image/jpeg")
        val bitmap = BitmapFactory.decodeByteArray(bytes,0,bytes.size) ?: throw IllegalArgumentException()
        try { require(bitmap.width == spec.width && bitmap.height == spec.height) } finally { bitmap.recycle() }
        return image
    }
    suspend fun fetch(context: Context, origin: String, spec: DemoImageSpec): Result = withContext(Dispatchers.IO) {
        if (!ScopeEndpoint.enabled(context) || ScopeEndpoint.current(context) != origin || !ExplorerDestination.eligible(origin) || ScopeOrigin.remote(origin) != origin || DemoImageSpec.find(spec.record,spec.gtin) != spec) return@withContext Result.Problem.INVALID
        var connection: HttpsURLConnection? = null
        try {
            val c = java.net.URL("$origin/images/catalogue-demo/${spec.gtin}").openConnection(Proxy.NO_PROXY) as HttpsURLConnection
            connection = c
            c.instanceFollowRedirects = false; c.requestMethod = "GET"; c.connectTimeout = 5000; c.readTimeout = 8000; c.useCaches = false
            c.setRequestProperty("Accept","application/json")
            c.setRequestProperty("Accept-Encoding","identity")
            val code = c.responseCode
            if (code != 200) return@withContext when(code) { 403 -> Result.Problem.FORBIDDEN; 503 -> Result.Problem.UNAVAILABLE; else -> Result.Problem.UNEXPECTED }
            require(c.contentType?.substringBefore(';')?.trim()?.equals("application/json",true) == true)
            val out = ByteArrayOutputStream()
            c.inputStream.use { input ->
                val buffer = ByteArray(4096)
                while (true) {
                    val n = input.read(buffer); if (n < 0) break
                    require(out.size() + n <= 65536)
                    out.write(buffer,0,n)
                }
            }
            val text = Charsets.UTF_8.newDecoder().decode(java.nio.ByteBuffer.wrap(out.toByteArray())).toString()
            val image = decode(text,spec)
            if (ScopeEndpoint.current(context) != origin) Result.Problem.INVALID else Result.Found(image)
        } catch (_: SocketTimeoutException) { Result.Problem.TIMEOUT }
          catch (_: IOException) { Result.Problem.CONNECTION }
          catch (_: SecurityException) { Result.Problem.CONNECTION }
          catch (_: JSONException) { Result.Problem.UNEXPECTED }
          catch (_: IllegalArgumentException) { Result.Problem.UNEXPECTED }
        finally { connection?.disconnect() }
    }
}
