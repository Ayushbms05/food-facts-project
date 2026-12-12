package com.example.foodfact.network

import org.junit.Test
import org.junit.Assert.*

class ExplorerBrowseModelTest {
    private val base = "https://mac.example.ts.net"
    private val other = "https://other.example.ts.net"
    private val cat = BrowseCategory(BrowseNamespace.OFF_FOOD_GROUP, "a".repeat(64), "en:milk-and-dairy-products", 180732)
    private val q = BrowseQuery(cat)
    private fun item(id: Long) = ExplorerItem(id,"05000169015285","Skimmed Milk",null,null,false,false)
    private fun shortcuts() = (1..8).map { BrowseShortcut(it,"Category $it",cat.copy(hash=it.toString().repeat(64),value="en:group-$it")) }
    private fun reject(block: () -> Unit) { try { block(); fail("Expected rejection") } catch (_: IllegalArgumentException) {} }
    @Test fun queryAndIdentity() {
        reject { cat.copy(hash="A".repeat(64)) }; reject { cat.copy(snapshotProductCount=0) }
        reject { cat.copy(value="") }; reject { BrowseQuery(cat,"ab") }; reject { BrowseQuery(cat," milk ") }
        reject { BrowseQuery(cat,nova=5) }; reject { BrowseRequest(q,0) }; reject { BrowseRequest(q,limit=51) }
        BrowseQuery(cat,"milk %_!",ExplorerScope.BRAND,4,true)
        BrowseQuery(cat.copy(namespace=BrowseNamespace.USDA_BRANDED_CATEGORY)); BrowseQuery(cat.copy(namespace=BrowseNamespace.OFF_CATEGORY))
    }
    @Test fun urlsAndOptionalQuery() {
        assertEquals("/browse/categories",BrowseDestination.categories(base).path)
        val u = BrowseDestination.products(base,BrowseRequest(q))
        assertEquals("/browse/products",u.path); assertFalse(u.query.split('&').any { it.startsWith("q=") })
        val f = BrowseDestination.products(base,BrowseRequest(q.copy(text="milk &?%_!",scope=ExplorerScope.BRAND,nova=4,indiaOnly=true),43,2))
        listOf("q=milk+%26%3F%25_%21","scope=brand","nova=4","india_only=true","after_id=43","limit=2","namespace=off_food_group","category_hash=${cat.hash}").forEach { assertTrue(f.query.contains(it)) }
        listOf("http://10.0.2.2:8000","$base/","$base:443","$base.evil.com","$base@evil.com","https://a-.b.ts.net").forEach { reject { BrowseDestination.categories(it) }; reject { BrowseDestination.products(it,BrowseRequest(q)) } }
    }
    @Test fun shortcutContract() {
        val s=shortcuts(); assertEquals(s,verifyBrowseShortcuts(s))
        reject { verifyBrowseShortcuts(s.dropLast(1)) }; reject { verifyBrowseShortcuts(s.reversed()) }
        reject { verifyBrowseShortcuts(s.dropLast(1)+s.last().copy(category=s.first().category)) }
        reject { verifyBrowseShortcuts(s.dropLast(1)+s.last().copy(category=cat.copy(namespace=BrowseNamespace.OFF_CATEGORY))) }
    }
    @Test fun pageIdentityAndCursor() {
        val req=BrowseRequest(q,limit=2)
        BrowsePage(cat,listOf(item(27),item(43)),true,43).verify(req)
        BrowsePage(cat,emptyList(),false,null).verify(req)
        reject { BrowsePage(cat.copy(snapshotProductCount=1),emptyList(),false,null).verify(req) }
        reject { BrowsePage(cat.copy(hash="b".repeat(64)),emptyList(),false,null).verify(req) }
        reject { BrowsePage(cat,listOf(item(0)),false,null).verify(req) }
        reject { BrowsePage(cat,listOf(item(43)),false,null).verify(req.copy(afterId=43)) }
        reject { BrowsePage(cat,listOf(item(43),item(27)),false,null).verify(req) }
        reject { BrowsePage(cat,listOf(item(43),item(43)),false,null).verify(req) }
        reject { BrowsePage(cat,listOf(item(27)),true,27).verify(req) }
        reject { BrowsePage(cat,listOf(item(27),item(43)),true,27).verify(req) }
        reject { BrowsePage(cat,emptyList(),false,43).verify(req) }
    }
    @Test fun filtersNullsAndSummaryBound() {
        val req=BrowseRequest(q.copy(nova=4,indiaOnly=true))
        val x=item(1).copy(recordedNova=4,indiaTagged=true,barcodeConflict=true,productName=null)
        BrowsePage(cat,listOf(x),false,null).verify(req)
        reject { BrowsePage(cat,listOf(x.copy(recordedNova=null)),false,null).verify(req) }
        reject { BrowsePage(cat,listOf(x.copy(indiaTagged=null)),false,null).verify(req) }
        assertNull(browseSummary(null)); assertEquals("",browseSummary("")); assertEquals("milk",browseSummary("milk"))
        assertEquals("😀".repeat(299)+"…",browseSummary("😀".repeat(301)))
    }
    @Test fun paginationRetryAndStaleTickets() {
        val s=BrowseState(); val a=s.start(base,q,2)
        assertTrue(s.accept(a,BrowsePage(cat,listOf(item(27),item(43)),true,43)))
        assertTrue(s.canLoadMore); assertNull(s.more(base,q.copy(nova=4)))
        val b=s.more(base,q)!!; assertNull(s.more(base,q)); assertTrue(s.fail(b)); assertEquals(43L,s.cursor)
        val c=s.more(base,q)!!; assertFalse(s.accept(b,BrowsePage(cat,emptyList(),false,null)))
        assertTrue(s.accept(c,BrowsePage(cat,listOf(item(44)),false,null)))
        assertEquals(listOf(27L,43L,44L),s.items.map { it.recordId }); assertFalse(s.canLoadMore)
        val d=s.start(base,q); val e=s.start(base,q.copy(text="milk")); assertFalse(s.fail(d)); assertTrue(s.pageTicket===e)
        s.reset(); assertFalse(s.accept(e,BrowsePage(cat,emptyList(),false,null))); assertFalse(s.hasLoaded)
    }
    @Test fun shortcutsOriginAndRefresh() {
        val s=BrowseState(); val a=s.startShortcuts(base); val b=s.startShortcuts(base)
        assertFalse(s.acceptShortcuts(a,shortcuts())); assertTrue(s.acceptShortcuts(b,shortcuts()))
        val p=s.start(base,q); val refresh=s.startShortcuts(base); assertTrue(s.failShortcuts(refresh)); assertEquals(8,s.shortcuts.size)
        val refresh2=s.startShortcuts(base); assertTrue(s.acceptShortcuts(refresh2,shortcuts())); assertTrue(s.pageTicket===p)
        val refresh3=s.startShortcuts(base); assertTrue(s.acceptShortcuts(refresh3,shortcuts().map { it.copy(displayName="New ${it.displayOrder}") })); assertNull(s.pageTicket)
        val p2=s.start(base,q); val c=s.startShortcuts(other); assertFalse(s.fail(p2)); assertTrue(s.shortcuts.isEmpty()); assertTrue(s.acceptShortcuts(c,shortcuts()))
    }
    @Test fun localCap() {
        val s=BrowseState(); var t=s.start(base,q,50)
        for(i in 1..10) { val end=i*50L; assertTrue(s.accept(t,BrowsePage(cat,(end-49..end).map { item(it) },true,end))); if(i<10)t=s.more(base,q)!! }
        assertEquals(500,s.items.size); assertTrue(s.reachedLocalCap); assertNull(s.more(base,q))
    }
    @Test fun errorMapping() {
        assertEquals(ExplorerBrowseApi.Result.Problem.DISABLED,ExplorerBrowseApi.problem(503,"category_browse_disabled"))
        assertEquals(ExplorerBrowseApi.Result.Problem.DATABASE,ExplorerBrowseApi.problem(503,"database_unavailable"))
        assertEquals(ExplorerBrowseApi.Result.Problem.TIMEOUT,ExplorerBrowseApi.problem(503,"category_browse_timeout"))
        assertEquals(ExplorerBrowseApi.Result.Problem.NOT_FOUND,ExplorerBrowseApi.problem(404,"category_not_found"))
        assertEquals(ExplorerBrowseApi.Result.Problem.UNEXPECTED,ExplorerBrowseApi.problem(404,"other")); assertEquals(ExplorerBrowseApi.Result.Problem.INVALID,ExplorerBrowseApi.problem(422,null))
        assertEquals(ExplorerBrowseApi.Result.Problem.UNEXPECTED,ExplorerBrowseApi.problem(302,null))
    }
}
