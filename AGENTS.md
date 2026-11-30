# Agent instructions — GF Bulk Rename Counter

- Purpose: preserve and maintain the owner-supplied WordPress plugin; the bulk-download filter changes returned filenames, not original uploads or entries.
- Source of truth: runtime PHP in repository root and `includes/`; `README.md` explains setup, current behavior, limitations, and testing. Treat the original v2.0.6 behavior as baseline, not as proof of integration compatibility.
- Verification: from repository root run `php tests/verify.php` (requires PHP CLI >= 8.0). This exercises PHP lint and isolated handler regressions only.
- When changing filename logic, add focused tests and inspect duplicate/counter/ZIP-path behavior. Do not silently change ZIP folder semantics, field lookup, or compatibility expectations.
- Do not edit stored uploads, Gravity Forms entries, or WordPress database in repository tests. Do not introduce real credentials, auto-publish a release, or modify plugin version/author/license metadata without an explicit, reviewed reason.
- In PR reports separate source-level PASS from WordPress/Gravity Forms/Bulk Download integration `NOT_PROVEN` unless actually tested. Prose instructions and green CI are not themselves production evidence.

## Focused authentic engineering lab
- Before stopping because local WordPress/GF is unavailable, consider the existing lab if actual host behavior matters. Source-only tasks need not run it.
- From the current authorized lab revision create a dedicated non-protected branch named `experiment/gfbrc-<purpose>`. Review `tests/lab/scenario.sh` and its checked-in PHP scenario. Replace/extend the scenario and bounded evidence for the actual hypothesis; define independent expected behavior, positive and rejecting controls, and synthetic data only. Never use arbitrary remote-command inputs, production access, credentials or paid resources.
- A push to that branch triggers `.github/workflows/focused-wordpress-lab.yml` (no new PR/merge). Shared pinned provisioning is under `tests/lab/provision/`; the installed candidate is built from the exact checked-out tree. Do not copy the formal workflow or place unrelated product experiments on the formal branch.
- Find the exact push Run and Attempt in GitHub Actions; inspect executed steps and download `focused-lab-<run>-<attempt>`. Verify artifact digest, identity.json, observations.json and status.json. Check actual observations against the hypothesis: scenario execution success alone is not a product PASS. No raw logs, licensed dependency packages, secrets or real data in artifacts.
- Verified focused baseline: push Run 46408967838 / Attempt 1, Head cbc4958f297a8a72c0a3db7cc44f82358b285834, independently retrieved synthetic evidence reproduced PR53-004 (default request-local cache). Persistent cache, other environment and full product scope are not proven.
- Focused runs are never formal qualification. Keep formal exact-Head PR and workflow_dispatch gates, independent Oracle and release consumer unchanged. Do not merge, release, deploy or publish without explicit authority. Fresh-specialist independent use still needs a separate authorized assignment.
