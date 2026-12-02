"""Mirror the explicitly approved public Mylean release.
No cross-repository secret is needed. Retain the previous verified pair on failure."""
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import urllib.request

SOURCE = "m6a6t6i-hue/mycleaner"
RUN = 46867202549
COMMIT = "915af4f906eb1366adf325bfb139a2f8da09be5a"
TAG = "v0.2.93"
VERSION = "0.3.0"
CERT = "1b8b363631d044d9fe58b3105f8646b996db589cd1a4a65d23a490a7e6a3ae19"
FILES = {"myleaner-android": "Mylean.apk", "myleaner-windows": "Mylean.exe"}
LICENSE = "Mylean-Licenses.zip"
UPSTREAM = {"Myleaner-Android.apk": "Mylean.apk", "Myleaner-Windows-x64.exe": "Mylean.exe", "Myleaner-Licenses.zip": LICENSE}
meta = json.loads(pathlib.Path("versions.json").read_text())
old = json.loads(pathlib.Path("previous.json").read_text())

def digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def gh(args):
    return subprocess.check_output(["gh", *args], stderr=subprocess.PIPE, timeout=180)

def api(path):
    req = urllib.request.Request("https://api.github.com/" + path, headers={"Accept": "application/vnd.github+json", "User-Agent": "MyAppz-public-mirror", "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(req, timeout=60) as response:
        return json.load(response)

def download(asset, dest):
    name = asset["name"]
    url = f"https://github.com/{SOURCE}/releases/download/{TAG}/{name}"
    if asset.get("browser_download_url") != url or asset.get("state") != "uploaded":
        raise ValueError("Unexpected release asset")
    expected = asset.get("digest") or ""
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", expected):
        raise ValueError("Release asset digest missing")
    size = asset["size"]
    if not 0 < size <= 250 * 1024 * 1024:
        raise ValueError("Invalid asset size")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "MyAppz-public-mirror"}), timeout=120) as response, dest.open("wb") as stream:
        remaining = size
        while chunk := response.read(1024 * 1024):
            remaining -= len(chunk)
            if remaining < 0:
                raise ValueError("Asset exceeds declared size")
            stream.write(chunk)
    if dest.stat().st_size != size or digest(dest) != expected[7:]:
        raise ValueError("Release asset checksum mismatch")

has_old = [key in old for key in FILES]
if any(has_old):
    if not all(has_old):
        raise RuntimeError("Incomplete prior Mylean manifest")
    gh(["release", "download", old["releaseTag"], "-R", os.environ["GITHUB_REPOSITORY"],
        "-p", "Mylean.apk", "-p", "Mylean.exe", "-p", LICENSE, "--clobber"])
    for key, name in FILES.items():
        if digest(name) != old[key]["sha256"]:
            raise RuntimeError("Prior Mylean checksum mismatch")
    if digest(LICENSE) != old.get("myleanerLicensesSha256"):
        raise RuntimeError("Prior Mylean licenses checksum mismatch")

if all(has_old) and tuple(map(int, old["myleaner-android"]["version"].split("."))) >= tuple(map(int, VERSION.split("."))):
    print("Mylean: approved version already published.")
else:
    stage = "verify public main build"
    try:
        run = api(f"repos/{SOURCE}/actions/runs/{RUN}")
        if run.get("head_sha") != COMMIT or run.get("head_branch") != "main" or run.get("status") != "completed" or run.get("conclusion") != "success":
            raise ValueError("Approved build not yet successful")
        stage = "verify release identity"
        release = api(f"repos/{SOURCE}/releases/tags/{TAG}")
        if release.get("draft") or release.get("target_commitish") != COMMIT:
            raise ValueError("Release target mismatch")
        with tempfile.TemporaryDirectory() as td:
            td = pathlib.Path(td)
            assets = {a["name"]: a for a in release["assets"]}
            stage = "download and verify public release files"
            for source, target in UPSTREAM.items():
                download(assets[source], td / target)
            download(assets["SHA256SUMS.txt"], td / "SHA256SUMS.txt")
            checks = {}
            for line in (td / "SHA256SUMS.txt").read_text().splitlines():
                match = re.fullmatch(r"([0-9a-f]{64}) [ *](.+)", line)
                if match:
                    checks[match[2]] = match[1]
            for source, target in UPSTREAM.items():
                if checks.get(source) != digest(td / target):
                    raise ValueError("Published checksum mismatch")
            stage = "verify release APK"
            sdk = pathlib.Path(os.environ["ANDROID_HOME"]) / "build-tools"
            tool = next((p for p in sorted(sdk.iterdir(), reverse=True) if (p / "apksigner").is_file() and (p / "aapt").is_file()), None)
            if tool is None:
                raise ValueError("Android verifier unavailable")
            apk, exe = td / "Mylean.apk", td / "Mylean.exe"
            report = subprocess.check_output([str(tool / "apksigner"), "verify", "--print-certs", str(apk)], text=True, timeout=60)
            certs = re.findall(r"Signer #\d+ certificate SHA-256 digest: ([0-9a-fA-F]+)", report)
            if [c.lower() for c in certs] != [CERT]:
                raise ValueError("Signing certificate mismatch")
            badging = subprocess.check_output([str(tool / "aapt"), "dump", "badging", str(apk)], text=True, timeout=60)
            if re.search(r"^application-debuggable", badging, re.M) or not re.search(r"^package: name='dev\.kanik\.myleaner'.*versionName='" + re.escape(VERSION) + r"'", badging, re.M):
                raise ValueError("Debuggable or wrong version APK")
            with exe.open("rb") as f:
                if f.read(2) != b"MZ":
                    raise ValueError("Invalid executable")
            for key, name in FILES.items():
                meta[key] = {"version": VERSION, "build": "", "date": run["updated_at"], "sha256": digest(td / name), "commit": COMMIT}
            meta["myleanerLicensesSha256"] = digest(td / LICENSE)
            for name in [*FILES.values(), LICENSE]:
                shutil.copyfile(td / name, name)
            print("Verified Mylean", VERSION, "Android + Windows.")
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print("::warning::Mylean not updated at " + stage + ": " + type(exc).__name__)
        for key in FILES:
            if key in old:
                meta[key] = old[key]
            else:
                meta.pop(key, None)
        if "myleanerLicensesSha256" in old:
            meta["myleanerLicensesSha256"] = old["myleanerLicensesSha256"]
        else:
            meta.pop("myleanerLicensesSha256", None)
        if not any(has_old):
            for name in [*FILES.values(), LICENSE]:
                pathlib.Path(name).unlink(missing_ok=True)
        else:
            for key, name in FILES.items():
                if digest(name) != old[key]["sha256"]:
                    raise RuntimeError("Old mirror was not preserved")
            if digest(LICENSE) != old["myleanerLicensesSha256"]:
                raise RuntimeError("Old mirror was not preserved")
pathlib.Path("versions.json").write_text(json.dumps(meta, indent=2) + "\n")

# Verified upstream release is now available; trigger immediate mirror.
