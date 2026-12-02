package com.example.foodfact.util

/** Why a barcode was rejected. The UI turns each one into a friendly message. */
enum class GtinError { EMPTY, NOT_DIGITS, BAD_LENGTH, BAD_CHECK_DIGIT }

sealed interface GtinResult {
    /** [gtin14] is the code left-padded with zeros to 14 characters. */
    data class Valid(val gtin14: String) : GtinResult
    data class Invalid(val error: GtinError) : GtinResult
}

/**
 * Validates GTIN-8, UPC/GTIN-12, GTIN-13 and GTIN-14. Pure Kotlin (no Android) so it is easy to unit test.
 * Barcodes are always Strings: as numbers "0012345" would lose its leading zeros.
 */
object GtinValidator {
    private val VALID_LENGTHS = setOf(8, 12, 13, 14)

    fun validate(input: String): GtinResult {
        // People paste codes like "5 449000 000996" or "5-449000-000996"; ignore spaces and hyphens.
        val code = input.filterNot { it.isWhitespace() || it == '-' }
        if (code.isEmpty()) return GtinResult.Invalid(GtinError.EMPTY)
        if (!code.all { it in '0'..'9' }) return GtinResult.Invalid(GtinError.NOT_DIGITS)
        if (code.length !in VALID_LENGTHS) return GtinResult.Invalid(GtinError.BAD_LENGTH)
        if (code.all { it == '0' } || !hasValidCheckDigit(code)) return GtinResult.Invalid(GtinError.BAD_CHECK_DIGIT)
        return GtinResult.Valid(code.padStart(14, '0'))
    }

    /**
     * GS1 check digit: starting from the digit just left of the check digit, weight digits 3,1,3,1...
     * The sum plus the check digit must be a multiple of 10. Works for every GTIN length.
     */
    fun hasValidCheckDigit(code: String): Boolean {
        val digits = code.map { it - '0' }
        var sum = 0
        for (i in digits.size - 2 downTo 0) {
            val fromRight = digits.size - 2 - i          // 0 for the digit next to the check digit
            sum += digits[i] * (if (fromRight % 2 == 0) 3 else 1)
        }
        return (sum + digits.last()) % 10 == 0
    }
}
