"""GFBRC-12: disposable, read-only-token, exact-subject Consumer witness."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import uuid
import zipfile

H = "483e55fcba09b45a4d8be326a7eaedee30d03981"
T = "5d3b6c1fcb14e4c25ad6b939880444246cb87387"
ZIP_SHA = "73151fc3d531e5382a98157a775a41f77c729f07c87c582286b84d337e2c63b6"
OUTER_SHA = "4a6313d58504990391029ff81d2070785e3b4e4ea90e35b7effa2840230cfd8b"
root = Path(os.environ["RUNNER_TEMP"])
stage = root / "brc-consumer-stage"
wp = stage / "wordpress"
pub = root / "staged-witness-public"
private = root / "staged-witness-private"
private.mkdir(mode=0o700)
env = dict(os.environ)
for k in ("GH_TOKEN", "GITHUB_TOKEN"):
    env.pop(k, None)
report = {"schema": 1, "repository": os.environ["GITHUB_REPOSITORY"],
          "repository_id": os.environ["GITHUB_REPOSITORY_ID"],
          "run": os.environ["GITHUB_RUN_ID"], "attempt": os.environ["GITHUB_RUN_ATTEMPT"],
          "experiment_head": os.environ["GITHUB_SHA"], "subject_head": H, "subject_tree": T,
          "event": os.environ["GITHUB_EVENT_NAME"], "operations": [], "status": "INCOMPLETE"}
phase = "intake"

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def save():
    (pub / "witness.json").write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")

def need(ok, code):
    if not ok:
        raise RuntimeError(code)

def call(label, args, expected=0, *, separate_stderr=False):
    # Full subprocess output remains private to the disposable runner.
    x = subprocess.run(args, env=env, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE if separate_stderr else subprocess.STDOUT,
                       timeout=240, check=False)
    (private / (label + ".log")).write_bytes(x.stdout)
    if separate_stderr:
        (private / (label + ".stderr.log")).write_bytes(x.stderr)
    report["operations"].append({"label": label, "exit": x.returncode})
    save()
    if expected is not None:
        need(x.returncode == expected, "EXIT_" + label)
    return x

def out(label, args, *, separate_stderr=False):
    return call(label, args, separate_stderr=separate_stderr).stdout.decode().strip()

def runtime_accepted(runtime):
    return (isinstance(runtime.get("version"), str) and
            re.fullmatch(r"8\.2\.(?:0|[1-9][0-9]*)", runtime["version"]) is not None and
            runtime.get("zip") is True and runtime.get("mysqli") is True)


def check_runtime_predicate():
    cases = [("8.2.34", True, True, True), ("8.2.36", True, True, True),
             ("8.2.0", True, True, True), ("8.2.99", True, True, True),
             ("8.3.0", True, True, False), ("8.1.33", True, True, False),
             ("8.2.36RC1", True, True, False), ("8.2.36-dev", True, True, False),
             ("8.2.36", False, True, False), ("8.2.36", True, False, False),
             ("8.2.36", 1, True, False), (None, True, True, False)]
    results = [runtime_accepted({"version": v, "zip": z, "mysqli": m}) is expected
               for v, z, m, expected in cases]
    report["host_predicate_controls"] = {"passed": sum(results), "total": len(results)}
    save()
    need(all(results), "HOST_PREDICATE_CONTROL")


def observe_runtime(label, baseline=None):
    code = 'echo json_encode(["version"=>PHP_VERSION,"zip"=>extension_loaded("zip"),"mysqli"=>extension_loaded("mysqli"),"binary"=>realpath(PHP_BINARY),"binary_sha256"=>hash_file("sha256",PHP_BINARY),"version_id"=>PHP_VERSION_ID,"sapi"=>PHP_SAPI,"zts"=>PHP_ZTS,"debug"=>PHP_DEBUG]);'
    observed = json.loads(out("php_runtime_" + label, ["php", "-r", code]))
    observed["build"] = out("php_build_" + label, ["php", "-v"]).splitlines()[0]
    report.setdefault("runtime_observations", {})[label] = observed
    save()
    need(runtime_accepted(observed), "WRONG_PHP")
    need(isinstance(observed["binary"], str) and re.fullmatch(r"[0-9a-f]{64}", observed["binary_sha256"]) is not None and observed["sapi"] == "cli", "WRONG_PHP_BINARY")
    if baseline is not None:
        need(observed == baseline, "PHP_RUNTIME_DRIFT")
    return observed


def wpcli(label, *args):
    return out(label, ["php", str(stage/"wp-cli.phar"), "--path="+str(wp), *args])

def files_snapshot():
    paths = [stage/"wp-cli.phar", stage/"gf-authentic.zip",
             stage/"bulk-authentic.zip", stage/"admitted.sha256"]
    return {p.name: {"sha256":sha(p),"bytes":p.stat().st_size,
                     "inode":p.stat().st_ino,"mtime_ns":p.stat().st_mtime_ns} for p in paths}

def dependency_snapshot(label):
    versions = {}
    for slug, expected in (("gravityforms","3.1.1.1"),
                           ("bulk-download-for-gravity-forms","4.2.0")):
        version = wpcli(label+"_"+slug+"_version","plugin","get",slug,"--field=version")
        status = wpcli(label+"_"+slug+"_status","plugin","get",slug,"--field=status")
        need(version == expected and status == "active", "DEPENDENCY_IDENTITY")
        folder = wp/"wp-content/plugins"/slug
        members = {str(p.relative_to(folder)):sha(p) for p in sorted(folder.rglob("*")) if p.is_file()}
        need(bool(members), "EMPTY_DEPENDENCY")
        versions[slug] = {"version": version, "status": status, "files":len(members),
            "tree_sha256":hashlib.sha256(json.dumps(members,sort_keys=True).encode()).hexdigest(),
            "directory_inode":folder.stat().st_ino}
    return versions

def identity(label):
    code = 'global $wpdb; echo json_encode(["marker"=>get_option("brc_staged_witness_marker"),"home"=>home_url(),"db"=>$wpdb->get_var("SELECT VERSION()"),"gf"=>class_exists("GFAPI"),"bulk"=>defined("BDFGF_VERSION") ? BDFGF_VERSION : null]);'
    x = json.loads(wpcli(label+"_site","eval",code))
    need(x["gf"] is True and x["bulk"]=="4.2.0" and x["db"].startswith("11.4.8"),"SITE_DEPENDENCIES")
    need(isinstance(x["marker"],str) and re.fullmatch("[0-9a-f]{32}",x["marker"]),"SITE_MARKER")
    x["stage_inode"] = stage.stat().st_ino
    x["wp_inode"] = wp.stat().st_ino
    return x

def absent():
    need(not (wp/"wp-content/plugins/gf-bulk-rename-counter").exists(),"PRODUCT_ALREADY_PRESENT")
    # Independent runtime observation; no product install or activation.
    result = wpcli("absent_"+phase,"eval",'echo defined("GFBULKRENAME_VERSION") ? "present" : "absent";')
    need(result=="absent","PRODUCT_ALREADY_ACTIVE")

try:
    need(report["repository"]=="rezahh107/GF-Bulk-Rename-Counter" and report["repository_id"]=="1423649081" and report["event"]=="push" and os.environ["GITHUB_REF"]=="refs/heads/experiment/gfbrc-12-staged-consumer-witness","WRONG_EXPERIMENT")
    need(not stage.exists() and not any(os.environ.get(k) for k in ("GH_TOKEN","GITHUB_TOKEN")),"NOT_FRESH_OR_TOKEN_PRESENT")
    need(out("subject_head",["git","rev-parse","HEAD"])==H and out("subject_tree",["git","rev-parse","HEAD^{tree}"])==T,"SUBJECT_MISMATCH")
    need(out("subject_clean",["git","status","--porcelain"])=="","SUBJECT_DIRTY")
    script = Path("scripts/release/consumer-staged.sh")
    contract = Path("scripts/release/bdfgf-4.2.0.json")
    report["subject"] = {"script_sha256":sha(script),"contract_sha256":sha(contract),
                         "script_blob":out("script_blob",["git","hash-object",str(script)]),
                         "contract_blob":out("contract_blob",["git","hash-object",str(contract)]),
                         "validator_sha256":sha(Path("scripts/release/bdfgf_identity.py"))}
    need(report["subject"]["script_blob"]=="2bd0537c867f08f8d6773df90d03e2333a0f003d" and report["subject"]["contract_blob"]=="ba2dd8c16dd52819b82d075477a8390b5df5c907","SUBJECT_BLOB_MISMATCH")
    phase = "host"
    os_release = dict(line.split("=",1) for line in Path("/etc/os-release").read_text().splitlines() if "=" in line)
    report["host"] = {"ubuntu":os_release["VERSION_ID"].strip('"'),"runner_image":os.environ.get("ImageVersion","unreported")}
    save()
    check_runtime_predicate()
    runtime = observe_runtime("initial")
    report["host"]["php"] = runtime
    save()
    need(report["host"]["ubuntu"]=="24.04","WRONG_RUNNER")
    image = out("db_image",["docker","inspect","--format","{{.Config.Image}}",os.environ["DB_SERVICE_ID"]])
    need(image=="mariadb:11.4.8@sha256:bc474f00629f0123c10f9e1bca193a45d18af15a274cf0656acda64f1086c3b6","WRONG_DB_IMAGE")
    report["host"]["db_image"] = image
    save()
    phase = "qualified_artifact"
    outer = root/"qualified-ci.zip"
    need(sha(outer)==OUTER_SHA,"WRONG_OUTER")
    zname = "gf-bulk-rename-counter-2.4.1.zip"
    dest = root/"witness-artifact"
    dest.mkdir()
    with zipfile.ZipFile(outer) as z:
        names = [zname,zname+".sha256",zname+".manifest.json"]
        need(sorted(z.namelist())==sorted(names) and z.testzip() is None,"OUTER_MEMBERS")
        for n in names:
            (dest/n).write_bytes(z.read(n))
    product = dest/zname
    need(sha(product)==ZIP_SHA,"WRONG_PRODUCT")
    call("release_validate",["python3","scripts/release/release.py","validate","--zip",str(product),"--checksum",str(dest/(zname+".sha256")),"--manifest",str(dest/(zname+".manifest.json")),"--expected-head",H])
    report["artifact"]={"id":16323449112,"outer_sha256":sha(outer),"zip_sha256":sha(product),"manifest_sha256":sha(dest/(zname+".manifest.json")),"substitution":"exact qualified CI artifact, not public Release"}
    phase = "prepare"
    observe_runtime("before_prepare", runtime)
    call("prepare",["bash",str(script),"prepare"])
    observe_runtime("after_prepare", runtime)
    wp_version = wpcli("wp_version","core","version")
    cli_version = out("wp_cli_version",["php",str(stage/"wp-cli.phar"),"--version"])
    need(wp_version=="6.8.3" and cli_version=="WP-CLI 2.12.0","WRONG_WP_OR_CLI")
    call("core_checksum",["php",str(stage/"wp-cli.phar"),"--path="+str(wp),"core","verify-checksums","--version=6.8.3"])
    marker=uuid.uuid4().hex
    wpcli("seed_marker","option","add","brc_staged_witness_marker",marker,"--autoload=no")
    absent()
    before = files_snapshot()
    dep = dependency_snapshot("before")
    site = identity("before")
    need(site["marker"]==marker,"MARKER_WRITE_FAILED")
    report["prepared"]={"wordpress":wp_version,"wp_cli":cli_version,"files":before,"dependencies":dep,"site":site,"product_absent":True}
    save()
    # The unchanged validator emits the preliminary receipt on stderr and the
    # final admitted receipt on stdout. Keep both private channels separate.
    receipt = json.loads(out("bulk_admission",["python3","scripts/release/bdfgf_identity.py",str(stage/"bulk-authentic.zip")],separate_stderr=True))
    need(receipt["status"]=="BDFGF_CONTENT_ADMITTED" and len(receipt["files"])==37,"BULK_ADMISSION")
    need(receipt["archive_sha256"]==before["bulk-authentic.zip"]["sha256"] and receipt["archive_bytes"]==before["bulk-authentic.zip"]["bytes"] and receipt["contract_sha256"]==report["subject"]["contract_sha256"],"BULK_RECEIPT_IDENTITY")
    report["prepared"]["admission"] = receipt
    save()
    phase = "negative"
    observe_runtime("before_negative", runtime)
    bulk = stage/"bulk-authentic.zip"
    original = bulk.read_bytes()
    try:
        with bulk.open("ab") as f:
            f.write(b"witness-negative-control")
        need(sha(bulk)!=before[bulk.name]["sha256"],"NEGATIVE_NOT_MUTATED")
        bad = call("reject_changed_dependency",["bash",str(script),"activate",str(product),"2.4.1"],expected=None)
        need(bad.returncode!=0 and re.search(rb"bulk-authentic\.zip: FAILED",bad.stdout) is not None,"NOT_INTENDED_REJECTION")
        absent()
        need(identity("rejected")==site,"NEGATIVE_CHANGED_SITE")
        report["negative"]={"exit":bad.returncode,"guard":"staged bulk SHA-256 mismatch","product_absent":True,"site_unchanged":True}
    finally:
        bulk.write_bytes(original)
    need(sha(bulk)==before[bulk.name]["sha256"],"RESTORE_FAILED")
    # Timestamp deliberately changes during the negative control; freeze a new exact restored snapshot.
    restored=files_snapshot()
    need(all(restored[k]["sha256"]==v["sha256"] and restored[k]["bytes"]==v["bytes"] and restored[k]["inode"]==v["inode"] for k,v in before.items()),"RESTORED_STAGE_DIFFERS")
    need(dependency_snapshot("restored")==dep and identity("restored")==site,"RESTORE_IDENTITY")
    report["negative"]["restored"]=restored
    save()
    phase = "activate"
    observe_runtime("before_activate", runtime)
    # bash trace is private; project only a bounded invocation summary.
    good=call("activate",["bash","-x",str(script),"activate",str(product),"2.4.1"])
    observe_runtime("after_activate", runtime)
    trace=good.stdout.decode(errors="replace").splitlines()
    commands=[s for s in trace if re.match(r"^\++ ",s)]
    downloads=[s for s in commands if re.search(r"\b(curl|wget)\b|\bcore download\b",s)]
    installs=[s for s in commands if " plugin install " in s]
    need(not downloads and len(installs)==1 and str(product) in installs[0],"ACTIVATE_PROVISIONING_DRIFT")
    need(files_snapshot()==restored,"STAGED_BYTES_CHANGED")
    need(dependency_snapshot("after")==dep and identity("after")==site,"STAGED_HOST_CHANGED")
    version=wpcli("product_version","plugin","get","gf-bulk-rename-counter","--field=version")
    status=wpcli("product_status","plugin","get","gf-bulk-rename-counter","--field=status")
    need(version=="2.4.1" and status=="active","PRODUCT_IDENTITY")
    hook=wpcli("product_hook","eval",'echo class_exists("GFAPI") && defined("BDFGF_VERSION") && BDFGF_VERSION==="4.2.0" && defined("GFBULKRENAME_VERSION") && GFBULKRENAME_VERSION==="2.4.1" && has_filter("bdfgf_entry_filename") ? "yes" : "no";')
    need(hook=="yes","PRODUCT_HOOK")
    with zipfile.ZipFile(product) as z:
        names=z.namelist()
        need(len(names)==16 and len(set(names))==16 and z.testzip() is None,"PRODUCT_MEMBERS")
        actual={}
        for name in names:
            p=wp/"wp-content/plugins"/name
            need(p.is_file() and p.read_bytes()==z.read(name),"INSTALLED_MEMBER_MISMATCH")
            actual[name]=sha(p)
    report["activated"]={"exit":good.returncode,"version":version,"status":status,"hook":True,"members":actual,"stage_unchanged":True,"site_unchanged":True,"dependency_trees_unchanged":True,"explicit_download_invocations":len(downloads),"local_product_install_invocations":len(installs),"zip_sha256":sha(product)}
    report["status"]="PASS"
except Exception as exc:
    # Fixed failure codes only; no exception arguments or raw logs from unexpected errors.
    message=str(exc)
    report["failure"]={"phase":phase,"type":type(exc).__name__,"code":message if re.fullmatch(r"[A-Z0-9_]+|EXIT_[a-zA-Z0-9_-]+",message) else "UNCLASSIFIED"}
    report["status"]="FAIL"
finally:
    save()
    print("STAGED_CONSUMER_WITNESS",report["status"],"phase",phase)
sys.exit(0 if report["status"]=="PASS" else 1)
