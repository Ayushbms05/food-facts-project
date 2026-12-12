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

internal object GeneralCatalogueImageApi {
    private const val LIMIT=384*1024
    sealed interface Result {
        data class Found(val image: GeneralCatalogueImage): Result
        enum class Problem: Result { INVALID, FORBIDDEN, UNAVAILABLE, NOT_FOUND, BUSY, TIMEOUT, CONNECTION, UNEXPECTED }
    }
    private fun exact(o: JSONObject,keys: Set<String>) { require(o.keys().asSequence().toSet()==keys) }
    private fun string(o: JSONObject,k: String)=o.get(k) as? String ?: throw IllegalArgumentException()
    private fun integer(o: JSONObject,k: String): Long { val v=o.get(k);require(v is Int || v is Long);return (v as Number).toLong() }
    internal fun decode(body: String,record: Long,gtin: String): GeneralCatalogueImage {
        require(body.length<=LIMIT)
        val t=JSONTokener(body);val o=t.nextValue() as? JSONObject ?: throw IllegalArgumentException();require(t.nextClean()=='\u0000')
        exact(o,setOf("status","schema_version","candidate","jpeg_base64","jpeg_bytes","jpeg_sha256","uploader_credit","licence_reference","source_product_url","modification_notice","legal_approval"))
        require(string(o,"status")=="catalogue_image" && integer(o,"schema_version")==1L && o.get("legal_approval")==false)
        val c=o.getJSONObject("candidate")
        exact(c,setOf("record_id","gtin14","off_code","image_key","image_id","revision","width_400","height_400","candidate_url"))
        require(integer(c,"record_id")==record && string(c,"gtin14")==gtin && string(c,"off_code")==gtin.substring(1))
        val size=integer(o,"jpeg_bytes");require(size in 1L..GeneralCatalogueImage.MAX_BYTES.toLong())
        val encoded=string(o,"jpeg_base64");require(encoded.length.toLong()==4*((size+2)/3) && Regex("[A-Za-z0-9+/]+={0,2}").matches(encoded))
        val bytes=Base64.decode(encoded,Base64.NO_WRAP);require(Base64.encodeToString(bytes,Base64.NO_WRAP)==encoded)
        val image=GeneralCatalogueImage.validated(record,gtin,string(c,"image_key"),integer(c,"image_id"),integer(c,"revision"),integer(c,"width_400"),integer(c,"height_400"),string(c,"candidate_url"),bytes,size,string(o,"jpeg_sha256"),string(o,"uploader_credit"),string(o,"licence_reference"),string(o,"source_product_url"),string(o,"modification_notice"))
        val bounds=BitmapFactory.Options().apply { inJustDecodeBounds=true };BitmapFactory.decodeByteArray(bytes,0,bytes.size,bounds)
        require(bounds.outWidth==image.width && bounds.outHeight==image.height && bounds.outMimeType=="image/jpeg")
        val bitmap=BitmapFactory.decodeByteArray(bytes,0,bytes.size) ?: throw IllegalArgumentException()
        try { require(bitmap.width==image.width && bitmap.height==image.height) } finally { bitmap.recycle() }
        return image
    }
    suspend fun fetch(context: Context,origin: String,record: Long,gtin: String): Result = withContext(Dispatchers.IO) {
        if (!ScopeEndpoint.enabled(context) || ScopeEndpoint.current(context)!=origin || !ExplorerDestination.eligible(origin) || ScopeOrigin.remote(origin)!=origin || !GeneralCatalogueImage.supported(record,gtin)) return@withContext Result.Problem.INVALID
        var connection: HttpsURLConnection?=null
        try {
            val c=java.net.URL("$origin/images/general/$gtin/$record").openConnection(Proxy.NO_PROXY) as HttpsURLConnection
            connection=c;c.instanceFollowRedirects=false;c.requestMethod="GET";c.connectTimeout=5000;c.readTimeout=55000;c.useCaches=false
            c.setRequestProperty("Accept","application/json");c.setRequestProperty("Accept-Encoding","identity")
            val code=c.responseCode
            if(code!=200)return@withContext when(code){403->Result.Problem.FORBIDDEN;404->Result.Problem.NOT_FOUND;429->Result.Problem.BUSY;503->Result.Problem.UNAVAILABLE;else->Result.Problem.UNEXPECTED}
            require(c.contentType?.substringBefore(';')?.trim()?.equals("application/json",true)==true)
            val out=ByteArrayOutputStream();c.inputStream.use { input -> val buffer=ByteArray(4096);while(true){val n=input.read(buffer);if(n<0)break;require(out.size()+n<=LIMIT);out.write(buffer,0,n)} }
            val text=Charsets.UTF_8.newDecoder().decode(java.nio.ByteBuffer.wrap(out.toByteArray())).toString()
            val image=decode(text,record,gtin)
            if(ScopeEndpoint.current(context)!=origin || !ScopeEndpoint.enabled(context)) Result.Problem.INVALID else Result.Found(image)
        } catch(_:SocketTimeoutException){Result.Problem.TIMEOUT} catch(_:IOException){Result.Problem.CONNECTION} catch(_:SecurityException){Result.Problem.CONNECTION} catch(_:JSONException){Result.Problem.UNEXPECTED} catch(_:IllegalArgumentException){Result.Problem.UNEXPECTED}
        finally {connection?.disconnect()}
    }
}
