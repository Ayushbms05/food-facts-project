package com.example.foodfact.network

import java.net.URL
import java.net.URLEncoder

internal const val BROWSE_COUNT_BASIS = "snapshot_before_live_filters"
internal enum class BrowseNamespace(val wire: String) {
    OFF_CATEGORY("off_category"), OFF_FOOD_GROUP("off_food_group"), USDA_BRANDED_CATEGORY("usda_branded_category")
}
internal data class BrowseCategory(val namespace: BrowseNamespace, val hash: String,
                                   val value: String, val snapshotProductCount: Long) {
    init {
        require(Regex("[0-9a-f]{64}").matches(hash))
        require(value.isNotBlank() && value.length <= 16384 && '\u0000' !in value)
        require(snapshotProductCount > 0)
    }
}
internal data class BrowseShortcut(val displayOrder: Int, val displayName: String, val category: BrowseCategory) {
    init { require(displayOrder in 1..8 && displayName.isNotBlank() && displayName.length <= 300 && '\u0000' !in displayName) }
}
internal fun verifyBrowseShortcuts(items: List<BrowseShortcut>): List<BrowseShortcut> {
    require(items.map { it.displayOrder } == (1..8).toList())
    require(items.all { it.category.namespace == BrowseNamespace.OFF_FOOD_GROUP })
    require(items.map { it.category.hash }.distinct().size == 8)
    require(items.map { it.category.value }.distinct().size == 8)
    return items.toList()
}
internal data class BrowseQuery(val category: BrowseCategory, val text: String? = null,
                                val scope: ExplorerScope = ExplorerScope.ALL, val nova: Int? = null,
                                val indiaOnly: Boolean = false) {
    init {
        require(nova == null || nova in 1..4)
        if (text != null) {
            require(text == text.trim())
            ExplorerQuery(text, scope, nova, indiaOnly)
        }
    }
}
internal data class BrowseRequest(val query: BrowseQuery, val afterId: Long? = null, val limit: Int = 20) {
    init { require(limit in 1..50 && (afterId == null || afterId > 0)) }
}
internal object BrowseDestination {
    fun eligible(base: String) = ExplorerDestination.eligible(base) && ScopeOrigin.remote(base) == base
    fun categories(base: String): URL { require(eligible(base)); return URL("$base/browse/categories") }
    fun products(base: String, request: BrowseRequest): URL {
        require(eligible(base))
        val q = request.query
        val fields = mutableListOf("namespace" to q.category.namespace.wire, "category_hash" to q.category.hash,
            "scope" to q.scope.wire, "india_only" to q.indiaOnly.toString(), "limit" to request.limit.toString())
        q.text?.let { fields.add("q" to it) }; q.nova?.let { fields.add("nova" to it.toString()) }
        request.afterId?.let { fields.add("after_id" to it.toString()) }
        return URL("$base/browse/products?" + fields.joinToString("&") { (k,v) -> "$k=${URLEncoder.encode(v, "UTF-8")}" })
    }
}
/** The browse API returns unbounded source names; retain a visibly shortened summary for existing ExplorerItem. */
internal fun browseSummary(text: String?): String? = text?.let {
    require('\u0000' !in it)
    if (it.codePointCount(0, it.length) <= 300) it else it.substring(0, it.offsetByCodePoints(0,299)) + "…"
}
internal data class BrowsePage(val category: BrowseCategory, val items: List<ExplorerItem>,
                               val hasMore: Boolean, val nextAfterId: Long?) {
    fun verify(request: BrowseRequest): BrowsePage {
        require(category == request.query.category && items.size <= request.limit)
        var previous = request.afterId ?: 0L
        for (item in items) {
            require(item.recordId > previous)
            require(request.query.nova == null || item.recordedNova == request.query.nova)
            require(!request.query.indiaOnly || item.indiaTagged == true)
            previous = item.recordId
        }
        if (hasMore) require(items.size == request.limit && nextAfterId == items.last().recordId)
        else require(nextAfterId == null)
        return this
    }
}
/** Main-thread, view-scoped tickets. Reset on destination change or view teardown. */
internal class BrowseState {
    data class ShortcutTicket(val serial: Long, val base: String)
    data class PageTicket(val serial: Long, val base: String, val request: BrowseRequest)
    private var serial = 0L
    private var base: String? = null
    private var query: BrowseQuery? = null
    private var limit = 20
    var shortcutTicket: ShortcutTicket? = null; private set
    var pageTicket: PageTicket? = null; private set
    var shortcuts: List<BrowseShortcut> = emptyList(); private set
    var items: List<ExplorerItem> = emptyList(); private set
    var cursor: Long? = null; private set
    var hasLoaded = false; private set
    val reachedLocalCap get() = cursor != null && items.size + limit > 500
    val canLoadMore get() = pageTicket == null && cursor != null && !reachedLocalCap
    fun resetProducts() { pageTicket = null; query = null; items = emptyList(); cursor = null; hasLoaded = false }
    fun reset() { resetProducts(); base = null; shortcutTicket = null; shortcuts = emptyList() }
    private fun useOrigin(origin: String) {
        require(BrowseDestination.eligible(origin))
        if (base != origin) { reset(); base = origin }
    }
    fun startShortcuts(origin: String): ShortcutTicket {
        useOrigin(origin)
        return ShortcutTicket(++serial, origin).also { shortcutTicket = it }
    }
    fun acceptShortcuts(ticket: ShortcutTicket, rows: List<BrowseShortcut>): Boolean {
        if (shortcutTicket !== ticket) return false
        val verified = verifyBrowseShortcuts(rows)
        if (query != null && shortcuts != verified) resetProducts()
        shortcuts = verified; shortcutTicket = null; return true
    }
    fun failShortcuts(ticket: ShortcutTicket): Boolean {
        if (shortcutTicket !== ticket) return false
        shortcutTicket = null; return true
    }
    fun start(origin: String, q: BrowseQuery, pageSize: Int = 20): PageTicket {
        val request = BrowseRequest(q, limit = pageSize)
        useOrigin(origin); resetProducts(); query = q; limit = pageSize
        return issue(origin, request)
    }
    private fun issue(origin: String, request: BrowseRequest) = PageTicket(++serial, origin, request).also { pageTicket = it }
    fun more(origin: String, q: BrowseQuery): PageTicket? {
        if (base != origin || query != q || !canLoadMore) return null
        return issue(origin, BrowseRequest(q, cursor, limit))
    }
    fun accept(ticket: PageTicket, page: BrowsePage): Boolean {
        if (pageTicket !== ticket) return false
        page.verify(ticket.request); require(items.size + page.items.size <= 500)
        items = items + page.items; cursor = page.nextAfterId; hasLoaded = true; pageTicket = null
        return true
    }
    fun fail(ticket: PageTicket): Boolean {
        if (pageTicket !== ticket) return false
        pageTicket = null; return true
    }
}
