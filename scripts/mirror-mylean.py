"""Mirror only the explicitly approved, successful private Mylean build.
Public site never receives source code, tokens, or an unverified download URL."""
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import zipfile

SOURCE = "m6a6t6i-hue/mycleaner"
RUN = 46858748064
COMMIT = "6e560b6cd9ff0dfe905e6ea06279055a91f0724e"
VERSION = "0.2.58"
CERT = "1b8b363631d044d9fe58b3105f8646b996db589cd1a4a65d23a490a7e6a3ae19"
FILES = {"myleaner-android": "Mylean.apk", "myleaner-windows": "Mylean.exe"}
LICENSE = "Mylean-Licenses.zip"
meta = json.loads(pathlib.Path("versions.json").read_text())
old = json.loads(pathlib.Path("previous.json").read_text())

def digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def gh(args, env=None, output=None):
    return subprocess.run(["gh", *args], env=env, stdout=output if output is not None else subprocess.PIPE,
                          stderr=subprocess.PIPE, check=True, timeout=180).stdout

def api(path, env):
    return json.loads(gh(["api", path], env=env))

# A prior public build is retained byte-for-byte, even if the private repo is
# unreachable or a later build fails. Never advertise only one of the platforms.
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

token = os.environ.get("MYLEAN_ARTIFACT_TOKEN", "")
if not token:
    print("::warning::Mylean public download not updated: MYLEAN_ARTIFACT_TOKEN is not configured.")
elif all(has_old) and tuple(map(int, old["myleaner-android"]["version"].split("."))) >= tuple(map(int, VERSION.split("."))):
    print("Mylean: approved version already published.")
else:
    private_env = dict(os.environ, GH_TOKEN=token)
    private_env.pop("MYLEAN_ARTIFACT_TOKEN", None)
    stage = "read private build metadata"
    try:
        run = api(f"repos/{SOURCE}/actions/runs/{RUN}", private_env)
        if run.get("head_sha") != COMMIT or run.get("head_branch") != "feature/android-cleanup":
            raise ValueError("Approved build does not match expected commit")
        if run.get("status") != "completed" or run.get("conclusion") != "success":
            raise ValueError("Approved build is not yet successful")
        stage = "list private artifacts"
        artifacts = api(f"repos/{SOURCE}/actions/runs/{RUN}/artifacts?per_page=100", private_env)["artifacts"]
        with tempfile.TemporaryDirectory() as td:
            td = pathlib.Path(td)
            archives = {}
            for name in ("Myleaner-Android", "Myleaner-Windows-x64"):
                candidates = [a for a in artifacts if a["name"] == name and not a["expired"]]
                if len(candidates) != 1:
                    raise ValueError("Expected artifact missing")
                artifact = candidates[0]
                expected = artifact.get("digest", "")
                if not re.fullmatch(r"sha256:[0-9a-f]{64}", expected):
                    raise ValueError("Artifact SHA-256 unavailable")
                if not 0 < artifact["size_in_bytes"] <= 250 * 1024 * 1024:
                    raise ValueError("Invalid artifact size")
                stage = "download " + name
                dest = td / (name + ".zip")
                import urllib.request
                import urllib.error
                class NoRedirect(urllib.request.HTTPRedirectHandler):
                    def redirect_request(self, req, fp, code, msg, headers, newurl):
                        return None
                request = urllib.request.Request(
                    f"https://api.github.com/repos/{SOURCE}/actions/artifacts/{artifact['id']}/zip",
                    headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
                             "X-GitHub-Api-Version": "2022-11-28"})
                try:
                    response = urllib.request.build_opener(NoRedirect()).open(request, timeout=60)
                except urllib.error.HTTPError as error:
                    if error.code not in (301, 302, 303, 307, 308):
                        raise ValueError(f"GitHub artifact API HTTP {error.code}") from None
                    location = error.headers.get("Location", "")
                    if not location.startswith("https://"):
                        raise ValueError("Invalid artifact redirect") from None
                    error.close()
                    # Never forward the private token to the signed storage URL.
                    response = urllib.request.urlopen(location, timeout=120)
                with response, dest.open("wb") as stream:
                    remaining = artifact["size_in_bytes"]
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        remaining -= len(chunk)
                        if remaining < 0:
                            raise ValueError("Artifact exceeds declared size")
                        stream.write(chunk)
                if dest.stat().st_size != artifact["size_in_bytes"] or digest(dest) != expected[7:]:
                    raise ValueError("Artifact verification failed")
                archives[name] = dest
            stage = "extract verified archives"
            apk, exe = td / "Mylean.apk", td / "Mylean.exe"
            licenses = td / LICENSE
            with zipfile.ZipFile(archives["Myleaner-Android"]) as a, zipfile.ZipFile(archives["Myleaner-Windows-x64"]) as w, zipfile.ZipFile(licenses, "w", zipfile.ZIP_DEFLATED) as out:
                for source, member, target in ((a, "app-debug.apk", apk), (w, "Myleaner.exe", exe)):
                    info = source.getinfo(member)
                    if not 0 < info.file_size <= 250 * 1024 * 1024:
                        raise ValueError("Invalid package size")
                    with source.open(info) as inp, target.open("wb") as dst:
                        shutil.copyfileobj(inp, dst)
                for member in ("LICENSE", "THIRD-PARTY-NOTICES.md"):
                    out.writestr("Android/" + member, a.read(member))
                for info in w.infolist():
                    path = pathlib.PurePosixPath(info.filename)
                    if not info.is_dir() and path.parts and path.parts[0] == "licenses" and ".." not in path.parts:
                        out.writestr("Windows/" + str(path), w.read(info))
                if not any(n.startswith("Windows/") for n in out.namelist()):
                    raise ValueError("Windows license notices missing")
            stage = "verify APK signature and version"
            sdk = pathlib.Path(os.environ["ANDROID_HOME"]) / "build-tools"
            tool = next((p for p in sorted(sdk.iterdir(), reverse=True) if (p / "apksigner").is_file() and (p / "aapt").is_file()), None)
            if tool is None:
                raise ValueError("Android signature verifier not available")
            report = subprocess.check_output([str(tool / "apksigner"), "verify", "--print-certs", str(apk)], text=True, timeout=60)
            certs = re.findall(r"Signer #\d+ certificate SHA-256 digest: ([0-9a-fA-F]+)", report)
            if [c.lower() for c in certs] != [CERT]:
                raise ValueError("Persistent signing certificate mismatch")
            badging = subprocess.check_output([str(tool / "aapt"), "dump", "badging", str(apk)], text=True, timeout=60)
            if not re.search(r"^package: name='dev\.kanik\.myleaner'.*versionName='" + re.escape(VERSION) + r"'", badging, re.M):
                raise ValueError("APK version mismatch")
            with exe.open("rb") as f:
                if f.read(2) != b"MZ":
                    raise ValueError("Windows executable invalid")
            for key, name in FILES.items():
                meta[key] = {"version": VERSION, "build": "", "date": run["updated_at"], "sha256": digest(td / name), "commit": COMMIT}
            meta["myleanerLicensesSha256"] = digest(licenses)
            for name in [*FILES.values(), LICENSE]:
                shutil.copyfile(td / name, name)
            print("Verified Mylean", VERSION, "Android + Windows.")
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        # Keep the prior mirror and never print subprocess output or credentials.
        detail = ""
        if isinstance(exc, subprocess.CalledProcessError):
            raw = (exc.stderr or b"").decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else str(exc.stderr or "")
            match = re.search(r"HTTP (\d{3})", raw)
            if match: detail = " HTTP " + match.group(1)
        elif isinstance(exc, ValueError) and re.fullmatch(r"GitHub artifact API HTTP \d{3}", str(exc)):
            detail = " " + str(exc)
        print("::warning::Mylean not updated at " + stage + ": " + type(exc).__name__ + detail)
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

# Publication requested after configuring private artifact read access.
