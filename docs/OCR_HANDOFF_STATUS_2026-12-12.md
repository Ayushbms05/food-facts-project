# IngrediScope — OCR Handoff Status

**Date:** 12 December 2026  
**Milestone:** I12.5e — Ingredient Localisation Improvements  
**Status:** Implementation and reported device validation completed

## 1. Current implementation

The Android application uses Google ML Kit Latin Text Recognition with custom Kotlin-based ingredient-region localisation.

The OCR workflow includes:

- Camera and gallery image input.
- On-device text recognition.
- Geometry-based ingredient-section detection.
- Handling of qualified ingredient headings.
- Recognition of relevant section boundaries.
- Focused crop-based second-pass OCR.
- Grayscale and mild contrast enhancement.
- Comparison of alternative OCR readings.
- Original full-text preservation.
- Editable ingredient draft.
- Explicit user review before NOVA prediction.

## 2. Latest improvement — I12.5e

The ENO package exposed a heading-localisation issue involving:

`Ingredients (per 5 g Sachet):`

The heading pattern was updated to accept an optional parenthesised qualifier.

The end-heading pattern was also expanded to recognise trademark ownership statements, preventing unrelated trademark text from being included in the ingredient section.

Files changed:

- `mobile/app/src/main/java/com/example/foodfact/util/IngredientRegion.kt`
- `mobile/app/src/test/java/com/example/foodfact/util/IngredientRegionCases.kt`
- `mobile/app/src/test/java/com/example/foodfact/util/IngredientRegionTest.kt`

## 3. Testing and validation

| Validation                             | Status            |
| -------------------------------------- | ----------------- |
| Focused ingredient-region unit tests   | Passed            |
| Complete Android unit-test suite       | Passed            |
| Debug APK build                        | Successful        |
| Android Studio APK generation          | Successful        |
| ENO real-device validation             | Reported accurate |
| Coca-Cola real-device validation       | Reported accurate |
| Sowbhagya Foods real-device validation | Reported accurate |

Ayush reported that the ingredient extraction was accurate on all three tested packages.

These results represent practical validation on three packages. They do not establish universal OCR accuracy or controlled CER/WER improvement.

## 4. Git checkpoint

**Commit:**

`7a429f5 Fix qualified ingredient heading localisation`

**Active branch:**

`feature/ocr-localisation-improvements`

The branch was pushed to GitHub following the branch rename. The previous `feature/ingredient-region-cnn` remote branch was deleted.

The OCR code changes were committed separately from the documentation updates described in this handoff.

## 5. Architecture and integration boundaries

The OCR implementation uses deterministic geometry-based Kotlin logic rather than a newly trained CNN or object detector.

The following components remain unchanged by I12.5e:

- DistilBERT NOVA model.
- FastAPI prediction backend.
- BDA catalogue and data pipeline.
- Room database schema.
- Streaming architecture.
- Backend deployment configuration.

Food photographs are processed locally. Reviewed ingredient text and input type are transmitted only when the user requests NOVA prediction.

## 6. Remaining work

Although the current implementation has passed the reported package tests, further work can improve confidence and generalisation.

Recommended next activities:

1. Expand the OCR benchmark to at least 10 distinct products initially.
2. Collect independently transcribed ingredient references.
3. Preserve unchanged raw OCR and automatically selected ingredient candidates.
4. Evaluate ingredient omissions and irrelevant-text inclusion.
5. Test different packaging layouts, lighting, rotation and small print.
6. Maintain a separate held-out product-group test set.
7. Consider alternative OCR engines or a trained region detector only if benchmark evidence demonstrates a need.

Do not claim universal accuracy or allergen-safety completeness from the current results.

## 7. Related project documentation

| Document                     | Location                                |
| ---------------------------- | --------------------------------------- |
| OCR development history      | `docs/OCR_DEVELOPMENT_REPORT.md`        |
| Android API handover         | `docs/ANDROID_API_HANDOVER.md`          |
| Android implementation guide | `mobile/MOBILE_GUIDE.md`                |
| OCR handoff status           | `docs/OCR_HANDOFF_STATUS_2026-12-12.md` |

## 8. Final handoff statement

The I12.5e ingredient-localisation improvement has been implemented, committed and pushed. Automated Android tests and the debug build succeeded. Ayush subsequently reported accurate real-device ingredient extraction for ENO, Coca-Cola and Sowbhagya Foods.

The next phase should focus on systematic multi-product benchmarking and generalisation rather than introducing another model without supporting evidence.

**Milestone status: Completed — further dataset evaluation recommended.**
