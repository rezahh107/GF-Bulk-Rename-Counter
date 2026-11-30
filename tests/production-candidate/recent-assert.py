"""Independent occurrence-preserving Recent N ZIP Oracle.

The authoritative fixture evidence is created by recent-evidence.php from genuine
GF entries and original synthetic source bytes *before* deliberate mutations.
This validator must never consume the production ZIP Plan as an expectation.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import os
import json
from pathlib import Path
import re
import sys
import zipfile

BASE = "dd4e91abb3388a96fb5fc5d0bbe63d2d80cafc1f"
LABELS = ("50", "100", "200", "500", "exact500", "after-ack")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
HEX40 = re.compile(r"[0-9a-f]{40}\Z")
NAME = re.compile(r"[a-zA-Z0-9_-]+\.txt\Z")


class OracleError(Exception):
    """A non-vacuous mismatch or invalid evidence, not a PASS."""


def require(ok: bool, reason: str) -> None:
    if not ok:
        raise OracleError(reason)


def source_record(record: dict, kind: str, form_id: int) -> tuple:
    require(isinstance(record, dict), f"INVALID_EVIDENCE {kind}: not an object")
    for key in ("form_id", "entry_id", "field_id", "slot", "url", "source_path", "size", "sha256", "candidate"):
        require(key in record, f"INVALID_EVIDENCE {kind}: missing {key}")
    require(type(record["form_id"]) is int and record["form_id"] == form_id,
            f"INVALID_EVIDENCE {kind}: wrong GF form identity")
    entry_id, field_id, slot = (record[k] for k in ("entry_id", "field_id", "slot"))
    require(type(entry_id) is int and entry_id > 0 and
            type(field_id) is int and field_id in (1, 2) and
            type(slot) is int and slot >= 0,
            f"INVALID_EVIDENCE {kind}: invalid occurrence identity")
    require(isinstance(record["url"], str) and record["url"].startswith("http"),
            f"INVALID_EVIDENCE {kind}: missing source URL")
    require(isinstance(record["source_path"], str) and Path(record["source_path"]).is_absolute(),
            f"INVALID_EVIDENCE {kind}: source path")
    require(type(record["size"]) is int and record["size"] >= 0 and
            isinstance(record["sha256"], str) and HEX64.fullmatch(record["sha256"]),
            f"INVALID_EVIDENCE {kind}: source size/hash")
    require(isinstance(record["candidate"], str) and NAME.fullmatch(record["candidate"]),
            f"INVALID_EVIDENCE {kind}: unsafe or unknown synthetic naming candidate")
    return (entry_id, field_id, slot)


def verify_source(record: dict, source_root: Path) -> None:
    path = Path(record["source_path"])
    require(path.is_file(), f"SOURCE_MISSING {record['entry_id']}:{record['field_id']}:{record['slot']}")
    # A self-consistent but forged expected record must not read outside the
    # independent synthetic source root (including via symlinks).
    require(path.resolve() == path and path.parent == source_root,
            f"INVALID_EVIDENCE synthetic source escapes expected root: {path.name}")
    # Read original source bytes independently of any ZIP or production Plan.
    data = path.read_bytes()
    require(len(data) == record["size"] and hashlib.sha256(data).hexdigest() == record["sha256"],
            f"SOURCE_CHANGED {record['entry_id']}:{record['field_id']}:{record['slot']}")


def trusted_source_root() -> Path:
    # Authority comes from lab configuration, NEVER from the submitted fixture.
    value = os.environ.get("BRC_TRUSTED_SOURCE_ROOT", "")
    require(bool(value) and Path(value).is_absolute(),
            "INVALID_EVIDENCE missing independent trusted laboratory source root")
    root = Path(value)
    require(root.is_dir() and root.resolve() == root,
            "INVALID_EVIDENCE trusted source root missing or noncanonical")
    return root


def authenticate_context(oracle: dict, mode: str) -> dict:
    require(mode in ("synthetic", "authentic"), "INVALID_EVIDENCE invalid evidence mode")
    if mode == "synthetic":
        require(oracle.get("evidence_class") == "SYNTHETIC_COMPONENT",
                "INVALID_EVIDENCE synthetic fixture may not claim authentic GF provenance")
        # Deliberately ignore CI-like variables; they are not proof of CI.
        return {"evidence_class": "SYNTHETIC_COMPONENT", "run_id": oracle["run_id"],
                "attempt_id": oracle["attempt_id"]}
    require(oracle.get("evidence_class") == "AUTHENTIC_GF",
            "INVALID_EVIDENCE authentic mode requires genuine GF producer provenance")
    require(os.environ.get("GITHUB_ACTIONS") == "true" and
            os.environ.get("GITHUB_REPOSITORY") == "rezahh107/GF-Bulk-Rename-Counter",
            "INVALID_EVIDENCE authentic qualification requires GitHub runner identity")
    head = os.environ.get("BRC_CANDIDATE_HEAD", "")
    require(bool(HEX40.fullmatch(head)) and head == oracle.get("head"),
            "INVALID_EVIDENCE authentic Head missing/stale/mismatched")
    for envvar, key in (("GITHUB_RUN_ID", "run_id"), ("GITHUB_RUN_ATTEMPT", "attempt_id")):
        envval = os.environ.get(envvar, "")
        require(envval.isdecimal() and int(envval) > 0 and oracle.get(key) == envval,
                f"INVALID_EVIDENCE authentic {key} missing/stale/mismatched")
    return {"evidence_class": "AUTHENTIC_CHROMIUM", "run_id": oracle["run_id"],
            "attempt_id": oracle["attempt_id"]}


def verify_browser_receipt(lab: Path, label: str, oracle: dict,
                           archive: Path, checked: dict, mode: str) -> dict:
    # Component tests can invoke this directly; only run() in authentic mode
    # uses the result to qualify a real browser-received archive.
    require(mode == "authentic", "INVALID_BROWSER_RECEIPT authentic-only receipt binding")
    receipt_file = lab / "reports" / f"recent-download-{label}.json"
    require(receipt_file.is_file(), f"MISSING_BROWSER_RECEIPT {label}")
    try:
        receipt = json.loads(receipt_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise OracleError(f"INVALID_BROWSER_RECEIPT {label}: {exc}") from exc
    require(isinstance(receipt, dict), f"INVALID_BROWSER_RECEIPT {label}: not an object")
    require(receipt.get("evidence_class") == "AUTHENTIC_CHROMIUM" and
            receipt.get("producer") == "playwright-download-event",
            f"INVALID_BROWSER_RECEIPT {label}: missing genuine receipt provenance")
    require(receipt.get("case_id") == label and receipt.get("head") == oracle["head"] and
            receipt.get("run_id") == oracle["run_id"] and
            receipt.get("attempt_id") == oracle["attempt_id"],
            f"INVALID_BROWSER_RECEIPT {label}: case/Head/Run/Attempt mismatch")
    requested_n = "50" if label == "after-ack" else "500" if label == "exact500" else label
    supplied_name = receipt.get("download_file_name")
    require(isinstance(supplied_name, str) and
            supplied_name.startswith(f"gfbrc-recent-{requested_n}-") and
            supplied_name.endswith(".zip") and "/" not in supplied_name and "\\" not in supplied_name,
            f"INVALID_BROWSER_RECEIPT {label}: browser suggested filename mismatch")
    require(receipt.get("archive_name") == archive.name and
            type(receipt.get("archive_bytes")) is int and receipt["archive_bytes"] > 0 and
            isinstance(receipt.get("archive_sha256"), str) and
            HEX64.fullmatch(receipt["archive_sha256"]) is not None,
            f"INVALID_BROWSER_RECEIPT {label}: archive identity malformed")
    require(receipt["archive_bytes"] == archive.stat().st_size,
            f"INVALID_BROWSER_RECEIPT {label}: archive size mismatch")
    require(receipt["archive_sha256"] == checked["archive_sha256"],
            f"INVALID_BROWSER_RECEIPT {label}: archive digest mismatch")
    return {"receipt_sha256": hashlib.sha256(receipt_file.read_bytes()).hexdigest(),
            "receipt_path": str(receipt_file)}


def read_evidence(lab: Path, mode: str) -> tuple[dict, dict]:
    raw_bytes = (lab / "recent-fixture.json").read_bytes()
    checksum = (lab / "recent-oracle-fixture.sha256").read_text(encoding="ascii").strip()
    require(bool(HEX64.fullmatch(checksum)) and hashlib.sha256(raw_bytes).hexdigest() == checksum,
            "INVALID_EVIDENCE original GF snapshot digest mismatch or missing")
    raw = raw_bytes.decode("utf-8")
    fixture = json.loads(raw)
    require(isinstance(fixture, dict), "INVALID_EVIDENCE fixture object")
    oracle = fixture.get("oracle")
    require(isinstance(oracle, dict) and oracle.get("schema") == 2,
            "INVALID_EVIDENCE missing independent GF oracle v2")
    require(oracle.get("repo") == "rezahh107/GF-Bulk-Rename-Counter" and
            oracle.get("baseline") == BASE,
            "INVALID_EVIDENCE repository/base binding")
    require(isinstance(oracle.get("head"), str) and HEX40.fullmatch(oracle["head"]),
            "INVALID_EVIDENCE missing exact target Head")
    require(isinstance(oracle.get("case_id"), str) and oracle["case_id"],
            "INVALID_EVIDENCE missing laboratory case identity")
    require(all(isinstance(oracle.get(k), str) and oracle[k]
                for k in ("run_id", "attempt_id", "lab_id", "wordpress_version", "php_version",
                          "bulk_version", "dependency_identity_report")),
            "INVALID_EVIDENCE incomplete attributable run/lab/dependency metadata")
    context = authenticate_context(oracle, mode)
    require(type(oracle.get("main_form_id")) is int and oracle["main_form_id"] > 0 and
            type(oracle.get("small_form_id")) is int and oracle["small_form_id"] > 0 and
            oracle["main_form_id"] != oracle["small_form_id"],
            "INVALID_EVIDENCE missing distinct genuine form identities")
    source_root = trusted_source_root()
    require(isinstance(oracle.get("source_root"), str) and
            oracle["source_root"] == str(source_root),
            "INVALID_EVIDENCE fixture-recorded root differs from trusted configuration")
    require(isinstance(oracle.get("main"), list) and len(oracle["main"]) == 501,
            "INVALID_EVIDENCE missing 501 genuine active Entries")
    require(isinstance(oracle.get("small"), list) and len(oracle["small"]) == 6,
            "INVALID_EVIDENCE missing genuine small-form Entries")
    for form, entries, form_id in (("main", oracle["main"], oracle["main_form_id"]),
                                   ("small", oracle["small"], oracle["small_form_id"])):
        ids = []
        seen_occurrences = set()
        for row in entries:
            require(isinstance(row, dict) and type(row.get("id")) is int and row["id"] > 0,
                    f"INVALID_EVIDENCE {form}: Entry")
            require(type(row.get("form_id")) is int and row["form_id"] == form_id,
                    f"INVALID_EVIDENCE {form}: wrong Entry form identity")
            require(isinstance(row.get("occurrences"), list), f"INVALID_EVIDENCE {form}: occurrence list")
            ids.append(row["id"])
            for record in row["occurrences"]:
                ident = source_record(record, form, form_id)
                require(ident[0] == row["id"] and ident not in seen_occurrences,
                        f"INVALID_EVIDENCE {form}: duplicated/misattributed slot identity")
                seen_occurrences.add(ident)
                verify_source(record, source_root)
        require(ids == sorted(set(ids), reverse=True),
                f"INVALID_EVIDENCE {form}: highest-active-ID ordering or duplicate Entry")
    return oracle, context


def expected_occurrences(oracle: dict, label: str) -> tuple[list[int], list[dict]]:
    if label == "after-ack":
        entries = oracle["small"]
    elif label == "exact500":
        entries = oracle["main"][1:]
    else:
        entries = oracle["main"][:int(label)]
    ids = [row["id"] for row in entries]
    ordered = [dict(item) for entry in entries for item in entry["occurrences"]]
    # This is the bounded fixture's documented single-field-name policy, NOT
    # an import from Flat_Zip_Download::plan or its output membership.
    reserved = {item["candidate"].casefold() for item in ordered}
    used = set()
    for item in ordered:
        name = item["candidate"]
        if name.casefold() in used:
            stem = name[:-4]
            for n in range(10001):
                candidate = f"{stem}-{item['entry_id']}{('-' + str(n)) if n else ''}.txt"
                if candidate.casefold() not in reserved and candidate.casefold() not in used:
                    name = candidate
                    break
            else:
                raise OracleError("INVALID_EVIDENCE expected name cannot be disambiguated")
        require(NAME.fullmatch(name) is not None, "INVALID_EVIDENCE unsafe derived member")
        used.add(name.casefold())
        item["member_name"] = name
    return ids, ordered


def verify_archive(path: Path, expected: list[dict]) -> dict:
    require(path.is_file(), f"MISSING_ARCHIVE {path.name}")
    archive_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    observed = Counter()
    try:
        with zipfile.ZipFile(path, "r") as archive:
            infos = archive.infolist()  # duplicates retained, unlike name-keyed APIs
            require(len(infos) > 0, "INVALID_ZIP empty archive")
            require(len(infos) <= 3000, "INVALID_ZIP excessive member count")
            for info in infos:
                require(not info.is_dir() and info.flag_bits & 1 == 0 and
                        NAME.fullmatch(info.filename) is not None,
                        "INVALID_ZIP unsafe, encrypted or directory member")
                content = archive.read(info)  # ZipInfo, never a duplicate name string
                require(len(content) == info.file_size, "INVALID_ZIP member byte length")
                observed[(info.filename, len(content), hashlib.sha256(content).hexdigest())] += 1
            bad = archive.testzip()
            require(bad is None, f"INVALID_ZIP corrupt member {bad}")
    except (OSError, zipfile.BadZipFile, RuntimeError, EOFError, ValueError) as exc:
        raise OracleError(f"INVALID_ZIP unreadable archive: {exc}") from exc
    required = Counter((r["member_name"], r["size"], r["sha256"]) for r in expected)
    missing = required - observed
    extra = observed - required
    require(not missing and not extra,
            f"OCCURRENCE_MISMATCH missing={dict(missing)} extra={dict(extra)}")
    return {"archive_sha256": archive_hash, "observed_members": sum(observed.values()),
            "expected_entries_with_files": len({r['entry_id'] for r in expected}),
            "expected_occurrences": len(expected),
            "observable_identity_limit": any(n > 1 for n in required.values())}


def run(lab: Path, labels: list[str], mode: str) -> int:
    require(labels and all(label in LABELS for label in labels), "INVALID_EVIDENCE no valid required labels")
    oracle, context = read_evidence(lab, mode)
    reports = lab / "reports"
    reports.mkdir(exist_ok=True)
    failures = 0
    for label in labels:
        result = {"schema": 1, "repo": oracle["repo"], "baseline": BASE,
                  "head": oracle["head"], "case_id": oracle["case_id"], "label": label,
                  "run_id": oracle["run_id"], "attempt_id": oracle["attempt_id"],
                  "lab_id": oracle["lab_id"], "wordpress_version": oracle["wordpress_version"],
                  "php_version": oracle["php_version"], "bulk_version": oracle["bulk_version"],
                  "evidence_class": context["evidence_class"], "status": "FAIL"}
        try:
            ids, expected = expected_occurrences(oracle, label)
            require(len(ids) > 0, f"NO_SUBJECT {label} selected zero Entries")
            require(len(expected) > 0, f"NO_SUBJECT {label} selected zero eligible files")
            result["expected_entry_ids"] = ids
            archive = lab / f"recent-{label}.zip"
            result.update(verify_archive(archive, expected))
            if mode == "authentic":
                result.update(verify_browser_receipt(lab, label, oracle, archive, result, mode))
            result["status"] = "PASS"
            print("PASS_RECENT_CHROMIUM_ZIP" if mode == "authentic" else "PASS_RECENT_SYNTHETIC_ZIP", label, "members", len(expected),
                  "sha256", result["archive_sha256"], flush=True)
        except (OracleError, OSError, ValueError, TypeError) as exc:
            failures += 1
            result["reason"] = str(exc)
            print(f"FAIL_RECENT_ZIP {label}: {exc}", file=sys.stderr, flush=True)
        (reports / f"recent-oracle-{label}.json").write_text(
            json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lab", type=Path)
    parser.add_argument("--labels", nargs="+", default=list(LABELS), choices=LABELS)
    parser.add_argument("--mode", choices=("synthetic", "authentic"), required=True,
                        help="Explicit evidence context; CI-like variables never promote synthetic")
    args = parser.parse_args()
    try:
        return run(args.lab, args.labels, args.mode)
    except (OracleError, OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        print(f"FAIL_RECENT_EVIDENCE: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
