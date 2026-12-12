# FoodFacts Mobile App — Android Development Guide

- **Updated: 12 December 2026**
- **Platform:** Android
- **Technology:** Kotlin + XML layouts + ViewBinding + Navigation Component + Room
**Architecture:** Single Activity, Fragments, ViewModels and Repository pattern  
**OCR:** Google ML Kit Latin Text Recognition + custom ingredient-region localisation

No Jetpack Compose or dependency-injection framework is used.

---

## 1. Setup and commands

### Android Studio

Open the `mobile/` directory of the team repository (the folder containing `settings.gradle.kts`).

The Android module is `:app`, with package:

`com.example.foodfact`

### Build commands

Run commands from the `mobile/` directory.

**Debug APK:**

```bash
./gradlew assembleDebug
```

Output:

`app/build/outputs/apk/debug/app-debug.apk`

**Run all unit tests:**

```bash
./gradlew testDebugUnitTest
```

**Run focused ingredient-region tests:**

```bash
./gradlew testDebugUnitTest --tests "com.example.foodfact.util.IngredientRegionTest"
```

**Device/emulator tests:**

```bash
./gradlew connectedDebugAndroidTest
```

This requires a running emulator or connected Android device.

If Gradle hangs on a memory-constrained Mac, build the APKs first:

```bash
./gradlew assembleDebug assembleDebugAndroidTest
```

Then install and run:

```bash
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb shell am instrument -w com.example.foodfact.test/androidx.test.runner.AndroidJUnitRunner
```

Lint:

```bash
./gradlew lintDebug
```

The report is generated under:

`app/build/reports/lint-results-debug.html`

Camera barcode scanning uses Google's scanner and requires Google Play services. Use a Google Play emulator image when testing.

---

## 2. Project file map

```text
mobile/
│
├── app/
│   ├── build.gradle.kts
│   ├── schemas/
│   │
│   └── src/
│       ├── main/
│       │   ├── java/com/example/foodfact/
│       │   │
│       │   │   ├── MainActivity.kt
│       │   │   ├── FoodFactsApp.kt
│       │   │   │
│       │   │   ├── data/
│       │   │   │   ├── Models.kt
│       │   │   │   ├── AppDatabase.kt
│       │   │   │   └── FoodRepository.kt
│       │   │   │
│       │   │   ├── ui/
│       │   │   │   ├── ScanFragment
│       │   │   │   ├── ScanViewModel
│       │   │   │   ├── ScanDetailFragment
│       │   │   │   ├── HistoryFragment
│       │   │   │   ├── HistoryViewModel
│       │   │   │   ├── OcrFragment
│       │   │   │   ├── OcrViewModel
│       │   │   │   ├── ProductLibraryFragment
│       │   │   │   ├── ProductEditorFragment
│       │   │   │   ├── CompareFragment
│       │   │   │   └── ProductViewModels.kt
│       │   │   │
│       │   │   └── util/
│       │   │       ├── GtinValidator.kt
│       │   │       ├── IngredientComparison.kt
│       │   │       ├── Stats.kt
│       │   │       ├── OcrRecognizer.kt
│       │   │       ├── IngredientRegion.kt
│       │   │       ├── MlKitIngredientRegion.kt
│       │   │       ├── PhotoFiles.kt
│       │   │       ├── UiState.kt
│       │   │       └── UiExtensions.kt
│       │   │
│       │   └── res/
│       │       ├── drawable/
│       │       ├── layout/
│       │       ├── navigation/
│       │       └── values/
│       │
│       ├── test/
│       │   └── java/
│       │
│       └── androidTest/
│
├── gradle/
├── build.gradle.kts
├── settings.gradle.kts
└── gradlew
```

The file map is a functional overview. Individual source files and resources may be added as development continues.

### Important files to understand first

1. `data/Models.kt`
2. `data/FoodRepository.kt`
3. `ui/OcrViewModel.kt`
4. `ui/OcrFragment.kt`
5. `util/OcrRecognizer.kt`
6. `util/IngredientRegion.kt`
7. `util/MlKitIngredientRegion.kt`
8. `util/GtinValidator.kt`

---

## 3. How one click becomes a list update

Example: Save barcode on the Scan tab.

1. **XML:** `fragment_scan.xml` contains the Save Barcode button.
2. **Fragment:** `ScanFragment.onViewCreated()` sets the click listener and calls `viewModel.submit(...)`.
3. **ViewModel:** `ScanViewModel.submit()` validates the barcode, prevents repeated callbacks and creates a `ScanRecord`.
4. **Repository:** `FoodRepository.saveScan()` calls `ScanDao.upsert()`.
5. **Room:** The database saves the record on a background thread.
6. **Update:** `ScanDao.observeAll()` emits the updated list through Flow. `HistoryViewModel` observes it and the History screen updates.

This keeps database operations separate from the UI.

---

## 4. Camera/gallery → OCR → ingredient localisation → review

The OCR workflow is one of the main components of the Android application.

It converts a photograph of a food label into an editable ingredient list.

### 4.1 Image input

The OCR screen is implemented through:

- `OcrFragment.kt`
- `OcrViewModel.kt`
- `PhotoFiles.kt`

The user can:

- Take a photograph using the camera.
- Select an existing image through the system photo picker.
- Cancel an OCR operation.
- Enter ingredients manually if OCR is unavailable.

Camera photographs use temporary files and FileProvider URIs. Temporary camera images are cleaned up after processing. Gallery images are not modified.

The photo URI and processing state are retained through the ViewModel's SavedStateHandle where applicable.

### 4.2 First-pass OCR using Google ML Kit

The image is processed locally using Google ML Kit Latin Text Recognition.

Main implementation:

`util/OcrRecognizer.kt`

ML Kit extracts:

- Recognised text.
- Text blocks.
- Individual lines.
- Bounding boxes and corner coordinates.

The original full-label OCR output is preserved independently from the selected ingredient text.

This is important because food packaging contains much more than ingredients, including:

- Manufacturer information.
- FSSAI details.
- Nutrition tables.
- Storage instructions.
- Marketing text.
- Barcode-related text.

Simply copying all recognised text into the ingredient editor would create unnecessary manual work.

### 4.3 Ingredient-region localisation

Implementation:

- `util/IngredientRegion.kt`
- `util/MlKitIngredientRegion.kt`

The ingredient-region selector uses the spatial information provided by ML Kit.

Its responsibilities include:

1. Identifying an Ingredients heading.
2. Using line coordinates to understand the reading order.
3. Handling moderately rotated text.
4. Selecting the ingredient section rather than the entire label.
5. Retaining relevant ingredient footnotes.
6. Stopping at recognised unrelated section boundaries.
7. Rejecting ambiguous layouts instead of automatically accepting uncertain text.

The selector supports inline ingredient headings and has specialised handling for certain compact layouts.

The December 2026 improvement also supports qualified headings such as:

`Ingredients (per 5 g Sachet):`

It recognises trademark ownership statements as possible section boundaries so unrelated trademark text is not included in the ingredient draft.

The approach is deterministic geometry-based document understanding. It is not a trained CNN or object detector.

### 4.4 Focused second-pass OCR and image enhancement

The application includes an optional focused second-pass OCR workflow.

The process is:

1. Identify the ingredient-region coordinates from the first pass.
2. Calculate a padded crop around the selected region.
3. Clip the crop to the original image boundaries.
4. Resize within configured memory limits.
5. Apply grayscale and mild contrast enhancement.
6. Run ML Kit again on the cropped image.
7. Apply the same ingredient-region selection logic to the second result.
8. Compare the first and second readings.

The enhancement uses the existing ML Kit recognizer rather than introducing a second OCR engine.

The second-pass result is not automatically accepted.

A different reading is offered only when it satisfies conservative comparison checks involving token counts, numeric strings and the permitted number of differing words.

These are candidate-selection heuristics, not calibrated OCR confidence scores.

### 4.5 OCR review interface

The review interface keeps the following information separate:

**Original OCR text**

- Preserves the complete recognised label text.
- Is read-only.
- Can be expanded and collapsed.
- Supports independent scrolling and text selection.

**Ingredient draft**

- Contains the selected ingredient section.
- Can be edited by the user.
- Is the text used for the subsequent review and prediction workflow.

**Enhanced reading**

- Appears when a suitable second-pass alternative is available.
- Can be compared against the current draft.
- Requires an explicit user choice before replacing the draft.

The user can retain the first reading or choose the alternative.

If no suitable alternative exists, the application explains that an enhanced alternative is unavailable instead of inventing a comparison.

Restoring the original full OCR text requires explicit confirmation.

### 4.6 Human review before NOVA prediction

The OCR output is not automatically submitted for prediction.

The user must inspect and confirm the ingredient text.

The application retains explicit review gating:

1. OCR produces an ingredient draft.
2. The user checks the text against the package.
3. The user corrects missing or incorrectly recognised words.
4. The user confirms the review.
5. Only then can the NOVA prediction workflow proceed.

Uncertain or incomplete ingredient extraction should be corrected manually.

OCR recognition and ingredient-region selection do not establish allergen safety or ingredient completeness.

### 4.7 OCR privacy and backend handling

Food images are processed locally on the Android device.

The application does not upload the original food photograph as part of the OCR workflow.

When the user requests NOVA prediction, the reviewed ingredient text and input type are sent to the configured prediction backend.

The existing DistilBERT NOVA model is unchanged by the OCR localisation work.

### 4.8 OCR validation and current status

The following validation was completed by 12 December 2026:

| Validation                       | Result            |
| -------------------------------- | ----------------- |
| Focused IngredientRegionTest     | Passed            |
| Complete Android unit-test suite | Passed            |
| Debug APK build                  | Successful        |
| Android Studio APK generation    | Successful        |
| ENO real-device test             | Reported accurate |
| Coca-Cola real-device test       | Reported accurate |
| Sowbhagya Foods real-device test | Reported accurate |

The three package results were reported by Ayush after testing the updated APK.

The ENO case addressed the qualified ingredient-heading issue. The other two packages provided additional practical validation.

The three successful package tests do not establish universal OCR accuracy. No new controlled CER/WER results were produced for all three packages.

Further benchmark testing with independently transcribed references and unchanged OCR candidates remains recommended.

---

## 5. Camera/gallery → OCR → review → product → comparison

The user can save recognised ingredient text as an OCR note and later create a product draft.

1. The OCR screen allows the user to take a photograph or choose an existing image.
2. `OcrRecognizer` runs ML Kit text recognition.
3. The ingredient-region selector attempts to isolate the ingredient section.
4. The original OCR text remains available separately.
5. The ingredient draft is editable and requires user review.
6. Save Note writes an `OcrNote` to Room.
7. History → OCR notes lists saved notes.
8. Create Product Draft opens the product editor with reviewed text.
9. Saved products can be compared using `IngredientComparison`.

`IngredientComparison.compare()` splits ingredient text on commas and semicolons outside brackets, ignores case and extra spaces, and lists shared and differing ingredients.

This is text comparison only. It does not produce a health score, allergen-safety assessment or NOVA prediction.

---

## 6. Common changes

### Change a label

Edit the relevant string in:

`app/src/main/res/values/strings.xml`

### Add a field to a product

1. Update `data/Models.kt`.
2. Add the appropriate Room migration in `data/AppDatabase.kt`.
3. Update the exported schema.
4. Add the field to the relevant XML layout.
5. Update the ViewModel state and save operation.
6. Update the Fragment binding.

Never use destructive migration for a database containing user data.

### Change ingredient comparison rules

Edit:

`util/IngredientComparison.kt`

Update the corresponding unit tests in the same change.

### Change barcode validation

Edit:

`util/GtinValidator.kt`

Update `GtinValidatorTest`.

### Change OCR ingredient-region selection

Edit:

- `util/IngredientRegion.kt`
- `util/MlKitIngredientRegion.kt`

Add regression tests for the new heading or layout.

Run:

```bash
./gradlew testDebugUnitTest
```

Also test the relevant package images on an actual Android device.

Do not change the original OCR text or manually edit benchmark candidates when evaluating a new selector rule.

---

## 7. Decisions and limitations

- The Android application uses Kotlin and XML rather than Compose.
- The application uses Room for local persistence.
- Google ML Kit Latin Text Recognition is the OCR engine.
- Ingredient-region selection is based on recognised text geometry and deterministic rules.
- The second OCR pass reuses ML Kit.
- The custom selector is not a trained CNN or object detector.
- OCR can still miss small text, additives, percentages, footnotes or unusual ingredient layouts.
- The user must review OCR output before NOVA prediction.
- OCR accuracy on three tested packages is not proof of generalised accuracy.
- The DistilBERT NOVA model is unchanged by the OCR localisation milestone.
- Ingredient comparison is exact text matching after normalisation.
- UPC-E is excluded from the barcode validation rules.
- The bundled ML Kit model contributes to the approximately 50 MB debug APK size.
- No food photographs are uploaded for OCR processing.
- Only reviewed ingredient text and input type are transmitted when the user requests prediction.

---

## 8. Manual demo script

1. Open Home and select Scan a Barcode.
2. Enter `5449000000996` and save it.
3. Verify the normalized barcode is displayed.
4. Enter an invalid check-digit barcode and verify the validation message.
5. Open the OCR screen.
6. Select a food-package photograph or take a new picture.
7. Wait for ML Kit recognition and ingredient-region localisation.
8. Inspect the ingredient draft.
9. Expand the original OCR text and verify that the full label remains available.
10. If an enhanced reading is available, compare it with the current draft.
11. Correct any missing or incorrectly recognised ingredients.
12. Confirm the ingredient review before proceeding to NOVA prediction.
13. Save the OCR note.
14. Create a product draft using the reviewed ingredient text.
15. Save the product and verify it appears in Saved Products.
16. Compare two saved products.
17. Open History and verify the OCR notes and scans are persisted.
18. Rotate the phone and verify that the relevant screen state is retained.
19. Restart the application and verify that saved records remain available.

---

## 9. Latest OCR development checkpoint

**Date:** 12 December 2026  
**Commit:** `7a429f5 Fix qualified ingredient heading localisation`  
**Branch:** `feature/ocr-localisation-improvements`

The latest localisation improvement supports qualified ingredient headings and additional trademark-section boundary wording.

Automated Android unit tests passed, and the debug APK was built successfully.

Ayush reported accurate real-device results for ENO, Coca-Cola and Sowbhagya Foods.

The next priority is a larger paired OCR benchmark covering more products and packaging layouts. A separate trained detector or OCR engine replacement should be considered only if benchmark evidence justifies it.

For detailed implementation history, test methodology and limitations, see:

`docs/OCR_DEVELOPMENT_REPORT.md`
