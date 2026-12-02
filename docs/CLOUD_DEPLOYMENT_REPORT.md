# IngrediScope — Cloud deployment feasibility

**Living technical report | Revision 0.4 | 3 December 2026 | Remote APK user-confirmed; supervised demonstration launcher prepared**

Repository: `Ayushbms05/food-facts-project`  
Branch: `MADapp`  
Proposed path: `docs/CLOUD_DEPLOYMENT_REPORT.md`

## 1. Objective and measured baseline

Enable Android APK access over the internet without requiring the same Wi-Fi. Preserve the existing Kotlin/XML application, Room, FastAPI, PostgreSQL, trained DistilBERT, and local Spark/Kafka research pipeline. User has an existing Google Cloud billing account and Pub/Sub-triggered billing-unlink automation; no new-user credits assumed. Existing Settings verification and UI Git checkpoint are not yet evidenced in the current conversation.

Backend report §7.21 (I8.4b) records total relation sizes (including indexes and auxiliary storage): off_products 7,207,714,816 bytes; curated_links 297,189,376 bytes; barcode_conflicts 32,768 bytes. Total 7,504,936,960 bytes = 6.989 GiB. This is not the entire database, WAL, export or Docker volume. There are 4,693,098 accepted OFF rows, not unique products. DL handover §16 records model directory size 256.11 MB. Linux CPU inference resource requirements are unmeasured.

## 2. Monthly cost scenario

Assumptions: 730 hours/month; Mumbai; single-zone Cloud SQL Enterprise shared-core; 20 GiB SSD planning allocation, 10 GiB used backup allowance; request-based Cloud Run, 1 vCPU and 2 GiB memory (subject to CPU/container benchmark), min instances 0, max 1 initially; 10,000 requests/month; low egress, no GPU, no cloud Kafka/Spark; INR planning conversion 100/USD, not a verified exchange quote; GST 18% if applicable. No new-customer credits. Free tier availability across existing billing account must be checked.

| Item | Monthly INR before GST |
|---|---:|
| db-f1-micro compute ($0.0126/h x 730 x 100) | 920 |
| 20 GiB SSD (regional rate unverified; planning allowance) | 340–450 |
| Used backups (planning allowance) | 80–120 |
| Cloud Run light traffic | 0–100 |
| Artifact Registry | 10–40 |
| Firebase Authentication and optional small Firestore usage | 0 within applicable quotas |
| Networking/logging/miscellaneous | 0–100 |
| Total including assumed GST, rounded | 1,600–2,050 |

The db-g1-small ($0.042/h, 1.7 GiB RAM) scenario is about INR 4,100–4,600/month including GST. db-f1-micro has 0.6 GiB RAM; import and query feasibility is unverified, no shared-core SLA. These are estimates, not limits or provider quotes. Actual regional INR SKUs, storage, backups, build costs, IPs, egress, consumed free quotas and additional resources can change the bill. A stopped SQL instance still incurs storage and possible IP charges. A separate short-lived cloud demonstration (e.g. 48 hours of instance compute, storage retained only for two days) could cost a few hundred rupees after allowing for ancillary usage, but requires deployment and teardown effort; do not provision without a reviewed calculator estimate.

## 3. Alternatives and decision recommendation

- Same Wi-Fi: INR 0 additional cloud fees. Mac online; no cloud credentials; restrict API to trusted LAN and keep database/Kafka loopback. No remote access.
- Private Tailscale network: INR 0 subscription on eligible noncommercial Personal plan (up to six users per published pricing), plus existing internet/electricity. Mac remains online. Authorized team phones install Tailscale and use its private network; no public API or router port forwarding. Configure restricted access only to API port, private HTTPS where feasible, and no database exposure. Not a standalone public APK.
- Managed cloud: phone only needs internet; Mac may be off. Higher recurring costs, Linux CPU migration, database import verification, auth, quotas, privacy and operations needed.
- A read-only SQLite serving copy packaged in Cloud Run is a possible later cost-saving design, not implemented. Would require new export, index/lookup parity, conflict handling, image/storage sizing, cold-start/memory testing and license/attribution review. Keep PostgreSQL as canonical; do not assume deployment is free.

Recommendation: private Tailscale for noncommercial team demos if eligible, keep same-Wi-Fi fallback, retain Room; defer Firebase sync and managed cloud unless independent uptime is essential. User has not yet chosen deployment option. No resource creation, account changes, code changes, or Git operations performed.

## 4. Safety and cost controls

Existing Pub/Sub billing unlink is not a hard cap: notification/reporting delay can exceed the threshold, and disabling billing can lead to deletion. Scope a dedicated project and budget; do not unlink billing for unrelated projects. Keep local source and database backups. Require API auth/rate limiting/body limits, minimal logs without ingredients, TLS, restricted SQL account, no public PostgreSQL/Kafka; no automatic real scan telemetry. Firebase sync only with explicit user choice and proper per-user rules, deletion and conflict handling. Check source license obligations before distributing a catalogue copy. No raw data, model weights, secrets or database dumps in Git.

## 5. Sources checked

- Local `docs/BACKEND_DEVELOPMENT_REPORT.md`, §7.21; `docs/DEEP_LEARNING_PROJECT_HANDOVER.md`, §16.
- https://cloud.google.com/sql/pricing
- https://instances.usage.ai/gcp/sql/region/asia-south1 (regional compute rates; third-party catalogue extract, verify in console)
- https://cloud.google.com/run/pricing
- https://cloud.google.com/artifact-registry/pricing
- https://firebase.google.com/pricing/
- https://firebase.google.com/docs/firestore/quotas
- https://docs.cloud.google.com/sql/docs/postgres/start-stop-restart-instance
- https://docs.cloud.google.com/billing/docs/how-to/disable-billing-with-notifications
- https://docs.cloud.google.com/billing/docs/resources/vat-overview
- https://tailscale.com/pricing

Next: user chooses cost/availability tradeoff; verify Settings and save UI checkpoint before changing connectivity. If cloud chosen, verify current catalogue sizing and exact console quote, test Linux CPU memory and latency before provisioning.

## 6. I12.2 — Selected private remote connectivity (3 December 2026)

The user explicitly selected Tailscale private connectivity and requested that the existing Android UI work be saved to GitHub first. The cost scenarios above are retained as historical feasibility analysis; permanent Google Cloud hosting and Firebase synchronization are deferred. No cloud or Tailscale resources have been provisioned by this report.

Use eligible non-commercial Personal plan (six users); Mac and authorized Android devices must be online and connected to the same tailnet, not necessarily the same Wi-Fi. Keep FastAPI on 127.0.0.1:8000. Use foreground Tailscale Serve to reverse-proxy this port via a private HTTPS *.ts.net URL. Do not use Funnel, public port forwarding, exit nodes, subnet routes or bind PostgreSQL/Kafka to external interfaces. Restrict access to the authorized devices/users and API HTTPS port, reviewing existing ACLs/grants before adding teammates; default tailnet permissions can be broader than intended. HTTPS certificates may publish the hostname in public certificate transparency logs, so avoid sensitive machine names. Room remains local; no automatic telemetry, cloud sync or user accounts added.

Acceptance stages: (1) verify Settings theme persistence and comparison disclaimer if not already checked; stage only intended Android source/resources, README and Streamlit branding and reports, then commit/push MADapp and confirm clean synchronized status; (2) install and connect official Tailscale clients, verify Personal plan, start existing local PostgreSQL and API, check local /health and known catalogue lookup; (3) run Tailscale Serve in a separate terminal, verify private HTTPS URL from phone browser with Wi-Fi disabled and mobile data enabled; (4) adapt both Android API clients to a shared debug-only HTTPS endpoint configuration, keep emulator fallback and release restrictions, test lookup, prediction, disconnect behavior and saved records. Step 4 is not implemented yet. Keep device-specific endpoint configuration and secrets out of Git. Do not share credentials, auth keys or private configuration in logs.

Official references: https://tailscale.com/pricing ; https://tailscale.com/docs/features/tailscale-serve ; https://tailscale.com/docs/reference/tailscale-cli/serve ; https://tailscale.com/docs/install/mac ; https://tailscale.com/docs/use-cases/application-testing/share-local-dev-server-with-team .

Status: architecture selected, Git checkpoint and actual network tests pending. No verified remote APK functionality or uptime guarantee yet. Mac sleep/offline, VPN conflicts, tailnet permissions and network conditions can interrupt service. Stop foreground Serve with Ctrl+C when no longer needed.

| Revision | Date | Change |
|---|---|---|
| 0.1 | 2026-12-03 | Cloud cost feasibility and alternatives |
| 0.2 | 2026-12-03 | Tailscale selected; private HTTPS and phased verification plan |


## 7. I12.3 — Phone browser connectivity and Android client preparation (3 December 2026)

User confirmed both devices registered and connected after a mobile hotspot test; original network control-plane TLS timeout and DERP map failure were observed. Actual root cause not established. Foreground Serve was stopped with Ctrl+C; after background configuration the user reported a JSON response on the phone browser. This verifies reported browser connectivity, not yet independent-network APK access or prediction. Mac and phone must remain connected; FastAPI and PostgreSQL remain on loopback.

Run `tailscale serve --bg 8000` to configure the private HTTPS reverse proxy independently of the terminal. `tailscale serve status` displays it; `tailscale serve --https=443 off` removes the HTTPS proxy, and `tailscale down` disconnects the device. These do not stop FastAPI or PostgreSQL. Do not use Funnel. Keep personal hostnames, auth keys and credentials out of source and reports.

Prepared shared Android origin settings for both API clients, with explicit selection, HTTPS only for remote mode, emulator fallback by user selection, and a database-only health test. See backend-app integration report. Verify actual APK build, health, barcode lookup, reviewed-text prediction, network separation, offline handling, and persistence before claiming completion. Do not invite other users before verifying tailnet access policy and reviewing all exposed API routes. No cloud resources provisioned or additional hosting costs introduced.

| 0.3 | 2026-12-03 | Browser HTTPS user-confirmed; Android origin configuration prepared |

## 8. I12.4 — Remote APK confirmed; repeatable demonstration startup

The user confirmed both catalogue and AI requests work from the physical Android APK after configuring the private HTTPS endpoint. Independent network conditions and camera/OCR paths were not separately logged. No paid cloud deployment or Firebase synchronization has been introduced.

The new macOS `src.integration.phone_demo` module supervises the existing local backend, PostgreSQL and an ephemeral foreground Tailscale Serve session. It does not use Funnel, public forwarding, cloud credentials, or automatically alter tailnet policies. Existing background Serve must be disabled once (`tailscale serve --https=443 off` only after confirming it is the prior demo proxy). The launcher refuses other Serve/Funnel configuration. Start, status and stop commands are described in the backend-app report; the stop request is scoped to an active launcher session. Existing Docker Desktop and Tailscale login stay available; database is stopped only if this session started it. The local database and model remain unchanged.

Offline fixture checks and Python syntax passed; live orchestration remains pending. No hard uptime guarantee: the Mac must stay awake and online, tailnet clients must be connected, and network/ACL changes may interrupt service. Before adding teammates, scope access and inspect all forwarded API routes. No hostname, authentication key or local credentials in source. No new cloud resources or paid hosting.

| 0.4 | 2026-12-03 | APK connectivity user-confirmed; launcher prepared. |
