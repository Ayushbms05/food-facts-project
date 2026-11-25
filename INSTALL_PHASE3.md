# FoodFacts — Phase 3 installation: Room food library + comparison

## Prerequisites
- Phase 2 app already runs and the source package is `com.example.foodfacts`.
- You are at the root of the `food-facts-project` repository, on branch `feature/mobile-app`.
- A clean git working tree or a committed Phase 2 snapshot.
- Android minSdk >= 23. Your project uses API 26, which is compatible.

## 1. Back up and protect your working app
```
git branch --show-current
git status --short
```
If Phase 2 isn't committed, commit the existing changes before installing. Do **not** uninstall your app or clear app storage: existing scan history and OCR notes live in SharedPreferences and this upgrade leaves them alone.

## 2. Extract the ZIP into the repository root
From the `food-facts-project` directory, and assuming the ZIP is in Downloads:
```
unzip -o ~/Downloads/FoodFacts_Phase3_Room_Upgrade.zip -d .
```
If the ZIP is elsewhere, use its actual path. This replaces only the Kotlin files listed in the archive, and adds Room-related Java/Kotlin files and an optional test.

## 3. In `mobile/app/build.gradle.kts`, add the dependencies *inside the existing* dependencies block
```
implementation("androidx.room:room-runtime:2.8.5")
annotationProcessor("androidx.room:room-compiler:2.8.5")
```
Do not delete previous dependencies for Jetpack Compose, ViewModel, Google Code Scanner, or ML Kit Text Recognition. Do not add the same dependency twice. This upgrade uses **Java** entity, DAO and database classes so the Java annotation processor works without adding a KSP plugin. Keep existing Android Gradle plugins and versions.

## 4. Sync/build
Android Studio: File > Sync Project with Gradle Files, then Run the existing app. If needed, run a Gradle build from the `mobile` folder:
```
cd mobile
./gradlew :app:assembleDebug
```
If the build fails, share the **first red compiler/Gradle error** rather than reinstalling or rewriting your project.

## 5. Functional tests
1. From Home tap **Open food library**, then **+ Add a product**.
2. Add `Demo Biscuit A`, ingredients `Wheat flour, sugar, cocoa`, and an optional valid barcode `8902979052405`. Save.
3. Add `Demo Biscuit B`, ingredients `Wheat flour, salt, cocoa`. Save.
4. Select the checkbox on both drafts and tap **Compare (2/2)**. Expect shared `Wheat flour`, `cocoa`; only in A `sugar`; only in B `salt`.
5. Go back, mark one favorite; test search and edit. Close and reopen the app to confirm drafts remain.
6. Use an already saved barcode from History, tap **Add to my product library** to prefill its barcode.
7. In OCR, type a short ingredient list manually into reviewed text, then tap **Create product draft from reviewed text**. This tests integration between screens **without claiming OCR recognition accuracy**.
8. Verify Phase 1 history and Phase 2 OCR notes are preserved.
9. Settings > Clear saved products (after testing) deletes **only** the new Room library, not history or OCR notes.

## What actually changed
- Room + SQLite-backed saved **product drafts**, favorites, edit/delete, search and ingredient comparison.
- Java `@Entity`, `@Dao`, `@Database`; Kotlin repository, ViewModel and Compose UI.
- New data stays on device, off the main thread. Existing barcode history and OCR notes remain in their previous local preference stores.
- No real BDA product lookup or DL NOVA prediction yet. No health or nutrition scoring. A product name/ingredient list entered by the user is **not verified database data**.

## GitHub after the tests pass
```
git status --short
git add mobile/app/src/main/java/ mobile/app/src/test/ mobile/app/build.gradle.kts
git diff --cached --name-only
git commit -m "Add Room saved product library and ingredient comparison"
git push origin feature/mobile-app
```
Only stage the relevant source files and Gradle changes. `.gradle/`, `build/`, `.idea/`, `.venv/`, and `data/` should remain excluded.

## Note
The package structure and application API usage have been statically reviewed, but this generated upgrade has not been built against your Mac's Android Gradle SDK. Your actual Android Studio build is the compatibility check.
