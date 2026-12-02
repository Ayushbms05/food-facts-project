# IngrediScope — Backend–App Integration

**Living technical report | Revision 0.20 | 3 December 2026 | Remote APK user-confirmed; supervised demonstration launcher prepared**

Repository: `Ayushbms05/food-facts-project`  
Active integration branch: `MADapp`  
Canonical report: `docs/BACKEND_APP_INTEGRATION_REPORT.md`  
Local project: `~/Developer/food-facts-project`  
Android project root: `mobile/`

## 1. Purpose and scope

Connect Member 3's existing Kotlin/XML Android application to the completed BDA catalogue and Deep Learning inference service, preserving its local features and the team's existing project structure. A user should be able to scan a barcode, retrieve available product information, review or manually enter ingredients, and explicitly request a NOVA processing-level prediction. Android must communicate through FastAPI, not directly with PostgreSQL, Spark or the model files.

This report begins at the integration handoff. It does not replace the backend, research, model, streaming or mobile-development reports. Previously completed benchmarks and recovery experiments will not be repeated merely to begin mobile development. I11.2, an optional API-derived synthetic analytics demonstration, was saved in Git but deferred before live execution by the user's decision to prioritize Android. Only feature-specific checks necessary for the integrated app are planned.

## 2. Existing components and evidence

| Component | Current baseline | Evidence/status |
|---|---|---|
| BDA catalogue | PostgreSQL catalogue derived from OFF and curated OFF–USDA data; 4,693,098 accepted OFF records | Prior backend report and supplied logs; record count, not number of distinct barcodes |
| Serving backend | FastAPI 0.3.0, restricted database access, barcode lookup and ingredient prediction | I8 verified in earlier development; not rerun for this report |
| Deep Learning | Existing DistilBERT NOVA 1–4 model, original inference mode, server-side inference | Prior model and backend reports; no retraining planned |
| Streaming analytics | Kafka, Spark Structured Streaming, historical Parquet, PostgreSQL analytics snapshots, Streamlit | Bounded synthetic performance and recovery scope previously verified; separate from mobile serving |
| Startup helper | `src/integration/local_demo.py` | I11.1 user-confirmed operational; individual logs not supplied in that turn |
| Optional integrated synthetic test | `src/integration/test_i11_2_integrated_demo.py` | Prepared and saved; live execution deferred |
| Android | Member 3's standalone MADapp, now relocated to `mobile/` | Successful emulator launch observed; backend connection not yet implemented |

## 3. Architecture and boundaries

```text
Android: Kotlin / XML / Material UI
    Fragments + ViewBinding
          -> ViewModels / StateFlow
          -> proposed HTTP adapter (background IO)
                     | REST / JSON
                     v
               FastAPI 0.3.0
                 /         \
                v           v
       PostgreSQL catalogue  DistilBERT
       Recorded product data  Predicted NOVA

Existing Android local repository -> Room / SQLite
    (scan history, OCR notes, saved products, comparisons)

Separate existing analytics pipeline:
    Explicit synthetic event producer / opt-in event API
      -> Kafka -> Spark Structured Streaming
      -> historical Parquet + PostgreSQL analytics -> Streamlit
```

Barcode lookup and prediction do not require Kafka or Spark to serve a response. Room stores device-local information; the server catalogue supplies recorded product information. The local Insights screen is not the Streamlit analytics dashboard. No automatic real-user telemetry is authorized by this integration. Keep the existing synthetic-only analytics contract separate. A future consent-aware event design would be a new scope decision, not a hidden addition to the mobile app.

## 4. I11.3.1 — Repository consolidation and baseline Android launch (completed)

### 4.1 Original problem

Member 1 and Member 2 used the established root structure with `src/`, `docs/`, `infra/`, `data/` and `mobile/`. Member 3 developed the final Android project separately and committed it directly at the root of `MADapp`. The existing earlier mobile application was local and not tracked in the BDA/DL branch. A direct branch checkout or ordinary merge risked mixing incompatible layouts or overwriting that local app.

The user explicitly requested retaining the original `food-facts-project` folder, the existing Python environments and data, placing Member 3's app directly under `mobile/`, and making future integration changes on `MADapp`. No additional permanent development branch was desired.

### 4.2 Git history and migration

| Checkpoint | Commit | Meaning |
|---|---|---|
| Streaming performance | `4e57692` | Automated streaming pipeline and performance benchmarks |
| Streaming reliability | `ce64654` | Completed bounded fault-recovery verification |
| BDA/DL final pre-mobile checkpoint | `c774aa87273be0435ccbcc90b759caeed6cfdacc` | Startup helper and optional integration demo saved on `feature/bda-dl-integration` |
| Member 3's original Android checkpoint | `38be0f962604e3114b140df48f680a0dd91f09e6` | `MADapp`, message `final app` |
| Unified project checkpoint | `1c47fd8b81c45f76720ef6aaf4121805b15af5ac` | `Unify BDA DL and Android project structure under mobile` |

Migration sequence (historical record; do not repeat):

1. Backed up BDA/DL changes to GitHub; local and remote hashes matched at `c774aa8`.
2. Fetched `origin/MADapp` and created a temporary worktree `~/Developer/food-facts-madapp` on the existing `MADapp` branch.
3. Initial controlled merge stopped with `fatal: refusing to merge unrelated histories`. The attempted command had omitted `--allow-unrelated-histories`; no successful merge occurred in that attempt.
4. Repeated the controlled merge with `--allow-unrelated-histories --no-commit --no-ff -s ours`, restored the tracked BDA/DL tree and imported the complete original Android tree using `git read-tree --prefix=mobile/MADapp/ -u`. The merge strategy was used to explicitly construct a combined tree rather than automatically resolve incompatible paths.
5. After the user requested a single familiar project folder, relocated every tracked Android entry one level up using `git mv`, so `mobile/` became the Android project root. Terminal screenshot confirms: `PASS: Complete Android project preserved.`, `PASS: BDA/DL tracked files unchanged.`, and `PASS: Android project relocated directly into mobile/.` Tree equality checks preserved Android source contents and Git modes at the relocation boundary.
6. Checked Git ignore rules. A hypothetical Kotlin source file was not ignored (exit 1 from `git check-ignore` is normal). The optional blanket-mobile-rule removal printed `No blanket mobile exclusion found.` No additional ignore edit was required by that probe. Local SDK settings, Gradle cache, app build output, checked credentials, data and environments remained ignored as tested.
7. Created local merge commit `1c47fd8` with both original commits as parents. Detached the temporary worktree so `MADapp` could be checked out in the original working directory. The migration plan moved the old app to a separate `~/Developer/mobile-backups/foodfacts-old.XXXXXX/mobile` folder. The exact generated backup path and its contents were not independently supplied; retain that backup and verify it before deleting anything.
8. Switched the original checkout to `MADapp`; supplied `ls -la` output confirms all three existing virtual environment directories, `data/`, `infra/`, source and documentation remain present, with the new Android project directly under `mobile/`.
9. Normal push to `origin MADapp` succeeded, preserving both histories; no force push or modification of `main` or the original BDA/DL branch was required. Opened the relocated app in Android Studio and successfully launched it in the emulator.

### 4.3 Confirmed final Git evidence (2 December 2026)

```text
To https://github.com/Ayushbms05/food-facts-project.git
   38be0f9..1c47fd8  MADapp -> MADapp
## MADapp...origin/MADapp
1c47fd8 (HEAD -> MADapp, origin/MADapp) Unify BDA DL and Android project structure under mobile
```

Following `git fetch origin MADapp`, both `git rev-parse HEAD` and `git rev-parse origin/MADapp` returned:

```text
1c47fd8b81c45f76720ef6aaf4121805b15af5ac
```

The merge parent output was:

```text
38be0f962604e3114b140df48f680a0dd91f09e6 c774aa87273be0435ccbcc90b759caeed6cfdacc
```

Both prior histories, including original authors, dates and commit identifiers, remain reachable. GitHub contributor statistics and activity displays are not independently audited. The original BDA/DL branch is retained at its confirmed checkpoint. The temporary worktree was last observed detached at the same merge commit; no cleanup is required to continue. The clean synchronized status above predates adding this report and any subsequent IDE-generated changes.

### 4.4 Current local project layout

```text
food-facts-project/                # active branch MADapp
├── .venv/                         # local Spark environment, ignored
├── .venv-dashboard/               # local Streamlit environment, ignored
├── .venv-integration/             # local FastAPI / DL environment, ignored
├── data/                         # local datasets/model artifacts, ignored
├── docs/
├── infra/                        # Docker configuration; local secrets ignored
├── mobile/                       # active Android project
│   ├── .idea/                    # inherited IDE files; review generated edits
│   ├── app/
│   ├── gradle/
│   ├── .gitignore
│   ├── build.gradle.kts
│   ├── gradle.properties
│   ├── gradlew
│   ├── gradlew.bat
│   ├── settings.gradle.kts
│   ├── MOBILE_GUIDE.md
│   └── FoodFacts_Project_Report.docx
├── notebooks/
├── notes/
├── src/
├── .gitignore
├── README.md
└── requirements-*.txt
```

Use VS Code for the whole repository and Android Studio for `mobile/`. Both refer to the same active checkout. Existing environments and artifacts were retained in their original paths, not copied to the temporary worktree. Their presence is observed; no new full integrity or runtime test was performed after switching branches. The prior API and streaming results remain valid evidence for their earlier executions.

### 4.5 Android baseline observed

The user supplied an Android Studio screenshot and confirmed the app was working in the emulator. The selected device is Pixel 8 Pro (API number truncated in screenshot). The app renders its FoodFacts home screen, green welcome panel with zero scans, OCR notes and products, four quick-action cards (Scan a barcode, Ingredient OCR, Saved products, History), and bottom navigation. The original screen states that everything stays on the phone. This establishes a successful launch of the relocated standalone application, not successful backend communication or complete testing of all mobile features. No fresh Gradle test/lint logs or OCR accuracy measurements supplied.

## 5. Member 3 Android implementation baseline

Based on `MEMBER3_ANDROID_DEVELOPMENT_HANDOVER.md` (source audit of original MADapp archive at 38be0f9), the existing architecture is Activity/Fragments, XML/ViewBinding, AndroidViewModel/SavedStateHandle/StateFlow, FoodRepository, and Room/SQLite. Preserve the structure rather than replacing the application with a new Activity.

| Setting | Archived configuration |
|---|---|
| Namespace/application ID | `com.example.foodfact` (singular) |
| Module | `:app` |
| SDK | min 24; compile/target 37 |
| Gradle / AGP | 9.6.0 / 9.4.1 |
| Gradle daemon toolchain | Java 25; Java source/target compatibility 11 |
| Persistence | Room 2.8.5, schema v1, KSP |
| Barcode | Google Code Scanner, manual entry |
| OCR | ML Kit Latin text recognition, system camera/photo picker |

These are archived configuration values, not independently measured installed versions on Member 1's Mac. Keep the separate Spark Java 17 configuration. The earlier plural package `com.example.foodfacts` is a different Android application ID; do not rename the active app or assume old local database migration.

Key paths relative to `mobile/app/src/main/java/com/example/foodfact/`:

| File(s) | Role |
|---|---|
| `MainActivity.kt`, `FoodFactsApp.kt` | Navigation shell and application repository |
| `data/Models.kt`, `AppDatabase.kt`, `FoodRepository.kt` | Room entities, DAOs and repository |
| `ui/ScanFragment.kt`, `ScanViewModel.kt`, `ScanDetailFragment.kt` | Camera/manual scan, save and local details |
| `ui/OcrFragment.kt`, `OcrViewModel.kt` | Image selection, OCR, review, notes |
| `ui/ProductLibraryFragment.kt`, `ProductEditorFragment.kt`, `CompareFragment.kt`, `ProductViewModels.kt` | Local product drafts and ingredient comparison |
| `util/GtinValidator.kt`, `OcrRecognizer.kt` | Barcode validation and text recognition |

Other screens: Home, History, Insights and Settings. Layouts under `mobile/app/src/main/res/layout/`; navigation under `res/navigation/nav_graph.xml`. Room stores `scans`, `ocr_notes`, and `products` in `foodfacts.db`; do not change schema casually. If persistent backend fields become necessary, design explicit migration and verify existing user data. Keep API DTOs separate from local entities.

Known gap: existing GTIN validator accepts all-zero inputs according to static handover audit; backend rejects them. Align validator and add focused regression when integrating lookup. The existing scanner saves a local scan, not a server product lookup. No HTTP adapter, backend result screen, NOVA inference call or explicit INTERNET permission was found in the source manifest during the archive audit. Inspect current files/merged manifest before changes. The earlier provisional Kotlin client for the plural package was not installed; it must not be copied blindly into this project.

## 6. Backend integration contract (existing; Android implementation pending)

Source: `docs/ANDROID_API_HANDOVER.md`, API 0.3.0 and `docs/NOVA_INFERENCE_POLICY.json`. Inspect actual API JSON and current Kotlin source before implementing DTOs. No endpoint change required by the current plan.

| Endpoint | HTTP and status | App behavior |
|---|---|---|
| GET `/health` | 200 `ok` | Database readiness, not model readiness |
| GET `/products/{barcode}` | 200 `found` | Display catalogue result and available recorded NOVA |
| | 400 `invalid_barcode` | Correct barcode |
| | 404 `not_found` | No matching local record; offer OCR/manual ingredients |
| | 409 `ambiguous` | Do not select arbitrarily; offer alternate input |
| | 503 `database_unavailable` | Service unavailable, not a missing product |
| | 500 `catalogue_inconsistent` | Report service error |
| POST `/predict` | 200 `predicted` | Display predicted NOVA and model scores |
| | 400 `invalid_ingredients` | Correct ingredients or review state |
| | 400 `needs_review` | Inspect/correct suspicious text; no prediction |
| | 422 `invalid_request` | Fix request format |
| | 503 `model_unavailable` | Prediction unavailable; catalogue lookup may still work |

Transport errors, timeouts and invalid server JSON need distinct failure handling. Decode non-2xx response bodies; do not confuse transport failure with not-found. Avoid indefinite loading, concurrent duplicate submissions and automatic retries of invalid input.

### 6.1 Barcode lookup

Preserve barcode and normalized GTIN-14 as strings, including leading zeroes. Backend accepts nonzero ASCII digit lengths 8/12/13/14 and checks the GS1 check digit. No UPC-E expansion. `found` returns one local record, not proof of correctness of all food attributes. Product and optional comparison metadata can be nullable. Fields ending `_json` are serialized JSON strings or null, not necessarily nested JSON arrays. Preserve missing recorded NOVA as unavailable, not zero, and preserve source attribution. A missing product is not evidence the food does not exist. No automatic prediction on lookup.

### 6.2 Explicit NOVA prediction

Example request for manual input:

```json
{"ingredient_text":"Milk","source":"manual","reviewed":false}
```

OCR uses `source: "ocr"` and `reviewed: true` only after actual user review/confirmation. Backend limit 4000 characters and 256 tokenizer tokens including special tokens. Do not silently truncate, feed comparison-normalized text, or submit raw serialized ingredient JSON. Use reviewed ingredient list; English preferred, arbitrary languages and real-world OCR accuracy not established. The original inference mode is used for the general app; do not expose research adjustments. Show recorded versus predicted NOVA distinctly. Confidence and class probabilities are percentages and model scores, not guarantees, nutritional health scores or safety ratings. No successful prediction UI for withheld or invalid inputs. Preserve the distinction between OCR quality handling and model classification.

### 6.3 Privacy and deployment constraints

Local prototype only: FastAPI bound to `127.0.0.1:8000`; Android emulator on the same Mac uses `http://10.0.2.2:8000`. Use debug-only HTTP allowance and INTERNET permission after reviewing current configuration. Keep release HTTPS policy; no public/LAN exposure, direct database connection or embedded credentials. A physical phone or another laptop needs a separate connectivity decision.

Update existing UI/privacy wording when ingredient text begins leaving the phone for the local backend. Do not upload label photos or log raw ingredients in analytics or debug logs. Local Room backup/retention needs review before real-user deployment. Existing `/scan-events` belongs to the separate synthetic-only event entrypoint, not general mobile serving. No automatic telemetry, personal identifiers, location or real-user scan event collection. No production authentication/deployment or availability SLA claimed.

## 7. Integration roadmap and acceptance criteria

| Step | Implementation scope | Status |
|---|---|---|
| I11.3.1 | Repository consolidation, preservation checks, original app launch, GitHub checkpoint | Complete |
| I11.3.2 | Local debug Android networking and first catalogue lookup | Prepared; live verification pending |
| I11.3.3 | Catalogue lookup refinement and product details/fallback integration | Initial lookup prepared; remaining UI pending |
| I11.3.4 | Connect reviewed OCR and manual ingredient input to existing prediction endpoint | Pending |
| I11.3.5 | Distinct recorded/predicted NOVA results, nullable fields, confidence explanations and fallback paths | Pending |
| I11.3.6 | UI/UX polish, integration settings and privacy text; preserve local app functionality | Pending |
| I11.4 | Focused final end-to-end demonstration, including disconnected-service behavior | Pending |
| I11.5 | Final living reports, reproducible startup instructions and GitHub handover | Pending |

### 7.1 Next step: I11.3.2 (planned, not executed)

From the original project root, start existing PostgreSQL if stopped (Docker Desktop must be running); use the existing Compose service, not a new database. If FastAPI is already active, reuse it. Otherwise:

```bash
cd ~/Developer/food-facts-project
docker compose -f infra/compose.yaml start --wait --wait-timeout 180 postgres
.venv-integration/bin/python -m src.integration.local_demo api
```

The verified alternative launch is `.venv-integration/bin/python -m uvicorn src.integration.food_api:app --host 127.0.0.1 --port 8000`. Keep server in foreground. Open `http://10.0.2.2:8000/health` and `http://10.0.2.2:8000/products/00000105000011` in emulator browser to establish host reachability. Browser connectivity does not establish app permission or network security configuration; verify those when implementing the client. No Kafka, Spark or Streamlit launch is needed for these serving features.

Obtain current app source files (manifest, Gradle, app/repository, scan and OCR ViewModels/Fragments and layouts) before choosing the smallest compatible networking/UI changes. Avoid broad rewrites, package changes, schema changes and new dependencies unless justified. Run a focused app build and verify actual app API calls, not only browser requests. No new Android integration code has been created in this report revision.

### 7.2 Focused future acceptance examples (not observed Android results)

| Input | Expected backend behavior / app handling |
|---|---|
| `00000105000011` | Found; recorded NOVA 1 |
| `000105000011` | Alias of the first barcode, same normalized key |
| `00000105000059` | Found; recorded NOVA unavailable |
| `00059527070430` | Ambiguous (two matching rows); no arbitrary selection |
| `99999999990017` | Not found in existing snapshot; OCR/manual fallback |
| `abc123` or all-zero barcode | Invalid; reject clearly (local validation can prevent request) |
| Manual `Milk` | Predicted NOVA 1; historical backend score 96.84%, not a new mobile measurement |
| Reviewed OCR `Milk` | Prediction accepted |
| Unreviewed OCR `Milk` | Do not submit from app; server rejects unreviewed OCR |
| Reviewed OCR `aoa` | Needs review; no prediction |
| Backend unreachable | Clear connection error; no false not-found or prediction |

Use fixtures from existing Android API handover, not newly fabricated catalogue results. Preserve local history and saved products; exercise existing functionality affected by changes. No repeat of earlier full-scale BDA/DL benchmarks is needed.

## 8. Git workflow from now on

Work only from `~/Developer/food-facts-project` on `MADapp` for the agreed integration scope. Open Android Studio using:

```bash
open -a "Android Studio" "$HOME/Developer/food-facts-project/mobile"
```

At meaningful checkpoints, inspect `git status -sb`, review exact diffs, stage explicitly intended source/resource/report files, commit and `git push origin MADapp`. Verify local and remote hashes after fetching. No force push, no direct main merge, no indiscriminate staging of IDE/build output or secrets. Member 3's tracked IDE metadata is inherited; review rather than silently deleting it. Keep `mobile/local.properties`, `.gradle/`, build outputs, virtual environments, data and `infra/.env*` credentials excluded as applicable. The earlier path checks are scoped, not an exhaustive secret audit. Do not delete the temporary worktree or old app backup until their contents and usefulness are reviewed.

The report is a documentation-only addition after checkpoint `1c47fd8`; it has not yet been copied or committed by the user at authoring time. A separate documentation commit is optional; otherwise include it with the first verified Android networking checkpoint. Inspect any Android Studio changes before staging.

## 9. Evidence sources and limitations

- User terminal transcripts, 2 December 2026: branch fetch, relocation PASS output, ignore checks, merge parents, original checkout directory listing, successful normal push and matching remote/local hashes.
- User Android Studio screenshot and confirmation: standalone app running on Pixel 8 Pro emulator. No independent device or backend access in report authoring.
- `MEMBER3_ANDROID_DEVELOPMENT_HANDOVER.md`: archive audit, source map, known gaps and author-reported prior tests; no independent new execution of those tests.
- `docs/ANDROID_API_HANDOVER.md`: exact existing local API contract and prior fixtures. Its older branch suggestion is superseded by the agreed `MADapp` workflow.
- `docs/BACKEND_DEVELOPMENT_REPORT.md` revision 0.21: earlier serving and catalogue results.
- `docs/STREAMING_PIPELINE_REPORT.md` revision 0.27: earlier synthetic streaming results and optional integration demo preparation; branch and mobile-status statements reflect that report's historical scope.
- `docs/NOVA_INFERENCE_POLICY.json` version 1.0: original inference mode and research restrictions.

Decisions: retain one active directory and the existing MADapp branch at the user's request; use a temporary worktree for safe consolidation; preserve Room, API and model architecture; defer optional I11.2 and real-user telemetry. Still unverified: exact old-app backup location, complete runtime state after checkout, current actual API responses from the emulator, network adapter, all integrated UI behavior and final end-to-end demonstration. No new performance, accuracy or reliability result is claimed.

## 10. Revision history

| Revision | Date | Change |
|---|---|---|
| 0.1 | 2026-12-02 | Established separate integration report; recorded controlled repository consolidation, unrelated-histories fix, file-preservation checks, original working-directory restoration, emulator launch and verified GitHub checkpoint `1c47fd8`; documented existing API contract and next integration steps. |
| 0.2 | 2026-12-02 | Prepared debug-only catalogue lookup integrated with existing Scan screen, all-zero barcode fix and safe installer; live Android build and HTTP verification pending at that revision. |
| 0.3 | 2026-12-02 | Recorded live catalogue HTTP outcomes and screenshot; direct lookup independent of Room prepared; planned combined MAD/BDA/DL features. |
| 0.4 | 2026-12-02 | Verified direct manual lookup and local scan history from emulator; prepared explicit manual/reviewed OCR prediction. |
| 0.5 | 2026-12-02 | Recorded live Android manual prediction; checkpoint for verified barcode search and ingredient analysis. |
| 0.6 | 2026-12-02 | Prepared direct catalogue-to-AI navigation with bounded text prefill and missing/ambiguous product fallback; live checks pending. |
| 0.7 | 2026-12-02 | Recorded live catalogue-to-AI prediction and prepared optional catalogue product saving using existing Room schema. |
| 0.8 | 2026-12-02 | Recorded catalogue save/comparison; prepared explicit Room v1 to v2 migration for optional saved AI analysis. |

Maintain this canonical Markdown file as implementation progresses. Add actual commands, source paths, failures, corrections, observed outputs, limitations and commit hashes after each completed step. Clearly separate prepared changes from verified live results. Preserve previous revisions in Git history.

## 11. I11.3.2 — First local Android catalogue lookup (prepared, 2 December 2026)

The user requested proceeding directly with Android integration. The first change is a real user-facing feature rather than another synthetic demonstration: scan or type a barcode using the existing workflow, save it in Room, then tap **Look up food product** under Latest scan. A local HTTP GET requests the existing catalogue; a small inline result panel displays the product name, brand, ingredients (English preferred), and recorded NOVA or unavailable. No automatic inference, new Room fields, or analytics submission. The user explicitly initiates the lookup, and only the GTIN is sent. Home and Settings copy is corrected so it no longer claims all information always stays on-device. The result is view-local, not cached or persisted; leaving the view cancels the UI job and a new latest scan clears the result. The current offline history, scanner, OCR and draft operations remain in place. All-zero codes are rejected locally, reusing the existing invalid-check-digit error category with clarified UI wording.

### 11.1 Source and installation

Pinned remote source inspected: unified commit `1c47fd8b81c45f76720ef6aaf4121805b15af5ac`, `mobile/app/src/main/java/com/example/foodfact/ui/ScanFragment.kt`, `ScanViewModel.kt`, `util/GtinValidator.kt`, `util/UiExtensions.kt`, `mobile/app/src/main/res/layout/fragment_scan.xml`, `values/strings.xml`, navigation graph, main manifest and Gradle app configuration. Existing coroutine/lifecycle dependencies and ViewBinding suffice; no library or toolchain upgrades. Direct container repository download was unavailable, so use a guarded installer with anchored edits, verifying affected tracked source bytes against the pinned Git baseline on the user's Mac; do not replace entire existing screens. The installer checks branch, ancestry, existing targets, exact anchors and previous report bytes if present, before modifying anything. It neither stages nor commits files. If an affected tracked file has local changes, stop rather than overwriting them. It does not alter the main manifest, Gradle, database, backend, model, Kafka or Spark.

Files: add `mobile/app/src/main/java/com/example/foodfact/network/CatalogueApi.kt`, `ui/CatalogueLookupPanel.kt` relative to the same package, `mobile/app/src/main/res/values/catalogue_strings.xml`, `mobile/app/src/debug/AndroidManifest.xml`, `mobile/app/src/debug/res/xml/foodfacts_debug_network.xml`; modify existing `ui/ScanFragment.kt`, `util/GtinValidator.kt`, `res/layout/fragment_scan.xml`, and `res/values/strings.xml`. Update this report. No new dependencies. App package remains `com.example.foodfact`.

### 11.2 Network and error handling

Debug-only Internet and local-network permission; debug-only network security configuration permits cleartext solely to `10.0.2.2`. Lookup panel hidden in non-debug builds; no public endpoint or release configuration added. On Android 17/API 37 or later, the user is prompted for local network access if missing, and must tap again after granting. Denial leaves offline features usable. Existing target SDK 37 retained. API bound to Mac loopback `127.0.0.1:8000`; emulator alias `10.0.2.2:8000`. No change to database bind or credentials. HttpURLConnection without proxy or redirects, 5 s connection timeout, 10 s per-read timeout (not a total wall-clock deadline), bounded response text, no explicit automatic retry or raw response logging. Blocking I/O on Dispatchers.IO; view lifecycle cancellation prevents stale results from being rendered but need not abort underlying blocking socket immediately. New lookup disabled while pending; scan change invalidates the old result. Decode matching HTTP/status pairs, distinguish not_found, ambiguous, invalid, database unavailable, inconsistent catalogue, connection failure, timeout and unexpected response. Require normalized GTIN, one matching row and valid nullable recorded NOVA for a found response. No health score or allergen guarantee. In the first increment, fallback text directs the user to existing OCR; direct navigation, result details and prediction remain future work. Existing local Room data not deleted.

References: https://developer.android.com/studio/run/emulator-networking-address ; https://developer.android.com/privacy-and-security/security-config ; https://developer.android.com/privacy-and-security/local-network-permission ; `docs/ANDROID_API_HANDOVER.md`.

### 11.3 Focused live verification (pending)

From repository root on MADapp, use the existing PostgreSQL container and existing launcher:

```bash
docker compose -f infra/compose.yaml start --wait --wait-timeout 180 postgres
.venv-integration/bin/python -m src.integration.local_demo api
```

If FastAPI is already active, reuse it. Open the existing mobile project and Run the app on the Pixel emulator. Type `00000105000011`, save, tap lookup, grant local-network permission if asked, then tap again. Expected name Chamomile Herbal Tea, recorded NOVA 1; exact current optional fields depend on live response. A second useful check: `00000105000059` returns found with unavailable recorded NOVA, or `99999999990017` shows locally missing. Verify local history remains present. No additional Kafka/Spark/Streamlit or benchmark required. After actual results, update report, review exact changes, and commit to MADapp. Android build and real HTTP requests remain unverified in authoring environment; New XML well-formed; installer Python syntax and simulated Git-repository application, changed-source refusal, repeat-install refusal and no-staging checks passed. CatalogueApi compiled against Kotlin coroutines and minimal JSON API stubs (not Android runtime or actual JSON parser verification); Android UI/manifest merge, Gradle build and live requests remain pending, not a live app PASS. Next: connect reviewed OCR/manual ingredients to POST /predict and refine result screens, after actual catalogue lookup works.


## 12. I11.3.2 live verification and I11.3.3 direct search (2 December 2026)

The user confirmed successful Android build and catalogue calls. PostgreSQL healthy; FastAPI process 8897 loaded DistilBERT on Apple MPS and served on 127.0.0.1:8000. Observed HTTP outcomes: 00000105000011 -> 200, 99999999990017 -> 404, 00059527070430 -> 409, 00000105000059 -> 200. Emulator screenshot for the last fixture shows Linden Flowers Tea, brand Lagg’s, recorded processing group unavailable, ingredients LINDEN FLOWERS. The other HTTP status observations do not independently verify every UI message. No mobile prediction request yet.

User rejected compulsory Save barcode then Look up food product. Keep Room for MAD local history, saved products, notes, favourites and comparison, but it must not be a prerequisite for BDA retrieval. In debug builds the camera acceptance and manual Search product action now publish a validated lookup request before Room history persistence. Existing camera duplicate suppression and save concurrency checks remain. A view-lifetime panel consumes the request, handles permission and searches without a second button; retry on service/network errors, no new history write on retry. Successful permission grant starts the request. The result displays the requested GTIN independently of Room; the previous Latest scan card is hidden in debug (history and product library still available); release retains local-only save and latest card. Local save failures continue to report separately. No new database schema, backend or networking dependencies. Existing catalogue response parsing and debug restriction retained. Results are view-local; view recreation/revisiting may issue a fresh GET for the last accepted request retained in the ViewModel; not a persistent product cache. On leaving the view, UI coroutine cancelled; blocking HTTP may finish in background. No real-user telemetry or automatic ingredient submission.

Combined project plan: MAD camera scanning, manual entry, ML Kit OCR with review, Room history/favourites/saved products, search/edit/delete, comparison, local insights, Material UI/navigation and network/error handling; BDA Spark curated catalogue through FastAPI, separate Kafka/Spark/Streamlit synthetic analytics, source-aware product retrieval; DL explicit manual/reviewed OCR prediction and separate recorded/predicted NOVA display. Next add direct ingredient fallback and optional save-from-result with prefilled fields, then prediction and UI polish. Offline access to complete fetched results requires later persistence; current Room scan history is only barcode metadata. Do not claim complete offline catalogue or live mobile Kafka analytics.

Prepared guarded incremental installer apply_i11_3_3.py checks exact expected v0.2 files (reconstructed against original Git baseline), untouched ScanViewModel, report bytes and branch, refuses local changes/staged targets, validates XML and writes atomically per file. No commit/push. Live Gradle build and direct lookup behavior pending. Test manual known product with one Search product tap, unknown/ambiguous/no NOVA, camera when available, history and backend unavailable. Do not repeat streaming benchmarks.

## 13. I11.3.3 live verification and I11.3.4 Android DL integration (2 December 2026)

User confirmed direct search fixed. Emulator screenshots show a single Search product button, result for GTIN 00000105000059 (Linden Flowers Tea, Lagg’s, recorded NOVA unavailable, LINDEN FLOWERS.) and the automatically recorded 23:17 local scan in History, with earlier scans preserved. No separate save action required. This verifies the manual search path and Room history on the emulator; actual camera-triggered lookup remains to be exercised. No new timing or model-accuracy claims. Architecture remains Kotlin, XML, ViewBinding, Fragments, ViewModel, coroutines and Room; no Jetpack Compose migration.

I11.3.4: integrate explicit ingredient inference in the existing Ingredient OCR screen. Preserve camera/gallery ML Kit, editable text, optional note saving and product drafts. Add an XML prediction section directly below reviewed text, with an explicit checkbox confirming review and transmission, Predict NOVA button, loading and result/error states. Manual text goes as source=manual, reviewed=false; image-derived text (including edits or reopened OCR notes) goes as source=ocr, reviewed=true after user checks the confirmation. Text sourced from any existing OCR capture is conservatively treated as OCR. No save required. No photo upload. No raw-text logging or analytics events. Ingredient text is sent to the loopback FastAPI through emulator 10.0.2.2:8000 only on explicit tap in debuggable builds. Reuse debug manifest and local network security configuration; API 37 permission flow requests access when needed, then requires another explicit prediction tap. Release retains offline note/draft functionality. No changes to backend, model weights, database schema, Gradle dependencies or existing scanner.

PredictionApi validates HTTP status and JSON status, source, original prediction mode, model, class range, label, finite 0–100 percentage scores, approximate normalization and consistency with winning class. Handles invalid_ingredients, needs_review, invalid_request, model_unavailable, timeout, connection and unexpected response separately. Backend retains 4000-character and 256-token policy; no silent truncation. View-lifetime PredictionPanel cancels/invalidate results on text/source changes, unchecking confirmation or OCR reading; no automatic repeat on rotation, results not persisted. A cancelled UI coroutine does not guarantee an already-sent HTTP request stops. Scores are model confidence, not correctness guarantees, nutritional scores or a replacement for recorded NOVA. Existing note saving stays optional and independent. Direct catalogue-to-ingredient navigation, richer product details, saved catalogue products, and professional UI remain future steps.

Implementation prepared as apply_i11_3_4.py; requires exact original OCR source/layout/ViewModel at 1c47fd8 and exact v0.3 settings strings/report (reconstructed from prior patches), branch MADapp; refuses unexpected edits, affected staged files or existing new paths; XML checked before writes. No staging or push. Actual Gradle build, manual and photo-derived inference, runtime UI and HTTP checks pending. Acceptance: Home → Ingredient OCR → type Milk → confirm → Predict NOVA (expected NOVA 1, previous backend fixture confidence 96.84%, not a newly observed result). Check suspicious OCR text aoa on actual OCR-derived input with review, no prediction expected; verify edit clears result; optional real photo review via camera/gallery; no note save required. Keep PostgreSQL/FastAPI running. No Spark/Kafka/Streamlit regression required.

## 14. I11.3.4 — Live manual prediction verification (2 December 2026)

User confirmed the modified application works. Emulator screenshot shows the reviewed ingredient text `Sugar, glucose syrup, artificial flavours, emulsifiers, artificial colours`, checked review confirmation, and the prediction result rendered in the existing Ingredient OCR screen. Observed result: predicted NOVA 4, model confidence 99.01%; class scores NOVA 1 0.19%, NOVA 2 0.19%, NOVA 3 0.61%, NOVA 4 99.01% (sum 100.00%). This is an observed Android result, not model accuracy or a new evaluation dataset. No separate POST terminal transcript supplied for this result. No claim of camera/gallery OCR-to-prediction verification yet. Manual barcode lookup and history were already verified in section 13; camera barcode path remains pending. The API launch showed model loaded on MPS, and earlier GET responses 200, 404, 409 and 200 as documented in section 12.

Product UX decision: results must not require a local save. Keep Room for automatic scan history and genuinely useful optional features. Current Save note persists text only, not inference output; Create product draft is a local manual-product editor, not a PostgreSQL insert. Plan to turn these into useful optional saved analyses and custom products, integrate catalogue-backed saving/favourites/comparison and separate recorded/predicted NOVA. Continue Kotlin + XML, not Compose. Prioritize functionality before final visual redesign. No changes to existing backend, Spark, Kafka or DL weights; no real-user analytics telemetry.

Checkpoint: prepare report v0.5 and commit the verified I11.3.2–4 source changes with this report on MADapp. Last confirmed remote merge commit at authoring is 1c47fd8; the new checkpoint hash and push are pending user execution. Inspect staged paths; do not include credentials, local.properties, IDE-generated changes or build output. Next I11.3.5 links the catalogue result to the ingredient analysis screen with prefilled text and explicit review; no automatic prediction or required save.

## 15. I11.3.5 — Link barcode retrieval and AI analysis (prepared)

The catalogue lookup result offers **Analyze ingredients with AI** for a found product with nonblank ingredient text up to 4000 characters. It opens the existing Ingredient OCR screen via the Navigation component and pre-fills editable text. No automatic POST, no mandatory save, no automatic product creation and no new Room fields. Existing review checkbox and explicit Predict NOVA action remain required. Catalogue-derived text is classified as manual input under the existing API contract, which supports manual and OCR only; a local notice distinguishes its origin. If ingredients are missing or exceed the backend character cap, the action opens an empty editor for a reviewed manual or photo input; no silent truncation. Not-found and ambiguous responses also offer this blank fallback; no arbitrary matching record selected. Connection/database failures remain distinct and retain the existing retry behavior. No implication that the product has a predicted group until the user explicitly requests and receives inference.

Implementation: update CatalogueLookupPanel.kt, fragment_scan.xml, catalogue_strings.xml, nav_graph.xml, OcrViewModel.kt, OcrFragment.kt, fragment_ocr.xml and prediction_strings.xml. New button is reset for each accepted search and while retrying, and cleared when leaving the view. Prefill is the SavedStateHandle default for a new note session only; existing notes/restored edits take precedence. Existing source handling, photo recognition, validation, confirmation and view-scoped results remain unchanged. Barcode result retains recorded NOVA; prediction appears independently in the existing analysis screen. No change to FastAPI, catalogue, Spark/Kafka, model, dependencies or network config. No persisted analysis or product association yet; current optional notes/drafts unchanged, including existing discard-unsaved-text behavior. Later increments will improve saving, history and product detail presentation.

Apply guarded installer after checkpoint v0.5 is committed, using original repo and MADapp branch. Verifies exact expected previous source derived from baseline 1c47fd8 and earlier installers, clean affected paths, and report v0.5 before writing. Existing unrelated edits are not staged. Prepared code and offline checks do not establish Gradle compilation or Android runtime success. Acceptance: search 00000105000059; tap Analyze ingredients with AI; verify LINDEN FLOWERS. prefilled and confirmation unchecked; review and explicitly Predict NOVA (actual model result to be recorded, no hardcoded class). Then search 99999999990017; fallback opens empty editor. Ambiguous 00059527070430 likewise opens empty editor. No automatic POST or note save. Check edit clears prediction. No separate benchmark required.

## 16. I11.3.5 live found-product verification and I11.3.6a optional catalogue saving (2 December 2026)

User confirmed both screens are connected. Screenshot shows catalogue-prefilled `LINDEN FLOWERS.` in Ingredient OCR, explicit review checked, predicted NOVA 1 with confidence 98.58%; displayed class scores 98.58%, 0.83%, 0.46%, 0.12% for groups 1–4 (rounding explains 99.99% sum). Earlier catalogue lookup for Linden Flowers Tea had recorded NOVA unavailable. These are observed prediction outputs, not accuracy. Found-product navigation and manual reviewed prediction verified; missing/ambiguous fallback, physical camera and photo OCR paths still require direct evidence. The v0.5 push was instructed but its actual hash has not been supplied. Last confirmed remote hash remains 1c47fd8.

I11.3.6a design: add an optional Save to my products action only for a successful catalogue response, using existing Room SavedProduct, FoodRepository and FoodFactsApp from original checkpoint 1c47fd8. Save name, GTIN-14 and ingredients locally using ProductSource.BARCODE; a missing name is labelled by its barcode. Stable namespace-derived UUID and process-local mutex prevent repeated catalogue saves creating another copy through this action; existing copies are not overwritten, including edits/favourite status. Separate manually created products may share a GTIN. Show success only after repository write returns, or an existing copy is found; errors do not block lookup or prediction. Provide Open saved products action to existing library. New lookup clears previous save action/status and cancels view-local save job; cancellation may occur after a database commit, so repeat is safe within the catalogue-save identity. No new dependencies or schema migration, no uploads or automatic save. Existing saved products remain intact. Current schema cannot hold brand, recorded NOVA, predicted NOVA, confidence or model scores; do not claim these fields are saved. A separate explicit non-destructive migration and UI integration will handle complete analysis records and metadata in a subsequent increment. Existing comparison is ingredient-based, not NOVA comparison.

Installer checks prior generated source byte-for-byte and report v0.6, branch MADapp, original commit ancestry, no staged affected paths, unchanged original storage classes, and no symlinks; refuses unexpected edits. No staging/commit/push. Offline verification passed: installer simulation, source-change/repeat refusal, valid resource and layout XML, no staging; Kotlin helper compiled and passed in-memory repository tests for stable IDs, repeated and concurrent saves, edits/favourite preservation, write failure and invalid all-zero ID. These fixture tests are not a real Room or Android build. Live check: search two found products, save each, verify both appear in library, favourite one and compare when both have ingredients, repeat save and confirm no new copy or lost favourite. Keep Room data, no uninstall or clear. Actual Android build/live verification pending. No changes to Python backend, model, Kafka or Spark; no automatic mobile telemetry.

## 17. I11.3.6a live saving/comparison and I11.3.6b saved AI analyses (prepared)

User confirmed successful saving and comparison. Emulator screenshot shows Chamomile Herbal Tea vs Linden Flowers Tea, shared ingredients 0, CHAMOMILE FLOWERS only in the first product and LINDEN FLOWERS only in the second. No claim of independently verifying favourite preservation, repeated-save behavior, or offline reopening from this screenshot. Latest confirmed remote checkpoint remains 1c47fd8; previous v0.5 push was requested but its result not supplied.

I11.3.6b extends existing ocr_notes table using Room schema version 2 and an explicit non-destructive Migration(1,2). Nine nullable columns hold predicted group, model confidence, four class scores, API input source, model identifier and prediction timestamp. Existing rows retain all original data and NULL prediction fields. Scans/products tables unchanged. No destructive fallback, no clearing or reinstalling app. Room/KSP should export schema 2.json on local build; retain 1.json and stage the generated 2.json only after successful build.

The existing optional note button becomes Save analysis when a valid fresh result matches the currently reviewed text and input type; no requirement to save before inference. Otherwise Save text only (or Save changes for a matching previously stored result). The same note ID is reused. Saved results are read from Room and shown separately as prior predictions when reopening through History / OCR notes, even with server stopped; no implicit API request. Editing ingredient text invalidates the fresh prediction and hides the previous prediction; explicitly saving changed text without a new result clears the old prediction fields, not the other records. Existing stored prediction is preserved for unchanged text and original/source when saving without a fresh inference. Snapshot validation rejects incomplete/non-finite/inconsistent scores. The stored note is not associated with a catalogue product ID yet; saved products still do not store NOVA/brand. Model scores are not health scores or accuracy. No new dependencies, no backend changes or telemetry. Raw note/draft options retained for legacy/custom use; later UI polish can de-emphasize them.

Apply guarded installer on MADapp after v0.7. Checks exact affected sources against pinned original and prior patches, report version, staged paths and symlinks. Offline tests are limited to installer simulation, XML, Kotlin snapshot helper and SQLite migration SQL fixture; not a real Android Room migration or Gradle build. Live acceptance: update installed app without uninstalling, confirm existing scans/products remain, predict reviewed ingredients, save analysis, reopen through History / OCR notes; verify exact saved result with FastAPI stopped; edit text and ensure stale result hidden; deletion remains existing note deletion. No repeated BDA benchmarks needed.

### Installer correction — I11.3.6b

The first installer stopped at the Models.kt patch anchor before any source write. The corrected installer permits only unique, blank-line-only variations in new patch anchors after verifying exact local source against the pinned baseline and prior patches. Prior patch reconstruction and report matching remain strict. No schema or feature redesign; live Android build/migration still pending.

### I11.3.6b live confirmation — 3 December 2026

The corrected installer was applied and the updated app ran on the existing emulator. Screenshot shows a Milk note dated 3 December 2026 in History / OCR notes. After being asked to reopen it and verify the previous NOVA result and confidence without predicting again, the user confirmed it was working fine. This records user-confirmed saved-analysis reopening, not an independently logged Room migration test or offline test. No evidence supplied of exact Milk confidence, previous-row counts, deletion, stale-text edit test, or server-off reopening. No new Git push output supplied since 1c47fd8. Retain the generated Room v2 schema alongside v1 when committing.

| Revision | Date | Change |
|---|---|---|
| 0.8.1 | 2026-12-03 | Recorded successful corrected installer and user-confirmed saved analysis reopening. |

## 18. I11.3.7a — Local history and analysis insights (prepared)

History now labels the existing notes tab Analyses. Valid saved snapshots display predicted NOVA and confidence directly in the row with the original input source; notes without valid saved predictions are identified separately. Existing open/delete actions and scan history remain unchanged. The existing Insights screen extends its Room Flow aggregation to include favourites, valid saved analysis count, notes without valid predictions and predicted NOVA 1–4 counts and percentages. The denominator is valid saved note snapshots only, not all model requests, unique products or food consumption; empty distribution is hidden. Uses SavedAnalysis.from validation shared with reopening. Changes react to saved/deleted/edited notes and favourites while flows are collected. No network call or telemetry, new dependency, schema migration or backend modification. Existing Room version 2 remains. Comparison of saved ingredient text remains unchanged; product-level NOVA metadata and visual redesign are future tasks.

Guarded installer checks unchanged affected files against pinned baseline and exact previous report or verified 0.8.1 report. Offline checks: Python syntax, Kotlin aggregation helper with fixtures, XML and simulated source protection; no full Android build. Acceptance: open History/Analyses, verify Milk row summary, open Insights and compare count with saved predictions, optionally save a second analysis and see counts update. No need to repeat backend tests. Do not infer a nutrition/health rating from NOVA.

| 0.9 | 2026-12-03 | Prepared local saved-analysis History and Insights enhancement. |


## 19. I11.3.7a confirmation and I11.3.7b — Saved catalogue metadata and comparison

User confirmed more details are shown without opening the entry. Treat History summary as user-confirmed; no screenshot or numeric reconciliation supplied for Insights. Latest confirmed remote commit remains 1c47fd8; later push outputs not received. No repeat of BDA or DL experiments required.

Prepared Room version 3: explicit Migration(2,3) adds three nullable columns to products (catalogueBrand, recordedNova, catalogueSavedAt). Migration(1,2) retained, all existing data preserved by additive SQL. Saved catalogue metadata is an explicitly saved snapshot, not inferred from local notes. Older copies have NULL fields until explicitly re-saved from a successful catalogue response with the same stable ID, GTIN, name, ingredients and barcode source. Conditional SQL only attaches missing metadata, preserves edits, favourites and timestamps, and does not silently refresh an existing snapshot. New copies include metadata on first save; repeated saves remain repeat-safe. The product editor preserves metadata on unchanged details; if name, barcode or ingredients change it clears metadata conservatively. Existing editor read/write is not a general concurrent multi-editor transaction; use normal single-device navigation. Library and comparison show recorded NOVA, distinguishing unavailable recorded value from metadata not saved. AI predictions remain in separate analysis records; no matching by ingredient text or assumed health ranking. No new dependencies, backend changes or telemetry. Existing local data deletion remains available; additional privacy polish deferred to UI redesign.

Guarded installer uses original pinned source and prior exact reconstructed patches (including the fixed v2 migration), refuses unexpected edits, report mismatch or staged affected paths. Retain v1 and v2 exported schemas and stage v3 after successful local build. Actual Android build, migration and UI checks pending. Acceptance: update without uninstalling, search and save existing Chamomile Herbal Tea and Linden Flowers Tea again, compare saved entries, verify recorded NOVA 1 and unavailable respectively if existing details match; old notes and scans remain accessible. Verify Insights if not already checked. Offline checks are fixture-level only, not a live Room migration.

| 0.10 | 2026-12-03 | User-confirmed History summary; prepared additive product metadata migration and comparison. |

## 20. Functional integration checkpoint — 3 December 2026

The user supplied emulator screenshots confirming saved catalogue metadata in comparison: Chamomile Herbal Tea (Lagg's, recorded NOVA 1) and Linden Flowers Tea (Lagg's, recorded NOVA unavailable). Shared ingredient entries: 0; unique entries CHAMOMILE FLOWERS and LINDEN FLOWERS respectively. The Insights screenshot shows 11 total scans, 4 unique GTIN-14 barcodes, 11 scans in the last seven days, 0 camera scans, 11 typed scans, 1 OCR note, 2 saved products, 0 favourites, 1 valid saved AI analysis, 0 notes without valid predictions, predicted NOVA 1 count 1 (100%) and NOVA 2 count 0 (0%). NOVA 3/4 rows are outside the screenshot. These are device-local counts, not consumption or accuracy. The successful updated app and metadata display are live evidence for the demonstrated migration path, not exhaustive migration/negative-case verification. Actual camera barcode and photo OCR-to-prediction, offline reopening with server stopped, editing stale predictions, and full final acceptance remain pending. Latest independently supplied Git push is 1c47fd8; subsequent pushes have been requested but output has not been supplied.

Commit the verified Android source and all exported Room schemas (1, 2, 3) after inspecting the staged files; no credentials, SDK configuration, build outputs or data. Work remains on MADapp in the original food-facts-project directory. No new BDA/DL benchmarks needed.

| 0.10.1 | 2026-12-03 | Recorded comparison and local Insights screenshots; functional checkpoint. |

## 21. I11.3.8a — Shared visual foundation and Home (prepared)

Chosen visual direction: forest green, neutral off-white and sage in light mode; charcoal-green surfaces and mint accents in dark mode. Use explicit Material3 semantic colour roles for surfaces, text, primary/secondary/tertiary and error states, with day/night resources. All five navigation labels visible; Home hero has a small section label, stronger typography, clearer spacing and flatter outlined shortcut tiles. Real counts and existing shortcut IDs preserved. Shared toolbar and bottom navigation colours follow the theme. Existing ViewBinding, Fragment navigation, Room v3, FastAPI, catalogue and DL logic remain unchanged. No new libraries, fonts, images or dependencies. Kotlin/XML, not Compose. No health-rating implication from colour. All existing UI actions retained. Further redesign of product result, prediction visualization, history, comparison, insights and privacy copy is pending; the present increment is not a full redesign or a new manual dark-mode toggle (existing system DayNight behavior retained).

Guarded installer reconstructs affected unmodified XML resources from original commit 1c47fd8 and refuses unexpected edits, report mismatch, symlinks or staged targets. Accepts report 0.10 or 0.10.1. Check with --check before applying. Offline checks: Python syntax, XML parse, preservation of original binding IDs in simulated fixtures, contrast checks for selected foreground/background roles. Full Gradle resource linking, visual appearance, system dark mode and accessibility at different font sizes must be verified on the actual emulator. No commit or push automatically.

| 0.11 | 2026-12-03 | Prepared shared theme and first Home UI redesign increment. |

## 22. I11.3.8a branding — IngrediScope (prepared)

The user confirmed the new name IngrediScope (ingredient + scope). Previously the project was presented to college as NutriScope and the implementation used FoodFacts / Food Facts. This is a display-brand change, not a repository, Android package or data migration. Earlier reports and commit messages retain their historical names. The academic title should be updated with college approval where needed. Preliminary name searches do not establish trademark clearance.

The user supplied real-device dark-mode screenshots showing the mint/forest-green Home and Scan screens and one locally recorded barcode. The phone APK launches and the barcode reached the lookup screen; physical-device backend connectivity remains pending. The emulator light-mode Home screenshot also confirms the theme increment. These screenshots do not demonstrate a successful physical-device server lookup or photo OCR.

The branding installer updates user-facing Android string resources and display attributes, preserving Open Food Facts as a third-party source. New launcher artwork combines scan brackets and a leaf using the existing palette, with adaptive foreground/background and legacy density-specific PNGs. The Android 12+ system splash uses the launcher icon by default; no custom splash activity or startup delay is introduced. Preserve applicationId, Kotlin namespace, Room v3, database filename, API routes, debug network rules, Gradle pins and all existing source identifiers. Streamlit display titles and README branding are updated, not analytics logic. Historical technical reports and Member 3's original report remain intact; this report records the new identity.

Run --check to preview paths and residual old-name occurrences before applying. The installer checks the branch, original merge ancestor, expected report, app label and launcher references, XML parse, staging and symlinks; it refuses unexpected targeted anchors and existing conflicting new icon resources. It does not commit or push. Actual resource linking, icon/splash appearance, in-place update retaining Room data, and Streamlit rendering need live verification. The phone backend remains emulator-address limited until the later connectivity increment.

| 0.12 | 2026-12-03 | Recorded physical-device theme evidence; prepared IngrediScope branding. |

## 23. I11.3.8a.2 — Premium Home branding and rounded outline icons (prepared)

The user supplied a physical-phone screenshot showing the IngrediScope title, new hero copy and dark theme, with the existing local scan count of one retained. This confirms the displayed brand and functioning APK update for the demonstrated screen; launcher/splash appearance and Streamlit branding were not separately shown. The user approved a mockup featuring a thin rounded mint frame around the app name, with a small sprout emerging from the top-left edge, and modern rounded line icons for the four Home shortcuts. The second reference also uses outline navigation icons.

Implementation: a native XML Home-only toolbar badge, real text from app_name, a theme-aware 1dp rounded outline and a small decorative two-leaf vector overlay. MainActivity toggles the badge on the Home destination and restores ordinary destination labels and existing Back behavior elsewhere. The toolbar retains its normal minimum height and can expand to accommodate larger text. HomeFragment points the existing shortcuts at new vector resources (barcode scan brackets, ingredient text scan, bookmark and history); the bottom navigation uses matching outline home, scan, history, chart and settings icons. Existing drawable resources remain available to other screens. All existing menu IDs, navigation actions, click handlers, Room flows, theme roles, launcher icon, API, package identity and database schema remain unchanged. No new dependency or raster screenshot in the Android UI. The decorative leaf is excluded from accessibility announcements; text remains real and accessible. The light theme uses its existing forest-green primary role; the dark theme uses mint.

Guarded installer uses the original merge commit for unchanged Kotlin/menu files, reconstructs the prior toolbar visual patch, and requires the exact v0.12 report and new brand label. It validates XML and checks for staged targets, conflicting new paths and symlinks before writing. Check with --check. Local fixture checks exercise source matching, navigation IDs and repeat refusal; actual Gradle build, rendering and large-font behavior remain pending. Test Home title and all tabs in emulator and physical-device APK, including navigation away and back. No backend restart or database migration necessary. Next I11.3.8b: barcode result card redesign. Physical-phone backend connectivity remains pending.

| 0.13 | 2026-12-03 | Physical-phone branding observed; prepared Home badge and coherent vector icons. |

## 24. I11.3.8b — Floating navigation and structured catalogue results (prepared)

The user's physical-phone screenshot confirms the Home leaf-framed IngrediScope title, refreshed shortcut and five navigation outline icons in dark mode, and the retained local scan count. The user approved this appearance and requested a floating bottom navigation bar with side and bottom margins and rounded corners. The new native XML background uses the existing Material surface-container role, 24dp corners, 12dp start/end margins, 10dp bottom and 6dp top margin, plus modest elevation. Keep the navigation in the existing layout flow, not a screen overlay, and preserve its ID, menu, visibility rules, keyboard/system inset handling, tab selection and current navigation actions. The existing system gesture inset remains separate from the decorative bottom margin. Light and dark themes use their existing semantic colours.

Next catalogue screen increment: retain existing camera/manual input and all API, fallback, save and library actions. Replace the flat found-product text with a structured result card containing product title, brand, barcode, an explicitly recorded NOVA value (including unavailable), ingredients and Open Food Facts attribution. The NOVA container is neutral rather than a health score. Loading and error text remains separate and visible, and the found-only section is hidden and cleared on a new request or retry. No model prediction is triggered by display, and no product metadata is invented. Existing debug-only connectivity, permission handling, Room v3, source attribution, and local-only history remain unchanged. New resources are native XML; existing click handlers and menu IDs preserved.

Installer checks previous report, branch, baseline ancestor, expected prior XML/Kotlin source and staged paths before applying; --check is non-mutating. Offline fixture checks cover XML structure, original IDs, source guard and expected visibility/render paths; not a full Android build. Device acceptance: verify floating bar on all five tabs in light/dark mode, check bottom gesture area and scroll to final items, open a secondary screen and return, test keyboard on manual scan. Look up Chamomile Herbal Tea (recorded NOVA 1) and Linden Flowers Tea (recorded NOVA unavailable), then a missing barcode to ensure stale details disappear. Verify AI and save buttons still work. No backend changes, new dependencies or database migration. No push automatically. Next I11.3.8c: prediction cards and score visualization; wireless physical-phone backend connectivity remains pending.

| 0.14 | 2026-12-03 | Home refinement observed on device; floating navigation and catalogue result UI prepared. |


## 25. I11.3.8b.1 — Home title alignment refinement (prepared)

The user supplied an emulator screenshot showing the rounded floating navigation bar and structured Chamomile Herbal Tea catalogue result: recorded NOVA 1, Lagg's brand, chamomile flowers and the optional save/AI actions visible. This verifies the demonstrated rendering and found-product path, not all tabs, input methods or error states. The user requested that the IngrediScope Home wordmark sit centrally within the existing leaf frame, reporting excess space above the text.

Inspecting the exact Home title layout produced by the prior polish installer shows 15dp start versus 13dp end padding and default TextView font padding. Change only the title TextView in view_scope_home_brand.xml to equal 15dp horizontal and 6dp vertical padding, center gravity and includeFontPadding=false. Retain wrap_content sizing, 20sp bold text, the existing 1dp outline, corner radius, theme-aware colors, decorative sprout overlay and its positioning. This centers the text's font-metric box within the frame while allowing font scaling; optical glyph centering and actual font-dependent appearance require device confirmation. Do not modify navigation, catalogue cards, database, networking or model behavior.

The installer requires the exact v0.14 report and prior Home layout, checks the MADapp branch and original consolidation ancestor, rejects staged targets and symlink paths, and supports non-mutating --check. The local fixture verifies the two target files, XML attribute changes, preservation of the sprout and frame, repeat refusal and no writes during check mode. Actual Android rendering remains pending. No automatic Git commit or push. Next planned increment remains I11.3.8c, AI prediction cards and scores.

| 0.14.1 | 2026-12-03 | Recorded floating navigation and product card screenshot; prepared wordmark alignment fix. |


## 26. I11.3.8c — AI prediction result visualization (prepared)

The user confirmed the corrected Home title looks good. The previous emulator screenshot verifies the rounded navigation and structured found-product card. This increment changes only AI result presentation: a reusable native XML card for fresh and stored validated SavedAnalysis snapshots, neutral theme-aware NOVA classification section with group meaning, confidence and four horizontal score bars at 0–100% scale, exact two-decimal labels, and a processing-not-health disclaimer. No scores are invented. Saved results are labelled available offline and a matching live/stored snapshot is rendered only once. A prior matching saved result may remain visible during a fresh request but is explicitly labelled saved; stale or mismatched results are hidden. Existing status text remains for idle, invalid, loading, permission and error states. Review confirmation, API client, generation guards, Room v3, saving, navigation, application ID and data collection remain intact. New requests clear the live presentation before validation/permission handling. No new dependencies or backend changes.

The installer reconstructs the expected OCR layout using the original merge ancestor and prior patches, checks the exact PredictionPanel and report v0.14.1, validates XML, protects staged files and symlinks, and supports --check. Offline fixture verification covers the XML and binding IDs, guarded application, and rendering-state source checks; full Gradle build and device rendering remain pending. Acceptance: predict Milk and the previously tested sugar/glucose mixture, edit ingredients to clear old live scores, reopen a saved analysis without requesting a new prediction, and confirm the existing save actions still work. Light/dark colours use existing theme roles; verify font scaling on device. No automatic commit or push. Next I11.3.8d: saved products and comparison UI.

| 0.15 | 2026-12-03 | User confirmed title alignment; prepared AI prediction cards and graphical scores. |


## 27. I11.3.8d — Saved product library and comparison redesign (prepared)

The user confirmed that the AI result cards look good. This is confirmation of the observed appearance, not separate evidence of every saved/live or error path. This increment styles the existing product library and comparison using the forest-green/mint theme. Library rows retain the MaterialCardView root, all binding IDs and existing adapter; product information receives a wider line, with comparison selection, favourite and delete in a separate row of existing controls. Existing search, add, edit, delete, favourite and two-item selection behavior is unchanged. Compare shows two equal-width wrapping summary cards containing each product name and its saved catalogue metadata. Keep the exact shared and unique ingredient counts and text returned by the existing ViewModel, grouped into rounded cards. Existing notices about ingredient-only comparison and recorded NOVA are retained. A missing recorded value remains unavailable; no AI score, ranking or health judgment is inferred. No schema or networking changes, new dependencies or model retraining.

The installer derives the prior layouts and CompareFragment from the original consolidation Git ancestor plus the known I11.3.7b patches, and checks them against local source before editing. Uses native XML, existing theme drawables and original control IDs; adds three binding IDs for side-by-side names and the second metadata value. Non-mutating --check, staged-path and symlink protection, file-level rollback on exceptions. Offline fixture checks verify structural changes, control IDs, expected metadata binding anchors, and guard rejection. Actual Android Gradle build, wrapping at large font sizes and live interaction require device confirmation. Test the two saved teas, compare, toggle favourite, search and return to library. No backend required for local library. Next I11.3.8e: History and graphical Insights.

| 0.16 | 2026-12-03 | AI cards user-confirmed; saved library and comparison UI prepared. |


## 28. I11.3.8e — Graphical local History and Insights (prepared)

The user reported the saved-library/compare redesign looks good. A subsequent screenshot depicts the Scan screen, not comparison; the user mentioned an unspecified missing element on comparison. The existing secondary-screen Back navigation is intentionally retained pending identification of that element. No claim that all comparison paths were re-tested.

This increment groups existing statistic rows into theme-aware rounded cards; adds four horizontal NOVA distribution indicators using the existing validated local saved-analysis counts and their existing denominator; and refreshes the shared history row styling. The existing labels/counts, empty/error/loading handling, Room Flow observers, history actions and resource IDs remain intact. The NOVA rows and bars are hidden when there are no valid saved predictions. The percentages refer only to saved AI analyses, not model accuracy, food consumption, catalogue NOVA or global streaming activity. A neutral primary accent is used for all four groups. No new dependencies, backend changes, migrations, navigation changes or real-user telemetry.

Guarded installer reconstructs affected source from the pinned consolidation ancestor and the previous I11.3.7a edits, checks the current report, preserves XML IDs and types, and refuses unexpected source or staged paths. Local fixture tests validate XML, grouping, distribution bar IDs, binding anchors and non-mutating checks; actual Gradle build and device rendering still pending. Next: Settings, privacy and theme selection, then physical-phone backend connectivity.

| 0.17 | 2026-12-03 | Local History and graphical Insights prepared. |


## 29. I11.3.8f — Settings, theme preferences and comparison notice (prepared)

User confirmed the History and Insights increment with “done”; no separate numerical screenshot or empty-state verification was supplied. Correction to §28: the earlier screenshot shows a comparison disclaimer, not the Scan screen or bottom navigation. The missing footer is a presentation issue; the secondary-page Back navigation remains unchanged.

Settings now groups appearance, privacy and connectivity, local data deletion and about information into theme-aware cards. A persistent SharedPreferences choice (system/light/dark) is applied in FoodFactsApp.onCreate via AppCompatDelegate and updated by a RadioGroup. Default is Follow system. Existing clear-data confirmations, Room schema, package ID and backend addresses remain unchanged. Theme change may recreate the activity; no promise of retaining every in-flight request. The privacy copy distinguishes local records from explicit barcode and reviewed-text requests to the local development backend. No photo or note upload through the prediction feature and no automatic mobile Kafka telemetry. Backend connection remains emulator-specific; the text describes configuration, not a live health check.

Comparison moves the existing ingredient disclaimer into a distinct informational footer and adds the requested combined explanation, retaining original disclaimer and recorded-metadata warning semantics. The footer is inside the scrollable content and uses theme-aware colours. No scoring, model, storage, or comparison calculations changed.

Installer checks pinned original settings/application files, reconstructs the comparison XML from the earlier deterministic patches, verifies report v0.17, preserves existing view IDs and guards against staged or unexpected source changes. Fixture XML and non-mutating prepare checks were performed; actual Gradle build, device theme persistence and comparison footer rendering remain pending. Next: commit verified UI work, then debug-only physical-phone backend connectivity.

| 0.18 | 2026-12-03 | Settings, theme selection and comparison disclaimer prepared. |

## 30. UI checkpoint and remote connectivity decision

The user selected Tailscale private remote connectivity rather than recurring managed cloud hosting, and requested saving the existing UI work to MADapp first. User confirmations and screenshots in earlier sections stand; Settings theme switching/persistence and corrected comparison footer do not yet have a separate device verification result in the conversation. Verify those before staging the UI checkpoint. The Git commit/push has not yet been observed. See `docs/CLOUD_DEPLOYMENT_REPORT.md` revision 0.2 for the selected private HTTPS reverse-proxy approach and acceptance gates. No new Android network changes, Room migration, backend edits, paid resources or automatic telemetry in this report update. Device-specific endpoint configuration will be designed after the phone browser connectivity test.

| 0.18.1 | 2026-12-03 | Tailscale architecture selected; UI Git checkpoint pending evidence. |


## I12.3 — Private HTTPS Android client (prepared, 3 December 2026)

The user confirmed both Mac and phone joined the free tailnet after switching networks, and a phone Chrome request received JSON through Tailscale Serve. Background Serve was enabled after foreground Ctrl+C removed its configuration. Browser connectivity is user-confirmed, not a complete independent-network or APK test. UI checkpoint push still needs confirmation.

Both existing debug-only API clients now take a shared selected origin, read from private SharedPreferences per request. Emulator HTTP remains restricted to its existing origin; remote mode accepts explicit HTTPS machine.tailnet.ts.net origins only, without paths, query strings, user information or ports. Normal platform certificate verification, no redirects, no silent retry to another server, existing response validation and review/consent logic retained. No personal hostname embedded in source. A Tailscale-looking domain alone does not establish trusted ownership or private access; enter only your own authorized Serve endpoint and keep Funnel disabled. Settings saves the chosen address explicitly, offers emulator reset, and checks /health without sending ingredient text or barcodes. HTTP 200 with status ok and database ready establishes catalogue readiness only, not DL readiness. Local network permission gating remains for emulator mode; remote VPN mode does not request that permission.

No changes to Room, package ID, model, FastAPI or PostgreSQL. No cloud billing, automatic telemetry, public release connectivity or new dependencies. Source guards and fixture validation are local; actual Gradle build, migration-free APK update, remote lookup and prediction, network separation, settings persistence and disconnect behavior still require verification. Before teammate access, review tailnet grants and API exposure; Serve forwards the whole API, not just lookup and predict.

## I12.4 — Supervised physical-phone demonstration launcher (prepared)

The user confirmed both APK catalogue lookup and AI prediction work through the private Tailscale HTTPS endpoint. This is user-confirmed functionality, not independently logged cross-network, camera/OCR, disconnect/recovery or team access verification. The UI checkpoint commit/push hash has not been supplied.

Added `src/integration/phone_demo.py`, a standard-library macOS launcher that reuses `src.integration.local_demo api`. It checks Tailscale state and refuses existing Serve/Funnel configurations or a busy local API port, verifies a local Docker context and existing loopback-only PostgreSQL container, starts Docker Desktop if necessary, starts PostgreSQL only if stopped, checks readiness, starts the loopback API, and starts a private foreground HTTPS Serve child (not Funnel and not persistent `--bg`). It probes HTTPS health, a known barcode and synthetic Milk inference. The hostname is discovered at runtime and not committed. The existing background proxy must be turned off once before using this launcher.

Commands (from repository root): `.venv-integration/bin/python -m src.integration.phone_demo self-test`, then `start`, `status` or `stop` instead of `self-test`. Keep the launcher terminal open; Ctrl+C or a separate `stop` command requests supervised cleanup. The stop command uses a local ignored runtime session marker and does not signal arbitrary PIDs. Shutdown stops the launcher-owned proxy and API, stops PostgreSQL only if started by this session, and leaves preexisting database work, Docker Desktop and Tailscale login intact. No container creation, deletion, volume removal, model edits, Android edits or database migration. An idle-sleep assertion is held while serving; lid closure, network loss or power failure may still interrupt access. Abrupt termination can leave the API/database running and may require manual inspection. Do not run other Serve changes concurrently.

Verification: offline Python syntax, configuration fixtures rejecting public/unrelated proxies, API response fixtures and mocked child shutdown passed. No live Mac Docker, Tailscale, or process-lifecycle integration test was performed in the authoring environment. Exact CLI JSON shape and local Docker port bindings must match on the Mac; the launcher refuses unexpected configurations rather than overriding them. The start-time HTTPS check is from the Mac, not a substitute for phone tests. Remaining checks: live start/status/stop, actual phone on independent network, camera barcode and photo OCR, restricted teammate access and failure/recovery. No automatic mobile Kafka telemetry.

| 0.20 | 2026-12-03 | Remote APK lookup/prediction user-confirmed; supervised demo launcher prepared. |
