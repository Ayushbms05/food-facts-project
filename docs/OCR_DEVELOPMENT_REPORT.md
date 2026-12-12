# IngrediScope — Intelligent Food Label OCR

**Living development report | Revision 0.9 | 3 December 2026 | I12.5d-1 development checkpoint**

Repository: `Ayushbms05/food-facts-project`, active branch `MADapp`. Canonical path: `docs/OCR_DEVELOPMENT_REPORT.md`. This is an ongoing development increment, not final project submission.

## 1. Existing implementation and scope

The Member 3 Android handover documents camera/photo picker, ML Kit Latin OCR (`util/OcrRecognizer.kt`), reviewed/original text, temporary image cleanup and Room notes. The current integrated APK has user-confirmed private HTTPS catalogue retrieval and text-based NOVA inference. I12.4 demo launcher live testing remains pending. The user reported an actual food photo produced a large unstructured OCR result including FSSAI, manufacturer, nutrition and storage text; manual editing is burdensome. No Android code, model, backend, database, cloud or streaming changes in I12.5a.

## 2. Pilot evidence

`ocr_001`: user-provided photograph of a Sowbhagya Foods label, with tilted/curved text, glare and a visible ingredient heading and garam masala footnote. Reference transcription was manually read from the original photo. Raw OCR is the user-pasted output, not a newly run OCR engine. The text fixture is `src/ocr/ocr_001.json`; the source image is not embedded in source or report. Keep photographs and later captures under a locally ignored dataset directory. This sample is development evidence, not held-out test data. No new OCR accuracy claims from other samples.

Reference (line breaks/spacing normalized for evaluation):

> Gram Flour (34%), Rice Flour (24%), Urad Flour, Tapioca Flour, Peanuts, Curry Leaves, Refined Palmolein oil, Puffed Rice, Red Chilli, Ajwain, Jeera, Garam Masala, Turmeric, Salt.
>
> \*Garam masala: House blend of coriander seeds, cumin, mace, fennel, cloves, cardamom, nutmeg, Bay leaf, black pepper.

The OCR misreads `Gram` as `iam` and `masala` as `másala`, and places the ingredient heading after nutrition text. The footnote is ingredient information and must be preserved. A simple substring from the heading in flattened text is not reliable.

## 3. Reproducible benchmark

Run from the repository root:

```bash
.venv-integration/bin/python -m src.ocr.ocr_benchmark self-test
.venv-integration/bin/python -m src.ocr.ocr_benchmark baseline
.venv-integration/bin/python -m src.ocr.ocr_benchmark seed
.venv-integration/bin/python -m src.ocr.ocr_benchmark evaluate
```

The standard-library scorer uses Levenshtein edit distance / reference length. Unicode NFKC, casefolding and whitespace collapse are used for both metrics; CER includes punctuation/spaces, WER tokenizes Unicode letters/numbers and excludes punctuation. Diacritics are retained; this metric is not strict case-sensitive transcription accuracy. Rates may exceed 100% with insertions. Empty predictions count as failures (100% deletion error), empty references are rejected. Raw full-label and manually selected lines 4–8 are compared with the same ingredient reference. Manual selection is an oracle diagnostic only, not an automatic algorithm or fair held-out result.

| Measure               | Raw full label | Manual span |
| --------------------- | -------------: | ----------: |
| Reference characters  |            296 |         296 |
| Output characters     |           1216 |         295 |
| Character edits       |            921 |           3 |
| CER (%)               |         311.15 |        1.01 |
| Reference word tokens |             43 |          43 |
| Output word tokens    |            212 |          43 |
| Word edits            |            171 |           2 |
| WER (%)               |         397.67 |        4.65 |

Finding: on this one case, spatial section extraction is the dominant problem. Word counts do not measure exact irrelevant word inclusion; edits also reflect substitutions and order. No claim about general OCR performance. Offline scorer tests passed for edit distance, normalization, empty output, insertion errors, fixture, dataset evaluation and overwrite protection. No fresh Android build or device OCR run occurred in authoring environment.

## 4. Dataset protocol

`data/ocr_benchmark/ocr_001/` contains `reference.txt`, `ocr_raw.txt`, `notes.txt` after seed. Save the original as `image.png` locally if available. Each additional case (`ocr_002`, etc.) should contain one original photograph, an independently transcribed ingredient list (including ingredient-specific footnotes), unchanged raw OCR output, and notes with product identity/GTIN where available, packaging, lighting, rotation, glare and OCR source/build. Avoid personal details. Record no-text/failure as an empty raw text file, not a missing file. Do not edit OCR results to improve scores. Keep separate allergen statements in reference notes; do not silently merge them into ingredient text. Use English/Latin labels for first scope. Record any uncertain human transcription and resolve before scoring.

Start with 10 distinct products, then expand toward 50 varied images; assign all views of the same product/near-identical packaging to the same split. Keep a held-out product-group test set untouched until methods are chosen. The scorer does not automate split assignment; use separate dataset directories via `--dataset` for development and test. Compare methods on identical photos, references and cases. `evaluate --candidate` requires `ocr_candidate.txt` as well as the raw/reference files; reports missing cases explicitly and calculates both scores on the same included cases. Do not omit failed cases (use empty candidate files); reconcile skipped list before comparing. Micro averages weight by reference length. Future metrics: ingredient-level omission and irrelevant text inclusion with human annotations, ROI IoU if boxes used, latency and actual user editing effort. CER/WER alone cannot ensure allergen/additive completeness or correct downstream NOVA.

## 5. Next increments

I12.5b–I12.5d established the Android OCR workflow using pretrained Google ML Kit Latin recognition, geometry-based ingredient-region selection, focused second-pass OCR, conservative candidate comparison and explicit user review.

I12.5e: qualified ingredient-heading localisation improvements, including support for headings with parenthesised qualifiers and improved recognition of trademark statements as section boundaries. The change was validated through JVM regression tests, a successful Android Gradle build and real-device testing.

The next development priority is to expand the paired multi-product OCR benchmark with independently transcribed references and unchanged OCR candidates. Include different packaging layouts, curved labels, lighting conditions, small print and multilingual cases as future scope.

A separate trained ingredient-region detector or alternative OCR engine should only be considered if further benchmark evidence demonstrates that the current deterministic geometry-based approach is insufficient.

Existing DistilBERT NOVA inference remains unchanged. No new CNN training, backend changes, BDA changes or food-image uploads are introduced by I12.5e.

## 6. Documentation and Git

Keep `BACKEND_APP_INTEGRATION_REPORT.md` v0.20 and `CLOUD_DEPLOYMENT_REPORT.md` v0.4 unchanged in this increment to avoid conflicts with the pending guarded I12.4 installer. This separate report records I12.5a; cross-reference in the integration report after I12.4 is installed and verified. Installer checks repository root, MADapp, existing Android source root, no symlink targets, no staged targets, and refuses differing existing files; check mode does not write. No automatic Git commit or push. Benchmark implementation prepared; local install and evaluation pending user execution.

## 7. I12.5a local acceptance (3 December 2026)

User terminal logs confirm successful installer execution, self-test, baseline, seed and evaluate on the Mac. One evaluated case, zero skipped. Raw CER 311.15%, WER 397.67%; manually isolated diagnostic CER 1.01%, WER 4.65%. This confirms the text-based benchmark reproducibility, not the accuracy of the recognition engine on additional products. No new recognition or detector training was run.

## 8. I12.5b-1 — Isolated spatial selector

New pure Kotlin `util/IngredientRegion.kt` accepts recognized lines and their four corner points; `util/MlKitIngredientRegion.kt` adapts the existing ML Kit `Text` result and retains raw text independently of the selected candidate. For moderately rotated labels, the median angle of elongated text lines is used to rotate coordinates, not the underlying image; lines are then ordered by vertical midpoint. One explicit English Ingredients heading and a later recognized unrelated section heading are required. Inline `Ingredients: Milk` is supported. Nested ingredient footnotes between the headings are retained. The candidate consists only of recognized text (no spelling correction, inferred ingredients or automatic prediction). Missing geometry, missing/duplicate heading, missing end heading, overlapping rows, disjoint columns, large gaps, large rotation and empty candidate trigger `NeedsReview`. Thresholds are pilot heuristics, not trained values or calibrated confidence. Even accepted candidates can omit OCR-missed ingredients or include unwanted text. Separate allergen headings are treated as a section boundary; no allergy-safety claim.

Pure JVM tests: 13 scenarios passed with `kotlinc` and Java, including a fixture using the user's five OCR ingredient lines with artificial corner coordinates, shuffled reading order, synthetic -8 degree rotation, inline heading, and conservative rejections. These synthetic coordinates were not measured by ML Kit on the actual photo; matching the manual span in this fixture is not a new real-image CER/WER result. The adapter uses documented ML Kit Text/TextBlock/Line APIs (https://developers.google.com/android/reference/com/google/mlkit/vision/text/Text.Line). Full Android Gradle compilation and actual-photo evaluation remain pending. Local Gradle acceptance: `./gradlew :app:testDebugUnitTest --tests com.example.foodfact.util.IngredientRegionTest` from `mobile/`.

The actual current OcrRecognizer/OcrViewModel/OcrFragment files could not be inspected in the authoring environment; previous handovers and patches establish architecture but not the exact current recognition call. The installer intentionally adds an isolated module and tests only, without replacing the recognition pipeline. Existing APK behavior is unchanged. Next I12.5b-2: inspect those source files, connect the adapter to the recognition call while preserving original text, use only candidate as editable draft, and provide a visible fallback/crop or retake instruction for NeedsReview. Preserve explicit review confirmation, cancellation, Room note persistence and stale prediction invalidation. Then measure unchanged candidate from the actual image with the benchmark and expand across different products. No changes to FastAPI, DistilBERT, BDA, Room or Tailscale. I12.4 live launcher test remains pending. No Git commit/push performed.

## 9. I12.5b-2 — Android recognition integration

Inspected the user-exported actual `OcrRecognizer.kt`, `OcrViewModel.kt`, `OcrFragment.kt`, `fragment_ocr.xml`. Confirmed flattened `Text.text` was previously copied into both original and reviewed fields. This patch uses the existing `MlKitIngredientRegion.inspect` adapter while the image is still processed locally. Raw full-label OCR remains preserved, but only a `Candidate` populates the editable ingredient field; `NeedsReview` leaves the new draft empty and explains retake/manual options. Empty recognition or recognition exception retains the previous draft as before. The selector still needs both a recognized Ingredients heading and following unrelated section heading; an ingredients-only crop may require explicitly restoring its raw OCR output. No image cropping UI, re-recognition, spelling correction or new trained detector yet.

The raw text is collapsed by default and can be expanded/copied. Restoring raw text requires explicit confirmation and replaces the current draft; selection feedback is stored in SavedStateHandle for the in-progress note, not a new Room field. Existing saved notes and manual/catalogue input continue to use the existing review flow. Capture success replaces prior text (as previously); review the candidate against the package, especially for omitted lines/additives. No automatic NOVA request. Existing prediction confirmation and invalidation remain in place; selection mode changes also invalidate live results. No backend, dataset, trained model, schema, or networking changes. No private endpoint in code. No new dependencies.

Installer checks exact hashes of the four uploaded sources and I12.5b-1 selector/adapter, report version, branch, staged targets and symlinks. New string resources are separate. It refuses differing files and performs no Git commit/push. Offline checks: XML parse/resource references, simulated check/apply/idempotence, changed-source and missing-prerequisite rejection; no actual Android Gradle build or phone recognition performed here. I12.5b-1 local tests have not yet been supplied. Run Gradle tests/build on Mac and test the original photo from gallery (same pixels) plus fresh captures. For the text benchmark keep original raw text unchanged and copy the automatically populated editor text BEFORE edits to `data/ocr_benchmark/ocr_001/ocr_candidate.txt`; if selector declines, record an empty candidate as a failure, not a manually corrected span. Run `python -m src.ocr.ocr_benchmark evaluate --candidate` using the integration venv. Only compare paired cases with no skips. If gallery holds a different image, assign a new case. No measured automatic CER/WER claim until device test. Evaluate additional varied products, uncertain layouts, restore/retry, existing manual input and review gating. I12.4 demo launcher live test still pending.

## 10. I12.5b-2 — Physical phone acceptance and hybrid document understanding

The user supplied a screenshot of the running Android application after the I12.5b-2 change and reported markedly better output. Visual inspection confirms the ingredient section is selected, raw text collapsed, ingredient draft editable, and explicit review checkbox still unchecked with Predict NOVA disabled. The draft excludes the visible manufacturer's details, FSSAI, storage instructions and nutrition table that polluted the earlier full-label result, and includes the nested garam masala footnote. Remaining errors include Red Chilli -> Red Chili, mace -> mas, black pepper -> black peppe, duplicate comma after Curry Leaves and missing punctuation. This is a successful functional test for the depicted label, not a general OCR accuracy claim.

Screenshot transcription (display wrapping normalized, no spell corrections):

```
Gram Flour (34%), Rice Flour (24%), Urad Flour, Tapioca Flour,
Peanuts, Curry Leaves,, Refined Palmolein oil, Puffed Rice
Red Chili, Ajwain, Jeera, Garam Masala, Turmeric, Salt
*Garam masala: House blend of coriander seeds, cumin, mas
fennel, cloves, cardamom, nutmeg, Bay leaf, black peppe
```

Using the I12.5a text scorer against the original reference: 43 words, 9 character edits, 3 word edits, CER 3.04%, WER 6.98%. These are screenshot-transcribed diagnostic values only. We have not confirmed that both runs used identical image bytes or that the displayed draft was untouched. Do not present this as a controlled improvement estimate; capture unchanged candidates from identical original images to establish paired results. Earlier full-label CER 311.15% and WER 397.67% are the separately documented baseline, not a recognition-only measure. Local Gradle test log is not provided, although the screenshot verifies runtime UI behavior.

Technical contribution: the hybrid pipeline combines a pretrained Google ML Kit Latin recognizer, custom geometry-based document understanding (median line angle, coordinate projection, reading order, explicit section boundaries and conservative rejection), and the existing fine-tuned DistilBERT NOVA classifier. The custom selector is deterministic spatial reasoning, not a trained CNN or a new language model. The significant reduction of irrelevant text in the demonstrated sample comes primarily from exploiting existing OCR geometry rather than training a new recognizer. This is a meaningful application-level engineering contribution, not a claim of research novelty or production-level accuracy. Images remain on-device; the reviewed text alone (with input type) is transmitted when the user requests prediction.

## 11. I12.5c — Focused second-pass OCR pilot (prepared, device acceptance pending)

On Android 9/API 28 and newer, use ImageDecoder software bitmap with encoded orientation applied, maximum side 4096 and approximately 12 MP cap, so both passes share the same upright pixel space. If decoding is unsupported/fails, retain the existing URI recognition route without enhancement. First pass spatial selection is unchanged except that it now emits the original corner coordinates of the accepted section including both boundary headings. Derive an axis-aligned bounding rectangle, pad by max(8 px, 0.65 median line height), clip to image bounds and skip small/near-full-image crops. The crop includes headings for independent verification of section boundaries in the second pass. No perspective unwarping or hard thresholding. Resample by up to 2x with a 2400 px longest side and approximately 4 MP cap; apply grayscale and mild contrast (1.15 multiplier centered at 128) via Android Canvas/ColorMatrix. This cannot restore information absent from the original photo and may degrade some text. First-pass resolution cap can also affect recognition of tiny print; compare on identical inputs.

Reuse the bundled ML Kit engine for a second pass. Require its own accepted spatial section. Only offer a differing alternative when token counts match, numeric strings match, and at most max(1, floor(tokens/5)) aligned word tokens differ. These are conservative comparison heuristics, not quality scores; they can reject real corrections or admit wrong words. The original first-pass ingredient draft remains the default; raw full text remains accessible. A Compare enhanced reading action shows current draft and second-pass alternative, and requires explicit choice before replacing text. Choosing it invalidates predictions and retains normal review gating. If no suitable alternative, keep the first pass. No automatic ingredient invention or dictionary correction. No network upload or extra dependency. Bitmap memory bounded for enhanced path; native OCR task is allowed to finish before closing recognizer/recycling bitmaps, so cancellation may not be instantaneous. Existing legacy recognize() remains a single raw-text pass. No change to BDA, DistilBERT, FastAPI, Room or Tailscale. I12.4 live startup/stop verification remains pending.

Tests: original 13 pure Kotlin selector cases and 12 new crop/comparison cases passed in JVM authoring environment (padding, clipping, large/tiny/invalid geometry, identical/empty text, plausible variant, digit changes, dropped tokens and excessive changes). These tests do not execute Android ImageDecoder, Canvas or ML Kit. Android Gradle build, memory/latency, EXIF orientation behavior, lifecycle and real-image enhanced text accuracy must be verified on Mac/phone. Installer checks exact I12.5b-2 and b-1 source hashes, report version, staged targets, repository/branch and symlinks. No automatic Git commit or push.

Acceptance: run both unit test classes and assembleDebug; update APK without uninstall. Select same original image, capture current draft before editing, compare the offered enhanced reading if present and capture it independently. If no alternative, record no alternative and keep first pass rather than treating it as a successful enhancement. Test a fresh camera photo, rotate/reopen screen, cancellation and manual input. Evaluate more varied packages and retain held-out products. Only push after live verification; preserve prior reports and separate OCR report until launcher report guard is resolved. Next: evaluate multi-product results, compare advanced OCR if justified, consider detector training only if evidence shows need.

API references: https://developers.google.com/ml-kit/vision/text-recognition/v2/android ; https://developers.google.com/android/reference/com/google/mlkit/vision/text/Text.Line ; https://developer.android.com/reference/android/graphics/ImageDecoder .

## 12. I12.5c — Physical phone acceptance (3 December 2026)

Two user screenshots show the installed APK selecting an ingredient section, offering Compare enhanced reading, and displaying both the current draft and focused alternative in the comparison dialog. Both contain the complete reference word-token sequence for the demonstrated label. The explicit review checkbox is still unchecked and Predict NOVA disabled. This is functional acceptance of the alternative-generation and comparison UI on this sample, not evidence of choosing the alternative, save/prediction behavior, controlled accuracy gains or runtime performance.

Using the existing I12.5a scorer on screenshot transcriptions (display wraps normalized): current draft has a period instead of a comma after `mace`; enhanced reading has a period instead of a comma after `Puffed Rice`. All 43 word tokens match, including the two percentages and full garam masala footnote. Both have 296 normalized characters, one character edit, zero word edits, CER 0.34%, WER 0.00%. Earlier spatial sample: CER 3.04%, WER 6.98%; original raw baseline: CER 311.15%, WER 397.67%. Neither current nor enhanced is superior by these metrics. Input image identity, absence of editing and repeated-run settings remain unconfirmed. Zero WER is not perfect punctuation, allergen safety or generalized accuracy. The recognition model is pretrained ML Kit; the custom geometry-based document-understanding selector and adaptive two-pass image processing are project engineering contributions. No new CNN training or photo upload is introduced. More controlled and held-out product tests remain necessary.

## 13. I12.5c-1 — OCR review interface refinement (prepared)

User feedback: the enhanced comparison action was centered while raw OCR was left-aligned, with no grouping; the original comparison was a single long message with little visual distinction. New Material 3 outlined OCR review tools card groups actions with consistent full-width alignment, tonal primary action and outlined secondary action, and expands full OCR within the card. Card hides if neither original nor alternative exists; raw-only mode has its own explanatory hint. Existing restore confirmation and explicit review gating remain. New custom scrollable comparison dialog separates current draft and enhanced reading in two labeled, theme-aware cards, with fixed standard dialog actions, explicit replacement notice and selectable text. Dismiss dialog when the fragment view is destroyed; guard against a changed draft before applying an alternative. Uses existing scope icons and Material theme, no fixed light-only colors. OCR recognizer, selector, enhancement heuristics, ViewModel, Room, prediction API and networking are unchanged. No new dependencies.

Installer targets exact I12.5c sources and report, refuses staged or modified target files, and performs no Git commit or push. Static XML validation and simulated installation are authoring checks only; Android compilation, actual device rendering, font scaling, scroll behavior, dark mode, selecting and keeping alternatives, expanded raw text and review gating need live acceptance. I12.4 demo launcher acceptance remains pending. After visual verification, commit OCR code and report to MADapp as an ongoing checkpoint, not final submission.

## 14. I12.5c-2 — Compact review and stable action placement (prepared)

User screenshot confirms the I12.5c-1 review card renders on the physical phone, but only Show full OCR text appears and repeated instruction paragraphs crowd the editor. The prior fragment explicitly hides the comparison button when enhancedAlternative is empty. Empty may mean identical readings, failed/skipped enhancement, a rejected alternative, or a previously consumed/cleared alternative; the screenshot cannot distinguish these states. It also displays a remaining recognition error (`peppel` in place of `pepper`). No additional controlled accuracy result is claimed.

The compact UI keeps both OCR review actions visible whenever raw text or an alternative exists. A real alternative uses Compare enhanced reading; otherwise the same action position is labeled Enhanced reading unavailable and tapping it explains that no distinct alternative is available. No fabricated comparison or forced acceptance. Manual-only mode without OCR retains the hidden tools card. The original raw-text view and explicit restore confirmation remain. Shorten detection/fallback messages, remove redundant tools hint, reduce vertical gaps and editor minimum height, shorten prediction privacy notice (ingredient text and input type sent to configured server; photo not uploaded), retain explicit review checkbox and hide redundant idle prediction text while keeping loading/errors/results. Comparison dialog keeps distinct reading cards and concise replacement notice. Recognition and enhancement algorithms, ViewModel, database and API unchanged. No new dependency.

Acceptance: compile and install debug APK; check alternative present and absent, no OCR/manual input, uncertain section, raw expand/collapse, keep/use alternative and unchanged review gating, prediction loading/error/result, light/dark themes. Source hashes from earlier exact installers protect local edits. Simulated installer and XML checks are not Android runtime tests. Live UI verification pending; push only after local acceptance. Ongoing project checkpoint, not final submission.

## 15. I12.5c-3 — Independently scrollable full OCR text (prepared)

Physical phone screenshots and user feedback confirm the compact I12.5c-2 review card renders, the unavailable-alternative action opens its explanatory dialog, and the full OCR text expands and collapses. The review checkbox and disabled prediction button are visible. The current draft remains separated from the original label text. The user accepts the compact layout but reports that vertical swipes inside the raw-text box move the whole screen rather than the text box. Alternative-present behavior in this latest build, selection/copy, prediction and other regression checks have not been reverified. No new accuracy measurement is inferred from the screenshots.

Source diagnosis: the screen uses a framework ScrollView and the original read-only selectable TextView is limited to maxHeight 160dp with a vertical scrollbar, but is not hosted in a cooperating inner scroll container. The fix replaces the outer scroll container with AndroidX NestedScrollView and wraps the original TextView in a second NestedScrollView with a 160dp viewport. The text itself uses wrap_content without maxHeight or maxLines; the inner container owns scrolling and its scrollbar. AndroidX nested scrolling is enabled by default and supports handing unconsumed movement to the parent at the edges. Existing text selection, raw text assignment, expand/collapse, restore confirmation, enhancement comparison and explicit ingredient review remain. Reset the inner scroll position when new raw text arrives or the box is reopened. No new dependency (AndroidX Core already in use), no changes to recognition, image enhancement, ViewModel, Room, BDA, DistilBERT, FastAPI or Tailscale. The viewport stays compact even for short raw results (may contain empty space).

Authoring checks: exact previous source hashes, XML structure/IDs, simulated check-only/install/reinstall, staged and locally modified file rejection. These are not Android runtime tests. Acceptance pending: assembleDebug and update APK; expand raw OCR for a long label, swipe up/down within box until first and final text lines are reachable, verify scrolling outside box, selection/copy and collapse/reopen, then verify review/prediction gating and both themes. At inner scroll boundaries the outer screen may continue scrolling intentionally. No commit or push performed. Next checkpoint after device acceptance; multi-product OCR evaluation and I12.4 launcher live verification remain open.

API reference: https://developer.android.com/reference/androidx/core/widget/NestedScrollView .

## 16. I12.5d-1 — Compact inline labels and mixed orientations (prepared)

User confirms independent raw OCR scrolling now works on the physical phone. New real-world development case `ocr_002`: Coke bottle photograph with a narrow inline ingredient heading, curved label, adjacent nutrition panel and vertically oriented consumer information; a separate boxed “CONTAINS CAFFEINE” warning immediately follows ingredients. The app reports “Ingredients not isolated” on repeated scans. This is a safe rejection, but a usability failure. Raw ML Kit text, actual line coordinates, exact input bytes and selector rejection reason were not supplied, so the precise runtime failure path is unknown. Existing code requires a conventional end heading and rejects overlapping rows/global rotation; the pictured layout can violate these assumptions.

Reference transcription from the visible product label (not actual new OCR output):

> CARBONATED WATER, SUGAR, ACIDITY REGULATOR (338), CAFFEINE (8.7 mg/100 g), COLOUR (150d), FLAVOURS (NATURAL FLAVOURING SUBSTANCES).

Exclude the separate boxed caffeine advisory from the ingredient draft, but preserve caffeine and its quantity within the actual ingredient paragraph. The warning remains visible on the package/raw OCR. No nutrition, address, contact details or QR-code text should be included. This is a development fixture; no CER/WER or successful Coke extraction is claimed until actual output is provided.

Implementation: retain the original spatial selection path. For a unique inline Ingredients heading and explicit recognized caffeine advisory, use a bounded local column path instead of global orientation/row ordering. Estimate orientation from the heading's corners; restrict to adjacent lines overlapping the anchor lane, reject intrusive or ambiguous geometry, excessive gaps, and missing or duplicate local advisory boundaries. Recognize exact “CONTAINS CAFFEINE” including a two-line warning with quotation marks; do not use arbitrary “contains” phrases as a boundary. No keyword-based invention of ingredient content. Include both warning lines in the crop geometry when split, so the second pass can attempt to find the same endpoint. If no safe candidate, retain raw OCR and require manual review. Shorten fallback guidance to frame the entire ingredient section rather than demanding both conventional headings. The existing enhancement comparison, explicit user review, scrolling, BDA, DL, backend and networking are unchanged. No new dependencies or training.

Validation: 13 existing spatial tests, 12 existing enhancement tests and 13 new compact-layout tests passed using pure Kotlin/JVM (38 total). New tests cover full/split warning, synthetic sideways and neighboring text, tilted geometry, missing or out-of-column warning, duplicate headings, overlap, rotated intrusion, large gaps, and crop points. Coordinates are synthetic, not extracted from the Coke photo. This targeted rule does not cover every bottle or arbitrary curved/multicolumn label; missing geometry or misrecognized headings/warnings can still cause safe rejection. Text completeness and correctness are not guaranteed by the geometry checks. Android build and actual Coke recognition remain pending. Retest original namkeen image as a regression, then original Coke image and fresh camera captures; capture unchanged candidate text and any offered enhanced reading. If rejected, expand/copy the full OCR text and gather actual geometry in a later diagnostic increment if needed. No Git commit or push performed. I12.4 live launcher verification and wider multi-product OCR benchmark remain open.

## 17. I12.5d-1 — Development checkpoint (3 December 2026)

After receiving the compact-label installer, Gradle test and APK retest instructions, the user reported “done now push the changes” and requested the GitHub checkpoint. This records user-reported completion of the increment; no separate build log, new Coke ingredient transcript, screenshot of successful Coke extraction, namkeen regression transcript, or measured post-change Coke CER/WER was supplied. Accordingly the 38 synthetic JVM tests remain the documented authoring-environment result, and no additional quantitative or product-specific runtime success claim is made here. Earlier user-confirmed independent scrolling, compact UI, spatial extraction and two-pass OCR evidence remains valid within its documented scope.

Technical contribution: the Android OCR pipeline combines pretrained ML Kit recognition with custom geometric text ordering, section and column selection, adaptive padded region-of-interest cropping, bounded scaling and contrast enhancement, a second recognition pass, conservative candidate comparison, and explicit human review. Original text remains available locally in an independently scrollable, read-only panel. The compact-label path extends the original selector to mixed orientations and explicit local caffeine-warning boundaries without new model training. Only reviewed ingredient text and input type are sent for NOVA prediction; no photo is uploaded. No change to the trained DistilBERT model, BDA catalogue, backend, Room schema or Tailscale architecture is required by this OCR increment.

Checkpoint scope: stage OCR benchmark sources and curated text fixture under `src/ocr/`, Android OCR implementation/resources and JVM tests, and `docs/OCR_DEVELOPMENT_REPORT.md` on `MADapp`. Do not stage local benchmark captures, data, credentials, virtual environments or build outputs. Verify branch and staged diff, commit and push from the user's Mac; remote synchronization is not confirmed by this report. This is a development checkpoint, not final submission. Next: expand the paired multi-product OCR benchmark, capture actual Coke output and regression evidence, improve generalization based on observed failures, and decide whether a separate detector or OCR engine comparison is warranted. I12.4 live demo launcher verification remains open.

## 18. I12.5e — Qualified ingredient-heading localisation and final device validation (12 December 2026)

### Problem addressed

The ENO food-label test exposed a localisation failure where the ingredient heading included a parenthesised qualifier:

`Ingredients (per 5 g Sachet):`

The existing heading pattern did not reliably accept this format. The ingredient text could be present in the full ML Kit OCR output while the ingredient-region selector failed to populate the selected ingredient section.

This was a document-localisation problem rather than evidence that ML Kit had failed to recognise all the ingredient text.

### Implementation

Updated `IngredientRegion.kt` with two targeted improvements:

1. Expanded the ingredient-heading pattern to accept an optional parenthesised qualifier between the word Ingredients and its delimiter.
2. Expanded the end-heading pattern to recognise trademark ownership statements, including the wording:

`Trademarks are owned by or licensed to ...`

These changes allow the selector to identify the qualified ingredient heading and stop before the unrelated trademark statement.

The existing geometry-based selection strategy, raw OCR preservation, editable ingredient draft and explicit review workflow remain unchanged.

No new OCR engine, trained CNN, object detector or language model was introduced. The existing DistilBERT NOVA model and backend prediction flow were not modified.

### Regression testing and Android build

The following validation was completed on the development Mac:

- Focused `IngredientRegionTest` passed.
- Complete `testDebugUnitTest` suite passed.
- `assembleDebug` completed successfully.
- Android Studio generated the debug APK successfully.

The updated code was committed as:

`7a429f5 Fix qualified ingredient heading localisation`

Active branch:

`feature/ocr-localisation-improvements`

The updated branch was pushed to GitHub and the previous `feature/ingredient-region-cnn` branch was deleted after the rename.

### Real-device validation

Following APK installation, Ayush reported that the OCR extraction was working accurately on the tested food packages.

The reported validation covered:

- ENO
- Coca-Cola
- Sowbhagya Foods

The ENO test specifically addressed the qualified ingredient heading and the trademark-section boundary. The other package tests provide additional practical validation of the existing ingredient-region selection workflow.

This is user-reported real-device acceptance. Detailed screenshots, unchanged OCR transcripts and independent reference comparisons for all three products were not supplied with this checkpoint. Therefore, no new CER/WER values or generalised accuracy claims are made.

### Final technical contribution

The resulting OCR workflow combines:

- Google ML Kit Latin text recognition.
- Geometry-based ingredient-region localisation.
- Handling of qualified ingredient headings and relevant section boundaries.
- Focused crop-based second-pass OCR and image enhancement.
- Conservative comparison of alternative readings.
- Original full OCR text preservation.
- Editable ingredient text and explicit human review before NOVA prediction.

The custom ingredient-region selection and document-understanding logic is deterministic Kotlin code, not a trained CNN.

### Scope and limitations

This milestone validates the implementation and reported device behaviour on three tested food packages. It does not establish universal ingredient extraction accuracy, allergen-safety completeness or a controlled improvement in CER/WER.

Further evaluation should use a larger product-grouped dataset with independently transcribed ingredient references, unchanged OCR candidates and held-out products.

No changes were made to the BDA pipeline, DistilBERT model, FastAPI backend, Room schema or streaming architecture as part of this milestone.

**Status:** I12.5e implementation, automated Android tests, debug build and reported three-package device validation completed. Wider benchmark expansion remains future work.

## OCR Localisation Integration — 13 December 2026

### Integration summary

- Integration branch: `integration/ocr-localisation`
- Base main commit: `56c4174`
- OCR source branch: `feature/ocr-localisation-improvements`
- OCR implementation commit: `7a429f5`
- OCR documentation commit: `b89d0af`
- Automatic merge completed without conflicts.
- Five documentation whitespace warnings identified.
- Phase 2.5 catalogue and image functionality preserved.
- No backend or database changes introduced by the OCR merge.

### Developer-confirmed device acceptance results

| Test | Result |
|---|---|
| OCR on clear ingredient labels | PASS |
| OCR on rotated labels | PASS |
| OCR on low-quality labels | PASS |
| Ingredient heading localisation | PASS |
| Extracted ingredient text accuracy | PASS |
| Deep-learning NOVA prediction | PASS |
| Barcode scanning | PASS |
| Food Explorer search and browsing | PASS |
| Automatic photographs and thumbnails | PASS |
| Photo credits dialog | PASS |
| Save to library | PASS |

**Device acceptance result: 11/11 passed.**

Previous Phase 2.5 verification:
- Backend regression: 156/156 passed.
- Device acceptance: 15/15 passed.
- Launcher self-test: passed.

These results demonstrate successful functional integration
within the tested scope. They do not establish a quantitative
OCR accuracy improvement across an independent benchmark dataset.

Combined Android build and unit tests: PASS.
Gradle BUILD SUCCESSFUL in 1s.
Final pull request remains pending.
