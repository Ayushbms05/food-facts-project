# FoodFacts mobile app – guide

Kotlin + XML layouts (ViewBinding) + Navigation Component + Room. No Compose, no DI framework.

## 1. Setup and commands

- **Open in Android Studio:** `/Users/mayank/AndroidStudioProjects/FOODFACT` (the folder with `settings.gradle.kts`). One module: `:app`, package `com.example.foodfact`.
- Why this project: it is the clean Android Studio project you created. The bundle's Compose app was missing its whole `data/` package, and the `member3-kotlin-xml` branch is a different, online app (Open Food Facts search, login/splash, Retrofit) with no ingredient drafts. So I ported the bundle's *behaviour* (GTIN rules, OCR flow, ingredient comparison) into this project instead of merging either branch.
- Debug build: `./gradlew assembleDebug` → `app/build/outputs/apk/debug/app-debug.apk`
- Unit tests: `./gradlew testDebugUnitTest`
- Device/emulator tests (Room): `./gradlew connectedDebugAndroidTest` (needs a running emulator). If Gradle hangs (it did on a memory-starved Mac), install both APKs and run directly:
  `adb install -r app/build/outputs/apk/debug/app-debug.apk && adb install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk && adb shell am instrument -w com.example.foodfact.test/androidx.test.runner.AndroidJUnitRunner`
  (build the APKs first with `./gradlew assembleDebug assembleDebugAndroidTest`). `adb` is in `~/Library/Android/sdk/platform-tools/`.
- Lint: `./gradlew lintDebug` → `app/build/reports/lint-results-debug.html`
- Camera barcode scanning uses Google's scanner, so the device needs **Google Play services** (use a "Google Play" emulator image). Without it the app says so and manual entry still works.

## 2. File map

```
app/src/main/java/com/example/foodfact/
  MainActivity.kt          the only Activity: toolbar, bottom tabs, NavHost, Back handling
  FoodFactsApp.kt          creates the one database + repository
  data/
    Models.kt              3 Room tables: ScanRecord, OcrNote, SavedProduct (+ source constants)
    AppDatabase.kt         3 DAOs (SQL queries) + the database class
    FoodRepository.kt      the only storage API the ViewModels use
  ui/                      Fragments (screens), ViewModels (screen state), Adapters.kt (RecyclerView rows)
    ScanFragment / ScanViewModel          barcode: camera + manual
    ScanDetailFragment                    one scan (uses HistoryViewModel)
    HistoryFragment / HistoryViewModel    all scans / all OCR notes
    OcrFragment / OcrViewModel            photo -> OCR -> review -> save
    ProductLibraryFragment, ProductEditorFragment, CompareFragment, + ProductViewModels.kt
    HomeFragment (icon dashboard tiles from layout/view_dashboard_card.xml), InsightsFragment, SettingsFragment, StatsAndSettingsViewModels.kt
  util/
    GtinValidator.kt         barcode rules (pure Kotlin)
    IngredientComparison.kt  split + compare ingredient text (pure Kotlin)
    Stats.kt                 numbers for Home/Insights (pure Kotlin)
    OcrRecognizer.kt         ML Kit text recognition
    PhotoFiles.kt            temp camera photo files + FileProvider URI
    UiState.kt, UiExtensions.kt   small helpers (LoadState, UiEvent, dialogs, navigation helpers)
app/src/main/res/  drawable/ (ic_*.xml vector icons - add new icons here and use app:icon="@drawable/ic_name" on a button), layout/ (one XML per screen), navigation/nav_graph.xml, values/strings.xml, menu/, drawable/
app/schemas/       exported Room schema (commit it)
```

**Read these first:** `data/Models.kt` → `data/FoodRepository.kt` → `ui/ScanViewModel.kt` + `ui/ScanFragment.kt` → `ui/ProductViewModels.kt` → `util/GtinValidator.kt` and `util/IngredientComparison.kt`.

## 3. How one click becomes a list update

"Save barcode" on the Scan tab:

1. **XML** `fragment_scan.xml` has `<MaterialButton android:id="@+id/btnSaveBarcode">`.
2. **Fragment** `ScanFragment.onViewCreated` sets `binding.btnSaveBarcode.setOnClickListener { submitTypedBarcode() }` which calls `viewModel.submit(text, EntryMethod.MANUAL)`. If it returns an error, the fragment shows it on the text field.
3. **ViewModel** `ScanViewModel.submit` validates with `GtinValidator`, ignores repeated callbacks, builds a `ScanRecord`, and does `viewModelScope.launch { repository.saveScan(scan) }`.
4. **Repository** `FoodRepository.saveScan` calls `ScanDao.upsert`.
5. **Room** runs the insert on a background thread and returns only when the row is committed. Only then does the ViewModel store `lastScanId` and send "Scan saved".
6. **Update:** `ScanDao.observeAll()` is a `Flow`, so Room re-emits the list. `HistoryViewModel.scans` turns it into a `LoadState`, `HistoryFragment` collects it (`collectFlow`, only while on screen) and `RecordAdapter.submitList` redraws the rows. Home counts and Insights update the same way.

## 4. Camera/gallery → OCR → review → product → comparison

1. **OCR screen** (`OcrFragment`): "Take photo" asks `OcrViewModel.prepareCameraPhoto()` for a temp file in the app cache and launches the system camera (`TakePicture`) with a FileProvider URI. "Choose image" opens the system photo picker. "Take photo" asks for the **CAMERA** permission the first time (declared in the manifest, requested in `OcrFragment.takePhotoWithPermission`): it explains why if you denied once, and if you denied for good it offers a **Settings** shortcut. The photo picker needs no permission. The barcode scanner (Google's) has its own camera access, so the Scan tab asks for nothing.
2. The photo URI/path are saved in the ViewModel's `SavedStateHandle`, so if the screen rotates or Android kills the app while the camera is open, the result is still matched to the right file.
3. `OcrRecognizer` (ML Kit, on-device) reads the text. You can cancel; "no text" and errors are shown. The temp camera photo is deleted afterwards; gallery images are never touched.
4. The recognized text is stored twice: `originalText` (read-only) and `reviewedText` (the editable box). You can also just type text.
5. **Save note** writes an `OcrNote` (the note id is chosen up-front, so retries update the same row). History → OCR notes lists *every* note; tap to reopen.
6. **Create product draft** opens the product editor (always on top of the Saved products screen, so Back returns to the library) with the reviewed text as ingredients. The editor stays open until Room confirms the save; on failure the red message appears above the Save button and you can tap Save again.
7. In **Saved products** tick two products that have ingredients and press **Compare**. `IngredientComparison.compare` splits each text (commas/semicolons outside brackets), ignores case and extra spaces, and `CompareFragment` lists shared / only-in-A / only-in-B. It is plain text comparison – no health score, allergen or NOVA claims.

## 5. Common changes

- **Change a label:** edit the text in `res/values/strings.xml` (every screen uses `@string/...`). Rebuild.
- **Add a field to a product** (e.g. `brand`):
  1. `data/Models.kt`: add `val brand: String = ""` to `SavedProduct`.
  2. `data/AppDatabase.kt`: bump `version = 2` and add a `Migration(1, 2)` (`ALTER TABLE products ADD COLUMN brand TEXT NOT NULL DEFAULT ''`) with `.addMigrations(...)` in `AppDatabase.build`. Never use destructive migration – it deletes users' data. Build once so the new `app/schemas/.../2.json` is generated.
  3. `fragment_product_editor.xml`: add a `TextInputLayout` + `TextInputEditText`.
  4. `ProductEditorViewModel`: add a `brand` state flow, `onBrandChanged`, include it in `snapshot(...)` (dirty check) and in the `SavedProduct(...)` created in `save()`.
  5. `ProductEditorFragment`: bind the field like `editName`.
- **Change comparison rules:** `util/IngredientComparison.kt` – `split` decides what counts as one ingredient, `normalize` decides what counts as equal. Line breaks count as spaces (OCR wraps lines); put a comma between ingredients. Update `IngredientComparisonTest`.
- **Change barcode rules:** `util/GtinValidator.kt` (`VALID_LENGTHS`, check-digit maths) and `GtinValidatorTest`.
- **Change the "recent" window in Insights:** `Stats.RECENT_DAYS`.

## 6. Decisions and limitations (honest list)

- **Not a git repository:** this folder had no `.git`. Nothing was committed/pushed. Namespace is `com.example.foodfact` (the team repo's app used `com.example.foodfacts`); the team repo's Android code lives under `mobile/`. If you copy this into the team repo, fix its root `.gitignore`: change the line `data/` to `/data/`, otherwise the Android `data` package is ignored and missing in a clean checkout (the bundle's missing classes were caused by exactly that). This project's own `.gitignore` has no such rule.
- **Old app data:** the application id changed from the team app's `com.example.foodfacts` to `com.example.foodfact`, so this app installs next to the old one and never sees its data. That (plus the missing source) is why no migration applies.
- **Old storage / migration:** the bundle's old scan/OCR storage classes (`ScanRepository`, `OcrNoteRepository`) were missing, so their stored format could not be established, and no earlier Room database exists for this application id. The schema starts at version 1; no migration is claimed or needed yet. If real users of the old app exist, their old SharedPreferences data is *not* imported.
- **Build fixes vs. the bundle:** Room uses KSP (the bundle used `annotationProcessor`, which cannot process Kotlin); no Compose; all missing data classes now have real implementations.
- **Camera barcode formats:** EAN-13, EAN-8, UPC-A and ITF (GTIN-14). UPC-E is excluded: its compressed 8 digits are not checkable as a GTIN-8. UPC-E can still be typed after expanding to 12 digits.
- **APK size:** the debug APK is ~50 MB because ML Kit's bundled (offline) text-recognition model is inside it.
- **Backend:** BDA product lookup and DL NOVA prediction are **not connected**; Settings says so. No endpoints, schemas or predictions were invented. All local features work offline.
- **Ingredient comparison** is exact text matching after normalization ("sugar" vs "cane sugar" are different). OCR typos must be fixed in the review step.
- **Scans/notes are not capped** (every record stays reachable); the lists are fully scrollable.
- Dirty-draft prompts exist for the product editor and the OCR note screen; the dialog disappears on rotation (press Back again).

## 7. Manual demo script

1. Home shows 0/0/0. Tap **Scan a barcode** → type `5449000000996` → **Save barcode** → "Latest scan" card appears with `05449000000996`. Type `036000291452` → saved as `00036000291452` (leading zero kept). Type `5449000000997` → error about the check digit.
2. Tap the latest-scan card → details → **New product draft with this barcode** → editor opens with the barcode filled. Type a name + ingredients `Water, sugar, flavour (lemon, lime), salt` → **Save product**. Press Back → you land on Saved products.
3. Add a second product with ingredients `SALT, Sugar, milk`. Tick both → **Compare (2/2)** → shared: sugar, salt…, only-in-A / only-in-B lists.
4. **Home → Read an ingredient label**: choose an image with printed text (or take a photo) → text appears; fix a typo → **Save note** → **Create product draft from this text**.
5. Rotate the phone in the editor / OCR screen: text stays. Press Back with unsaved text: you are asked.
6. History tab: toggle **Scans / OCR notes**, open, delete. Insights shows counts. Settings: each **Clear** asks first and reports success afterwards.
7. Close the app completely and reopen: all records are still there.
