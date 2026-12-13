=== Gravity Forms Bulk Rename Counter ===
Tags: gravity forms, bulk download, rename files, counter
Requires at least: 5.8
Tested up to: 6.8
Stable tag: 2.4.2
Requires PHP: 8.0
License: GPL-2.0-or-later

Rename Gravity Forms downloads with legacy counters or per-form rules using a separate verified flat ZIP.

== Description ==

The original **Bulk Download for Gravity Forms** action keeps its existing `d[COUNTER_VALUE].extension` Legacy behavior. Separate verified flat ZIP actions support **Selected**, **All matching Entries**, **NEW**, **ALL**, and **Recent N**. Independent ZIPs support per-form Legacy, Single Field and Composite naming rules. Original uploads and Gravity Forms Entries are not modified.

**Features:**
- Settings page to select target form (optional) and counter field ID.
- Uses WordPress Settings API.
- Uses WordPress gettext for interface messages and bundles Persian (`fa_IR`) PO/MO translations.
- Requires Gravity Forms and Bulk Download for Gravity Forms; does not bundle them.
- Preserves the original Legacy filename hook and its existing duplicate handling.
- **Selected:** use **Download Flat ZIP with Rename** on explicitly checked Entry rows on the visible page. Selections from other pages are not retained automatically.
- **All matching Entries:** use **All matching Entries (Flat ZIP only; maximum 500)** with the same independent bulk action to include the current form's supported search/filter matches across pages, regardless of checked rows.
- **NEW:** Check NEW for eligible newly created Entries not already known or covered under NEW history; it is not a last-download date filter. The first check includes existing active Entries as an initial, unacknowledged batch. Files attached later to previously known Entries do not make them NEW.
- **ALL:** Check ALL to preview all currently active Entries in the whole form, ignoring search/filters, pagination, selected rows and NEW history. Download ALL ZIP can be repeated independently of NEW; it never advances NEW coverage.
- **Recent N:** Choose 50, 100, 200 or 500 active Entries in the whole form, starting with the highest Entry ID. Search, filters, pages, checked rows and NEW acknowledgment history do not limit the download.
- Shows Entry, eligible file and file-free Entry counts separately; one Entry can contain zero or multiple eligible files. Missing/unsafe uploads, changed source content or unverified scope fail visibly rather than knowingly providing a partial verified ZIP.
- Offers per-form Legacy / Single Field / Composite naming only for independent flat ZIP downloads.
- Removes its own settings and NEW coverage/pending options only on explicit uninstall, not deactivation.

== Installation ==
1. Upload the plugin folder to `/wp-content/plugins/`.
2. Activate Gravity Forms and Bulk Download for Gravity Forms, then activate this plugin.
3. Go to **Settings → GF Bulk Rename** to configure the Legacy counter and optional per-form rules.
4. Open **Forms → Entries** for a form. The File downloads and naming workspace shows the current form, its effective naming rule and five independent download choices. Choosing an intent only changes the guidance/panel; it does not select rows, change filters, send a request or acknowledge NEW. The original native Bulk Download action remains separate and uses only the original global Legacy naming settings. All five independent ZIP methods use the effective per-form Legacy / Single Field / Composite rule. Examples are illustrative, not actual filename previews; missing counters and collisions can change final names. Invalid Single Field or Composite naming values stop preparation.
5. For **Selected**, choose Selected in the workspace, check the desired rows on the current page, clear all-matching selection, select **Download Flat ZIP with Rename** in Bulk Actions, and Apply. For **All matching**, choose All matching in the workspace, enable the all-matching control, select the same independent action and Apply. The effective native controls, not the intent chooser, determine scope. Review the final confirmation: all matching includes the current supported search/filter across pages, regardless of checked rows. If more than 500 match, narrow the filters. An unavailable or unsupported scope must not be treated as a successful download.
6. For **Recent N**, choose Recent N in the workspace, then choose 50, 100, 200 or 500, click **Check Recent N**, review requested and actual active Entry counts, eligible files and Entries without files, then **Confirm and download Recent N ZIP** when files exist. The whole form is searched by highest Entry ID, independent of filters or NEW. Check again if the preview expires or changes, or to download again.
7. For **NEW**, choose NEW in the workspace, then click **Check NEW** and review the Entry/file/file-free counts and the diagnostic. NEW follows its own creation/receipt history, not the last download; the initial batch may include existing active Entries. A late attachment to a previously known Entry is not a new Entry. No observed mismatch means only that the bounded check found none; expected exclusions follow the NEW contract; confirmed discrepancies or inconclusive results require attention before confirmation. The diagnostic is not proof of receipt. Review relevant Entry/field/occurrence details and native Entry links when available and permitted. File-free review lists Entries with no eligible file in the actual plan, not independent proof of absent uploads. Review these even in a mixed ZIP batch. If a discrepancy remains, confirming may exclude those Entries from later NEW downloads; inspect and recheck when appropriate.
8. For NEW with files, click **Download verified ZIP**, save it and independently check the actual saved archive. HTTP success and the browser hash check do not prove that the local file was saved or inspected. If you download again, ensure the saved and reviewed archive still represents the current prepared operation. A failed repeat does not prove a prior valid archive was lost; follow any recheck instruction before proceeding. Only then tick the explicit receipt/review checkbox and click **Confirm receipt and advance NEW**. This changes NEW coverage irreversibly. A file-free batch has no empty ZIP; review the listed Entries and explicitly confirm. An empty initial batch can record the initial baseline; a later check with no new Entries needs no ACK. NEW operations expire after 15 minutes; recheck after expiration or changes. If ACK status is unknown, it may already be recorded: reload Entries and Check NEW before confirming again. A later empty result alone does not establish historical receipt.
9. For **ALL**, choose ALL in the workspace, then click **Check ALL**, review whole-form counts, then **Download ALL ZIP** and confirm. It uses all current active Entries and eligible files, ignores filters, row selection and NEW history, has a short-lived (10-minute) signed preview, and can be repeated; there is no empty ZIP for a file-free form. Selected, All matching, Recent N and ALL never confirm or advance NEW. If NEW exceeds its 500-Entry limit, these other methods may help retrieve files but do not unblock or advance NEW; narrowing filters does not narrow NEW.

**Safety and hosting limitations:** Selected/all-matching Flat ZIP requests are limited to 500 Entries; NEW is limited to 500 eligible Entries per operation, 50,000 enumerated Entry identities, 1 MiB stored coverage and 128 MiB verified ZIP. NEW does not silently split oversized batches or mark undownloaded Entries covered. ALL has **no 500-Entry cutoff**, but is a single synchronous ZIP operation, not an unlimited-capacity promise. ALL checks available PHP memory, execution-time budget and temporary disk before writing; host/proxy timeouts, large files or disk exhaustion may still prevent completion. A blocked full-form operation fails rather than deliberately returning only the first 500. Local upload files, transactional Gravity Forms Entry storage (InnoDB), PHP ZipArchive and writable WordPress temporary storage are required; remote/offloaded uploads, external persistent object caches and untested hosts are not certified. ZIP contents are verified before response headers where supported; interrupted network delivery after streaming starts and actual retention on your device cannot be guaranteed.

**Privacy:** Values selected for Single Field / Composite naming appear in ZIP filenames. Do not choose personal or sensitive fields unless sharing those values with recipients is intended. Invalid or missing naming values stop the independent ZIP with an error.

== Changelog ==

= 2.4.2 =
* Add a self-guided Entries download and naming workspace with clearer guidance for the five existing independent ZIP methods, keeping native Legacy separate.
* Improve NEW diagnostic and Entry Review guidance, including file-free Entries, explicit receipt/ACK safety and uncertainty recovery.
* Clarify effective naming rules and download scope without changing the existing download intents or NEW coverage contract.

= 2.4.1 =
* Release candidate; see reviewed GitHub changes for details.

= 2.4.0 =
* Add a bounded, read-only Check NEW cross-check of eligible Entry identities and file occurrences against the actual NEW selection and plan. Show localized mismatch, expected-exclusion and inconclusive diagnostics without changing NEW eligibility, ZIP planning, coverage or ACK.
* Add Recent N verified flat ZIP downloads for the latest 50, 100, 200 or 500 active Entries by descending Entry ID, independent of search, filters, pagination, checked rows and NEW history.
* Bind each Recent N preview to the form, operator session, selected Entries and file plan for a one-use download within ten minutes. Show Entry/file/file-free counts; reject stale or unsafe requests and do not create empty ZIPs.
* Extend authentic WordPress, Gravity Forms and Chromium regression tests for NEW source-to-ZIP conservation and identity reconciliation, Recent N download integrity, zero-active or trashed-only forms, file-free Entries and reversible cache-boundary diagnostics.

= 2.3.3 =
* Fix NEW ZIP download filenames: use the operation's UTC creation timestamp and a short hash of its random operation ID so independent operations have distinct filenames even with the same Entry/file counts and timestamp, while retries of the same operation keep a stable filename.

= 2.3.2 =
* Make the WordPress Settings page more compact and beginner-friendly, with clear separate actions to load a form's settings, save Legacy settings, and save a per-form naming rule.
* Present the two practical download/naming decisions first; clarify normal naming status and add short, illustrative Legacy, Single Field and Composite filename examples in Persian and English.
* Improve the responsive Gravity Forms Entries guide and NEW/ALL panels with clearer first-use descriptions and balanced card sizing, while keeping the complete irreversible NEW receipt warning visible.
* Preserve all existing download scopes, original uploads/Entries, filename generation, ZIP verification, independent Settings persistence, NEW coverage/ACK and ALL isolation; extend authentic browser tests for RTL, keyboard use and a 14-field Composite form.

= 2.3.1 =
* Improve the WordPress Settings interface with clearer section hierarchy, tighter label/control alignment and responsive Single Field / Composite configuration.
* Align the Gravity Forms Entries guide and independent NEW / ALL cards with consistent headings, action placement, spacing and RTL/mobile layout.
* Add short English and Persian filename examples to explain Legacy counter, Single Field and ordered Composite naming to first-time operators.
* Preserve existing settings persistence, host Bulk Download, Selected / All matching, NEW with separate irreversible receipt acknowledgment, ALL, ZIP integrity and original uploaded files / Entries.

= 2.3.0 =
* Improve WordPress-native administration with direct Settings and Gravity Forms navigation, clear effective per-form naming status, and guidance for inherited Legacy defaults versus Single Field / Composite rules.
* Add contextual Entries help for Legacy, Selected, filtered all-matching, NEW with separate irreversible receipt acknowledgment, and independent ALL, including explanations of unchanged filenames and file-free Entries.
* Bundle complete Persian (`fa_IR`) gettext PO/MO translations for administration, download controls, statuses and errors, including Owner-approved NEW/ACK safety wording.
* Preserve existing naming, ZIP integrity, authorization, NEW coverage and ALL isolation behavior without modifying stored uploads or Gravity Forms Entries.

= 2.2.0 =
* Add creation-only **NEW** incremental flat ZIP download with separate explicit receipt acknowledgment and atomic confirmed coverage advancement; previously known Entries do not become NEW when files are added later.
* Add independent, repeatable **ALL** whole-form flat ZIP download, ignoring filters and NEW history, with signed preview and full-source verification; no 500-Entry truncation.
* Preserve native Legacy, manual Selected, filtered all-matching, per-form naming and original uploaded files/Entries. Fail visibly for unsafe, changed or unserviceable download scopes.

= 2.1.1 =
* Fix independent Flat ZIP selection across Gravity Forms Entry List pages with an explicit All matching Entries option for the current form, search and filters (maximum 500 Entries per request).
* Preserve manually checked current-page selection and the existing Legacy, Single Field, Composite and native Bulk Download workflows.
* Reject invalid or changed matching scopes and oversized requests before sending a partial ZIP; distinguish selected Entry count from ZIP file count.

= 2.1.0 =
* Add a separate, verified flat ZIP download with integrity checks and safe filename collision handling.
* Add per-form Legacy, Single Field and ordered Composite filename rules for the independent ZIP.
* Preserve the original Bulk Download Legacy workflow and original uploaded files/Entries.
* Verify clean uninstall, deactivation, rollback and independent download behavior in authentic WordPress CI.

= 2.0.6 =
* Removed all dependencies on `rgar()` and any helper functions. Direct array access is used for maximum compatibility.

= 2.0.5 =
* Added duplicate filename handling and opcache reset on activation.

= 2.0.4 =
* Fixed rgar() undefined function error.

= 2.0.3 =
* Fixed dependency check using BDFGF_VERSION.

= 2.0.2 =
* Fixed autoloader file naming.

= 2.0.1 =
* Fixed private const issue.

= 2.0.0 =
* Complete rewrite.
