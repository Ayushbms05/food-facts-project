package com.example.foodfact.ui

import android.view.LayoutInflater
import android.view.ViewGroup
import androidx.recyclerview.widget.DiffUtil
import androidx.recyclerview.widget.ListAdapter
import androidx.recyclerview.widget.RecyclerView
import com.example.foodfact.R
import com.example.foodfact.databinding.ItemProductBinding
import com.example.foodfact.databinding.ItemRecordBinding
import com.example.foodfact.util.setVisible

/** What one History row shows. Scans and OCR notes are both turned into this simple shape. */
data class RecordRow(val id: String, val title: String, val subtitle: String, val caption: String)

class RecordAdapter(
    private val onOpen: (String) -> Unit,
    private val onDelete: (String) -> Unit
) : ListAdapter<RecordRow, RecordAdapter.Holder>(object : DiffUtil.ItemCallback<RecordRow>() {
    override fun areItemsTheSame(old: RecordRow, new: RecordRow) = old.id == new.id
    override fun areContentsTheSame(old: RecordRow, new: RecordRow) = old == new
}) {
    class Holder(val binding: ItemRecordBinding) : RecyclerView.ViewHolder(binding.root)

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int) =
        Holder(ItemRecordBinding.inflate(LayoutInflater.from(parent.context), parent, false))

    override fun onBindViewHolder(holder: Holder, position: Int) {
        val row = getItem(position)
        with(holder.binding) {
            tvTitle.text = row.title
            tvSubtitle.text = row.subtitle
            tvCaption.text = row.caption
            tvCaption.setVisible(row.caption.isNotEmpty())
            root.setOnClickListener { onOpen(row.id) }
            btnDelete.setOnClickListener { onDelete(row.id) }
        }
    }
}

class ProductAdapter(
    private val onOpen: (ProductRow) -> Unit,
    private val onToggleSelected: (ProductRow) -> Unit,
    private val onToggleFavorite: (ProductRow) -> Unit,
    private val onDelete: (ProductRow) -> Unit
) : ListAdapter<ProductRow, ProductAdapter.Holder>(object : DiffUtil.ItemCallback<ProductRow>() {
    override fun areItemsTheSame(old: ProductRow, new: ProductRow) = old.product.id == new.product.id
    override fun areContentsTheSame(old: ProductRow, new: ProductRow) = old == new
}) {
    class Holder(val binding: ItemProductBinding) : RecyclerView.ViewHolder(binding.root)

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int) =
        Holder(ItemProductBinding.inflate(LayoutInflater.from(parent.context), parent, false))

    override fun onBindViewHolder(holder: Holder, position: Int) {
        val row = getItem(position)
        val product = row.product
        val context = holder.itemView.context
        with(holder.binding) {
            tvName.text = product.name
            tvMeta.text = if (product.gtin14.isEmpty()) context.getString(R.string.product_no_barcode)
            else context.getString(R.string.product_barcode_value, product.gtin14)
            tvMeta.text = "${tvMeta.text}\n${catalogueMetadata(context, product)}"
            tvIngredients.text = product.ingredients.ifBlank { context.getString(R.string.product_no_ingredients) }

            // Only products with ingredient text can be compared.
            val comparable = product.ingredients.isNotBlank()
            cbCompare.isEnabled = comparable
            cbCompare.isChecked = row.selected
            cbCompare.setOnClickListener {
                cbCompare.isChecked = row.selected      // the ViewModel decides; the list re-binds with the real state
                onToggleSelected(row)
            }

            btnFavorite.setImageResource(if (product.favorite) R.drawable.ic_star else R.drawable.ic_star_border)
            btnFavorite.contentDescription = context.getString(
                if (product.favorite) R.string.favorite_remove else R.string.favorite_add
            )
            btnFavorite.setOnClickListener { onToggleFavorite(row) }
            btnDelete.setOnClickListener { onDelete(row) }
            root.setOnClickListener { onOpen(row) }
        }
    }
}
