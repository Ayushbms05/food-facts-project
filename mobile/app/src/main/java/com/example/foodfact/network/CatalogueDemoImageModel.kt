package com.example.foodfact.network

/** Only the two reviewed photos, not a general image service. */
internal data class DemoImageSpec(val record: Long,val gtin: String,val key: String,val id: Long,val revision: Long,val width: Int,val height: Int,val size: Int,val digest: String,val url: String) {
    val productUrl: String get() = "https://world.openfoodfacts.org/product/" + gtin.substring(1)
    companion object {
        private val specs = listOf(
            DemoImageSpec(27,"05607047021262","front_pt",7,29,152,400,14785,"3940f110739738d8b419c48457f56b118acc9c9c3639ee71895efe6ed73b82c0","https://images.openfoodfacts.org/images/products/560/704/702/1262/front_pt.29.400.jpg"),
            DemoImageSpec(43,"05000169015285","front_en",1,3,300,400,23854,"986f76ec98df51ec004ca0405a4264a6a807f5d43bf645f3cf71d8c57038bfec","https://images.openfoodfacts.org/images/products/500/016/901/5285/front_en.3.400.jpg")
        )
        fun find(record: Long,gtin: String): DemoImageSpec? = specs.singleOrNull { it.record == record && it.gtin == gtin }
    }
}
internal class CatalogueDemoImage private constructor(bytes: ByteArray,val uploaderCredit: String) {
    private val body=bytes.copyOf()
    fun jpeg()=body.copyOf()
    companion object {
        fun validated(spec: DemoImageSpec,bytes: ByteArray,size: Long,digest: String,credit: String,licence: String,product: String,notice: String): CatalogueDemoImage {
            require(DemoImageSpec.find(spec.record,spec.gtin)==spec)
            require(credit.isNotEmpty() && credit.codePointCount(0,credit.length)<=256 && credit==credit.trim())
            require(credit.codePoints().allMatch { cp -> Character.getType(cp) !in listOf(0,13,14,15,16,18,19) && (Character.getType(cp)!=12 || cp==32) })
            require(licence==ReviewedImageContract.LICENCE && product==spec.productUrl && notice==ReviewedImageContract.NOTICE)
            val copy=bytes.copyOf()
            require(copy.size==spec.size && size==spec.size.toLong() && digest==spec.digest && ReviewedImageContract.sha256(copy)==spec.digest)
            return CatalogueDemoImage(copy,credit)
        }
    }
}
