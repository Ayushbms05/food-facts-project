package com.example.foodfact.network

import java.net.URL
import java.security.MessageDigest

/** Narrow development-only contract. Not a general catalogue image client. */
internal object ReviewedImageContract {
    const val GTIN = "05607047021262"
    const val RECORD_ID = 27L
    const val CODE = "5607047021262"
    const val KEY = "front_pt"
    const val IMAGE_ID = 7L
    const val REVISION = 29L
    const val WIDTH = 152
    const val HEIGHT = 400
    const val BYTE_COUNT = 14785
    const val MAX_RESPONSE = 32768
    const val DIGEST = "3940f110739738d8b419c48457f56b118acc9c9c3639ee71895efe6ed73b82c0"
    const val IMAGE_URL = "https://images.openfoodfacts.org/images/products/560/704/702/1262/front_pt.29.400.jpg"
    const val PRODUCT_URL = "https://world.openfoodfacts.org/product/5607047021262"
    const val LICENCE = "https://creativecommons.org/licenses/by-sa/3.0/"
    const val NOTICE = "OFF selected 400px derivative; no additional image editing performed."
    const val HEADER = "X-IngrediScope-Image-Fixture-Token"
    fun verifyIdentity(record: Long, gtin: String, code: String, key: String, id: Long,
                       revision: Long, width: Long, height: Long, url: String) {
        require(record == RECORD_ID && gtin == GTIN && code == CODE && key == KEY &&
                id == IMAGE_ID && revision == REVISION && width == WIDTH.toLong() &&
                height == HEIGHT.toLong() && url == IMAGE_URL)
    }
    fun verifyAttribution(credit: String, licence: String, product: String, notice: String) {
        require(credit.isNotEmpty() && credit.codePointCount(0, credit.length) <= 256 && credit == credit.trim())
        require(credit.codePoints().allMatch { cp -> Character.getType(cp) !in listOf(0, 13, 14, 15, 16, 18, 19) && (Character.getType(cp) != 12 || cp == 32) })
        require(licence == LICENCE && product == PRODUCT_URL && notice == NOTICE)
    }
    fun sha256(bytes: ByteArray): String = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it.toInt() and 255) }
    fun verifyBytes(bytes: ByteArray, declaredSize: Long, digest: String) {
        require(bytes.size == BYTE_COUNT && declaredSize == BYTE_COUNT.toLong() && digest == DIGEST && sha256(bytes) == DIGEST)
    }
}

/** Credential is supplied explicitly; never placed in URLs, preferences or logs. */
internal class ReviewedImageSession(val origin: String, credential: String) {
    private val token = credential
    init { require(ExplorerDestination.eligible(origin) && ScopeOrigin.remote(origin) == origin && Regex("[0-9a-f]{64}").matches(token)) }
    fun url(): URL = URL("$origin/images/reviewed-product")
    fun authorize(connection: javax.net.ssl.HttpsURLConnection) {
        require(connection.url.toExternalForm() == url().toExternalForm())
        connection.setRequestProperty(ReviewedImageContract.HEADER, token)
    }
}

/** Immutable validated bundle; copy on input/output prevents mutation after validation. */
internal class ReviewedImage private constructor(bytes: ByteArray, val uploaderCredit: String) {
    private val body = bytes.copyOf()
    fun jpeg(): ByteArray = body.copyOf()
    companion object {
        fun validated(bytes: ByteArray, size: Long, digest: String, credit: String, licence: String, product: String, notice: String): ReviewedImage {
            ReviewedImageContract.verifyAttribution(credit, licence, product, notice)
            val copy = bytes.copyOf()
            ReviewedImageContract.verifyBytes(copy, size, digest)
            return ReviewedImage(copy, credit)
        }
    }
}

/** Main-thread, view-scoped single slot. No cross-session reuse, no disk cache. */
internal class ReviewedImageState {
    class Ticket internal constructor(internal val session: ReviewedImageSession)
    private var active: Ticket? = null
    private var displayedSession: ReviewedImageSession? = null
    private var image: ReviewedImage? = null
    fun start(session: ReviewedImageSession, recordId: Long, gtin: String): Ticket {
        require(recordId == ReviewedImageContract.RECORD_ID && gtin == ReviewedImageContract.GTIN)
        check(active == null)
        clear()
        return Ticket(session).also { active = it }
    }
    fun complete(ticket: Ticket, result: ReviewedImage?): Boolean {
        if (active !== ticket) return false
        active = null
        image = result
        displayedSession = if (result != null) ticket.session else null
        return true
    }
    fun displayed(session: ReviewedImageSession): ReviewedImage? = if (displayedSession === session) image else null
    fun clear() { active = null; displayedSession = null; image = null }
}
