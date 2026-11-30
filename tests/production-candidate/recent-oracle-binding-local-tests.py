"""F01-F03 dependency-independent proof; never authentic GF/Chromium/CI."""
from __future__ import annotations
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("oracle_test_module", HERE / "recent-oracle-local-tests.py")
TESTS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(TESTS)
VSPEC = importlib.util.spec_from_file_location("oracle_validator", HERE / "recent-assert.py")
V = importlib.util.module_from_spec(VSPEC)
VSPEC.loader.exec_module(V)


def main() -> int:
    results = []
    work = Path(os.environ.get("BRC_BINDING_TEST_DIR", tempfile.mkdtemp(prefix="brc-a02-binding-")))
    lab = work / "lab"
    lab.mkdir(parents=True, exist_ok=True)
    oracle = TESTS.build(lab)
    TESTS.write_zip(lab, "50", TESTS.rows(oracle, "50"))
    clean = json.loads((lab / "recent-fixture.json").read_text())
    trusted = str(lab / "original-synthetic-files")
    base_env = dict(os.environ)
    base_env.pop("GITHUB_ACTIONS", None)
    base_env.pop("GITHUB_RUN_ID", None)
    base_env.pop("GITHUB_RUN_ATTEMPT", None)
    base_env.pop("GITHUB_REPOSITORY", None)
    base_env.pop("BRC_CANDIDATE_HEAD", None)
    base_env["BRC_TRUSTED_SOURCE_ROOT"] = trusted

    def record(case: str, passed: bool, reason: str) -> None:
        results.append({"case": case, "result": "PASS" if passed else "FAIL", "detail": reason,
                        "evidence_class": "CI_LIKE_LOCAL" if "CI_LIKE" in case else "SYNTHETIC_COMPONENT"})
        print("PASS" if passed else "FAIL", case, reason[:140], flush=True)
        if not passed:
            raise RuntimeError(f"Failed {case}: {reason}")

    def invoke(mode="synthetic", env=None):
        runenv = dict(base_env)
        if env is not None:
            runenv.update(env)
        r = subprocess.run([sys.executable, str(HERE / "recent-assert.py"), str(lab), "--mode", mode,
                            "--labels", "50"], env=runenv, capture_output=True, text=True)
        return r

    def run_pass(case, mode="synthetic", env=None, message="PASS_RECENT_SYNTHETIC_ZIP"):
        r = invoke(mode, env)
        record(case, r.returncode == 0 and message in r.stdout and
               "PASS_RECENT_CHROMIUM_ZIP" not in r.stdout,
               f"exit={r.returncode}, stdout={r.stdout[-300:]}, stderr={r.stderr[-300:]}")

    def run_reject(case, reason, mode="synthetic", env=None):
        r = invoke(mode, env)
        diagnostic = r.stderr + r.stdout
        record(case, r.returncode != 0 and reason in diagnostic,
               f"exit={r.returncode}, expected={reason}, details={diagnostic[-350:]}")

    run_pass("F01-P1_LOCAL_POSITIVE")
    injected = {"GITHUB_ACTIONS":"true", "GITHUB_REPOSITORY":"rezahh107/GF-Bulk-Rename-Counter",
                "GITHUB_RUN_ID":"901", "GITHUB_RUN_ATTEMPT":"6",
                "BRC_CANDIDATE_HEAD":"a"*40}
    run_pass("F01-P2_CI_LIKE_LOCAL_POSITIVE", env=injected)
    run_reject("F01-N1_CI_LIKE_SYNTHETIC_CANNOT_AUTHENTICATE",
               "authentic mode requires genuine GF producer provenance", "authentic", injected)
    authentic = copy.deepcopy(clean)
    authentic["oracle"]["evidence_class"] = "AUTHENTIC_GF"
    TESTS.write_fixture(lab, authentic)
    run_reject("F01-N2_AUTHENTIC_MISSING_RUNNER", "authentic qualification requires GitHub runner identity", "authentic")
    run_reject("F01-N3_AUTHENTIC_MISMATCHED_HEAD", "authentic Head missing/stale/mismatched", "authentic", injected)
    run_reject("F01-N3b_AUTHENTIC_MISSING_RUN", "authentic run_id missing/stale/mismatched", "authentic",
               {**injected, "BRC_CANDIDATE_HEAD": V.BASE})
    TESTS.write_fixture(lab, clean)

    run_pass("F02-P1_TRUSTED_ROOT_MATCH")
    record("F02-P2_SAME_SOURCE_MULTIPLICITY", len(oracle['main'][0]['occurrences']) == 3 and
           oracle['main'][0]['occurrences'][1]['source_path'] == oracle['main'][0]['occurrences'][2]['source_path'],
           "two independent slots with matching source path and checksum")
    wrong_source = copy.deepcopy(clean)
    arbitrary = work / "outside-root.txt"
    arbitrary.write_bytes(b"rogue data")
    item = wrong_source['oracle']['main'][0]['occurrences'][0]
    item['source_path'] = str(arbitrary)
    item['size'] = arbitrary.stat().st_size
    item['sha256'] = hashlib.sha256(arbitrary.read_bytes()).hexdigest()
    TESTS.write_fixture(lab, wrong_source)
    run_reject("F02-N1_OUTSIDE_TRUSTED_ROOT", "synthetic source escapes expected root")
    TESTS.write_fixture(lab, clean)
    # Replace the self-consistent fixture's claimed authority and all its paths,
    # without changing the trusted source configuration.
    newroot = work / "replacement-source-root"
    shutil.copytree(trusted, newroot)
    swapped = copy.deepcopy(clean)
    swapped['oracle']['source_root'] = str(newroot)
    for entries in (swapped['oracle']['main'], swapped['oracle']['small']):
        for row in entries:
            for item in row['occurrences']:
                item['source_path'] = str(newroot / Path(item['source_path']).name)
    TESTS.write_fixture(lab, swapped)
    run_reject("F02-N2_SELF_AUTHORIZING_ROOT", "fixture-recorded root differs from trusted configuration")
    TESTS.write_fixture(lab, clean)
    run_reject("F02-N3_UNRESOLVED_TRUSTED_ROOT", "trusted source root missing or noncanonical",
               env={"BRC_TRUSTED_SOURCE_ROOT": str(work / "missing-root")})

    # F03 tests validate the receipt comparator with a deliberately fabricated
    # component fixture, never by presenting it as a genuine browser download.
    checked = V.verify_archive(lab / 'recent-50.zip', V.expected_occurrences(oracle, '50')[1])
    archive = lab / 'recent-50.zip'
    valid = {"evidence_class": "AUTHENTIC_CHROMIUM", "producer": "playwright-download-event",
             "case_id": "50", "head": oracle['head'], "run_id": oracle['run_id'],
             "attempt_id": oracle['attempt_id'], "archive_name": archive.name,
             "download_file_name": "gfbrc-recent-50-10-50-entries-50-files.zip",
             "archive_sha256": checked['archive_sha256'], "archive_bytes": archive.stat().st_size}
    receipt_path = lab / "reports" / "recent-download-50.json"
    receipt_path.parent.mkdir(parents=True, exist_ok=True)

    def expect_receipt(case, mutate=None, missing=False, expected=""):
        if missing:
            receipt_path.unlink(missing_ok=True)
        else:
            r = copy.deepcopy(valid)
            if mutate:
                mutate(r)
            receipt_path.write_text(json.dumps(r))
        try:
            info = V.verify_browser_receipt(lab, "50", oracle, archive, checked, "authentic")
        except (V.OracleError, OSError, ValueError) as exc:
            record(case, bool(expected) and expected in str(exc), f"expected={expected}, rejected={exc}")
        else:
            record(case, not expected and info.get("receipt_sha256") is not None,
                   "accepted receipt comparator contract (synthetic local test, no real browser)")

    expect_receipt("F03-P1_RECEIPT_COMPONENT_POSITIVE")
    expect_receipt("F03-N1_MISSING_RECEIPT", missing=True, expected="MISSING_BROWSER_RECEIPT")
    expect_receipt("F03-N2_WRONG_CASE", lambda r: r.update(case_id="100"), expected="case/Head/Run/Attempt mismatch")
    expect_receipt("F03-N3_WRONG_DIGEST", lambda r: r.update(archive_sha256="f"*64), expected="archive digest mismatch")
    expect_receipt("F03-N4_WRONG_SIZE", lambda r: r.update(archive_bytes=r['archive_bytes']+1), expected="archive size mismatch")
    expect_receipt("F03-N5_STALE_RUN", lambda r: r.update(run_id="prior-run"), expected="case/Head/Run/Attempt mismatch")
    expect_receipt("F03-N5b_STALE_HEAD", lambda r: r.update(head="f"*40), expected="case/Head/Run/Attempt mismatch")
    # A synthetic-mode execution MUST NOT consume a fabricated browser receipt
    # or claim genuine Chromium success, even if its metadata looks authentic.
    run_pass("F03-N6_SYNTHETIC_RECEIPT_NOT_PROMOTED")

    results_file = work / 'a02-binding-results.json'
    results_file.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n")
    print("A02_BINDING_LOCAL_CASES", len(results), "ALL_PASS", all(x['result']=='PASS' for x in results))
    print("EVIDENCE", results_file)
    return 0


if __name__ == '__main__':
    sys.exit(main())
