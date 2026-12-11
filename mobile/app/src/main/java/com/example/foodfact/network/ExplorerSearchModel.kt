package com.example.foodfact.network

import java.net.URL
import java.net.URLEncoder

internal enum class ExplorerScope(val wire: String) { ALL("all"), NAME("name"), BRAND("brand") }

internal data class ExplorerQuery(val text: String, val scope: ExplorerScope = ExplorerScope.ALL,
                                 val nova: Int? = null, val indiaOnly: Boolean = false) {
    init {
        require(text.codePointCount(0, text.length) in 3..80)
        var run = 0
        var longest = 0
        var i = 0
        while (i < text.length) {
            val cp = text.codePointAt(i)
            require(Character.getType(cp) !in listOf(0, 15, 16, 18, 19)) // Unicode C categories
            run = if (Character.isLetter(cp) || Character.getType(cp) in 9..11) run + 1 else 0
            longest = maxOf(longest, run)
            i += Character.charCount(cp)
        }
        require(longest >= 3 && (nova == null || nova in 1..4))
    }
}

internal data class ExplorerRequest(val query: ExplorerQuery, val afterId: Long? = null, val limit: Int = 20) {
    init { require(limit in 1..50) }
}

internal object ExplorerDestination {
    private val pattern = Regex("https://[a-z0-9][a-z0-9-]*\\.[a-z0-9][a-z0-9-]*\\.ts\\.net")
    fun eligible(base: String) = base.length <= 160 && pattern.matches(base)
    fun url(base: String, request: ExplorerRequest): URL {
        require(eligible(base))
        val q = request.query
        val fields = mutableListOf("q" to q.text, "scope" to q.scope.wire,
            "india_only" to q.indiaOnly.toString(), "limit" to request.limit.toString())
        q.nova?.let { fields.add("nova" to it.toString()) }
        request.afterId?.let { fields.add("after_id" to it.toString()) }
        val encoded = fields.joinToString("&") { (k,v) -> "$k=${URLEncoder.encode(v, "UTF-8")}" }
        return URL("$base/search/products?$encoded")
    }
}

internal data class ExplorerItem(val recordId: Long, val gtin14: String, val productName: String?,
                                 val brands: String?, val recordedNova: Int?, val indiaTagged: Boolean?,
                                 val barcodeConflict: Boolean) {
    init {
        require(gtin14.length == 14 && gtin14.all { it in '0'..'9' })
        require(listOf(productName, brands).all { it == null || it.codePointCount(0, it.length) <= 300 })
        require(recordedNova == null || recordedNova in 1..4)
    }
}

internal data class ExplorerPage(val items: List<ExplorerItem>, val hasMore: Boolean, val nextAfterId: Long?) {
    fun verify(request: ExplorerRequest): ExplorerPage {
        require(items.size <= request.limit)
        var previous = request.afterId
        for (item in items) {
            require(previous == null || item.recordId > previous)
            require(request.query.nova == null || item.recordedNova == request.query.nova)
            require(!request.query.indiaOnly || item.indiaTagged == true)
            previous = item.recordId
        }
        if (hasMore) require(items.size == request.limit && nextAfterId == items.last().recordId)
        else require(nextAfterId == null)
        return this
    }
}

/** View-scoped state: no saved searches, persistent cache or polling. UI calls on main thread. */
internal class ExplorerState {
    data class Ticket(val serial: Long, val base: String, val request: ExplorerRequest)
    private var serial = 0L
    private var base: String? = null
    private var query: ExplorerQuery? = null
    private var limit = 20
    var active: Ticket? = null; private set
    var items: List<ExplorerItem> = emptyList(); private set
    var cursor: Long? = null; private set
    var hasLoaded = false; private set
    val reachedLocalCap: Boolean get() = cursor != null && items.size + limit > 500
    val canLoadMore: Boolean get() = active == null && cursor != null && !reachedLocalCap
    fun reset() { active = null; base = null; query = null; items = emptyList(); cursor = null; hasLoaded = false }
    fun start(origin: String, q: ExplorerQuery, pageSize: Int = 20): Ticket {
        require(ExplorerDestination.eligible(origin))
        val request = ExplorerRequest(q, limit = pageSize)
        reset(); base = origin; query = q; limit = pageSize
        return issue(origin, request)
    }
    private fun issue(origin: String, request: ExplorerRequest): Ticket =
        Ticket(++serial, origin, request).also { active = it }
    fun more(origin: String, q: ExplorerQuery): Ticket? {
        if (origin != base || q != query || !canLoadMore) return null
        return issue(origin, ExplorerRequest(q, cursor, limit))
    }
    fun accept(ticket: Ticket, page: ExplorerPage): Boolean {
        if (active !== ticket) return false
        page.verify(ticket.request)
        require(items.size + page.items.size <= 500)
        items = items + page.items; cursor = page.nextAfterId
        active = null; hasLoaded = true
        return true
    }
    fun fail(ticket: Ticket): Boolean {
        if (active !== ticket) return false
        active = null
        return true // preserve previous results/cursor on a failed next page
    }
}
