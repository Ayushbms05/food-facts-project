package com.example.foodfact.network

internal class GeneralCatalogueImage private constructor(val record: Long,val gtin: String,val width: Int,val height: Int,val url: String,val productUrl: String,val uploaderCredit: String,bytes: ByteArray) {
    private val body=bytes.copyOf()
    fun jpeg()=body.copyOf()
    companion object {
        const val MAX_BYTES=256*1024
        fun supported(record: Long,gtin: String)=record>0 && Regex("0[0-9]{13}").matches(gtin) && runCatching { ExplorerDetailRequest(record,gtin,false) }.isSuccess
        fun validated(record: Long,gtin: String,key: String,id: Long,revision: Long,width: Long,height: Long,url: String,bytes: ByteArray,size: Long,digest: String,credit: String,licence: String,product: String,notice: String): GeneralCatalogueImage {
            require(supported(record,gtin) && Regex("front_[a-z]{2}").matches(key) && id>0 && revision>0 && width in 1L..400L && height in 1L..400L)
            val code=gtin.substring(1)
            val path=listOf(code.substring(0,3),code.substring(3,6),code.substring(6,9),code.substring(9)).joinToString("/")
            require(url=="https://images.openfoodfacts.org/images/products/$path/$key.$revision.400.jpg")
            require(product=="https://world.openfoodfacts.org/product/$code" && licence==ReviewedImageContract.LICENCE && notice==ReviewedImageContract.NOTICE)
            require(credit.isNotEmpty() && credit.codePointCount(0,credit.length)<=256 && credit==credit.trim())
            require(credit.codePoints().allMatch { cp -> Character.getType(cp) !in listOf(0,13,14,15,16,18,19) && (Character.getType(cp)!=12 || cp==32) })
            require(bytes.size in 1..MAX_BYTES && size==bytes.size.toLong() && Regex("[0-9a-f]{64}").matches(digest) && ReviewedImageContract.sha256(bytes)==digest)
            return GeneralCatalogueImage(record,gtin,width.toInt(),height.toInt(),url,product,credit,bytes)
        }
    }
}

/** Small process-memory cache of detail images. No list prefetch or disk. */
internal object CatalogueThumbnailMemory {
    private data class Entry(val image: GeneralCatalogueImage,val expires: Long)
    private val entries=LinkedHashMap<Pair<Long,String>,Entry>(8,0.75f,true)
    private var origin: String?=null
    @Synchronized fun put(base: String,image: GeneralCatalogueImage) {
        if(origin!=base){ entries.clear();origin=base }
        entries[image.record to image.gtin]=Entry(image,System.nanoTime()+120_000_000_000L)
        while(entries.size>8) entries.remove(entries.keys.first())
    }
    @Synchronized fun get(base: String?,record: Long,gtin: String): GeneralCatalogueImage? {
        if(origin!=base){entries.clear();origin=base;return null}
        val key=record to gtin;val entry=entries[key]?:return null
        if(System.nanoTime()-entry.expires>=0){entries.remove(key);return null}
        return entry.image
    }
    @Synchronized fun clear(){entries.clear();origin=null}
}

/** One automatic attempt per foreground visit; a user may explicitly retry failures. */
internal class DetailPhotoAttempt {
    private var attempted = false
    fun claim(manual: Boolean): Boolean {
        if (attempted && !manual) return false
        attempted = true
        return true
    }
    fun reset() { attempted = false }
}
