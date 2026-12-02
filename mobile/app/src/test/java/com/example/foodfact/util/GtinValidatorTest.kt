package com.example.foodfact.util

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class GtinValidatorTest {
    private fun valid(input: String) = (GtinValidator.validate(input) as GtinResult.Valid).gtin14
    private fun error(input: String) = (GtinValidator.validate(input) as GtinResult.Invalid).error

    @Test fun gtin13IsPaddedToFourteenDigits() = assertEquals("05449000000996", valid("5449000000996"))

    @Test fun upcA_keepsItsLeadingZero() {
        // A number type would turn 036000291452 into 36000291452; we keep it a String.
        assertEquals("00036000291452", valid("036000291452"))
    }

    @Test fun gtin8IsPaddedWithManyLeadingZeros() = assertEquals("00000096385074", valid("96385074"))

    @Test fun gtin14IsKeptAsIs() = assertEquals("10012345678902", valid("10012345678902"))

    @Test fun gtin14WithLeadingZerosStaysFourteenLong() {
        val result = valid("00000000123457")
        assertEquals("00000000123457", result)
        assertEquals(14, result.length)
    }

    @Test fun spacesAndHyphensAreIgnored() {
        assertEquals("05449000000996", valid(" 5 449000 000996 "))
        assertEquals("00036000291452", valid("0-36000-29145-2"))
    }

    @Test fun wrongCheckDigitIsRejected() {
        assertEquals(GtinError.BAD_CHECK_DIGIT, error("5449000000997"))
        assertEquals(GtinError.BAD_CHECK_DIGIT, error("036000291453"))
    }

    @Test fun unsupportedLengthsAreRejected() {
        assertEquals(GtinError.BAD_LENGTH, error("123456789"))        // 9 digits
        assertEquals(GtinError.BAD_LENGTH, error("1234567"))          // 7 digits
        assertEquals(GtinError.BAD_LENGTH, error("123456789012345"))  // 15 digits
        assertEquals(GtinError.BAD_LENGTH, error("12345678901"))      // 11 digits
    }

    @Test fun lettersAndSymbolsAreRejected() {
        assertEquals(GtinError.NOT_DIGITS, error("54490000009x6"))
        assertEquals(GtinError.NOT_DIGITS, error("5449000000996."))
    }

    @Test fun emptyInputIsRejected() {
        assertEquals(GtinError.EMPTY, error(""))
        assertEquals(GtinError.EMPTY, error("  - "))
    }

    @Test fun checkDigitHelperMatchesKnownCodes() {
        assertTrue(GtinValidator.hasValidCheckDigit("96385074"))
        assertTrue(GtinValidator.hasValidCheckDigit("036000291452"))
    }
}
