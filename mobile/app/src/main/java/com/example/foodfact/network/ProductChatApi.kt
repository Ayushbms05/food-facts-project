package com.example.foodfact.network

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import org.json.JSONTokener
import java.io.ByteArrayOutputStream
import java.net.Proxy
import java.net.URL
import javax.net.ssl.HttpsURLConnection

internal object ProductChatApi {
    data class Answer(val text: String, val nutrientContext: String?)
    private val contextPattern = Regex("(?:protein|carbohydrates|sugars|added-sugars|fat|saturated-fat|fibre|salt|sodium|calcium):(?:100g|serving)")
    private fun identity(d: ExplorerDetail) = JSONObject().put("record_id",d.recordId).put("gtin14",d.gtin14)
    private fun matches(o: JSONObject,d: ExplorerDetail): Boolean {
        val n = o.get("record_id")
        return (n is Int || n is Long) && (n as Number).toLong()==d.recordId && o.get("gtin14")==d.gtin14
    }
    suspend fun ask(base: String, first: ExplorerDetail, second: ExplorerDetail, question: String, previous: String? = null): Answer? = withContext(Dispatchers.IO) {
        if (!ExplorerDestination.eligible(base) || ScopeOrigin.remote(base)!=base || question.isBlank() || question.length>256 || first.recordId==second.recordId || first.gtin14==second.gtin14) return@withContext null
        var connection: HttpsURLConnection? = null
        try {
            val c = URL("$base/chat/products").openConnection(Proxy.NO_PROXY) as HttpsURLConnection
            connection=c
            c.instanceFollowRedirects=false; c.requestMethod="POST"; c.connectTimeout=5000; c.readTimeout=40000; c.useCaches=false; c.doOutput=true
            c.setRequestProperty("Content-Type","application/json"); c.setRequestProperty("Accept","application/json")
            val body=JSONObject().put("first",identity(first)).put("second",identity(second)).put("question",question).apply { if(previous != null && contextPattern.matches(previous)) put("nutrient_context",previous) }.toString().toByteArray(Charsets.UTF_8)
            c.setFixedLengthStreamingMode(body.size); c.outputStream.use { it.write(body) }
            if(c.responseCode!=200 || c.contentType?.substringBefore(';')?.trim()?.equals("application/json",true)!=true) return@withContext null
            val out=ByteArrayOutputStream()
            c.inputStream.use { input ->
                val buf=ByteArray(4096)
                while(true) { val n=input.read(buf); if(n<0) break; require(out.size()+n<=65536); out.write(buf,0,n) }
            }
            val tok=JSONTokener(Charsets.UTF_8.newDecoder().decode(java.nio.ByteBuffer.wrap(out.toByteArray())).toString())
            val obj=tok.nextValue() as? JSONObject ?: return@withContext null
            require(tok.nextClean()=='\u0000' && obj.get("status")=="answered" && obj.get("schema_version")==1)
            require(matches(obj.getJSONObject("first"),first) && matches(obj.getJSONObject("second"),second))
            val text = (obj.get("answer") as? String)?.takeIf { it.isNotBlank() && it.length<=12000 } ?: return@withContext null
            val next = (obj.opt("nutrient_context") as? String)?.takeIf { contextPattern.matches(it) }
            Answer(text,next)
        } catch(e: kotlinx.coroutines.CancellationException) { throw e }
          catch(_: Exception) { null }
        finally { connection?.disconnect() }
    }
}
