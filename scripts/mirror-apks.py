"""Mirror the newest Android test APKs of Myightroom and Myideo from the private myappz-builds releases
into public Myappz release assets. Nothing is published unless the source digest and APK structure verify."""
import hashlib, json, os, pathlib, re, subprocess, sys, tempfile, zipfile

SOURCE = "m6a6t6i-hue/myappz-builds"
DEST = "m6a6t6i-hue/Myappz"
META = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "apk-downloads.json")
TOKEN = os.environ.get("MYAPPZ_BUILDS_READ_TOKEN", "")
APPS = {"myightroom": "Myightroom", "myideo": "Myideo"}


def gh(args, token=None, **kw):
    env = dict(os.environ)
    if token:
        env["GH_TOKEN"] = token
    return subprocess.check_output(["gh", *args], env=env, timeout=600, **kw)


def api(path, token=None):
    return json.loads(gh(["api", path], token))


def version(v):
    return tuple(map(int, v.split(".")))


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def candidates(releases, app, name):
    found = []
    for release in releases:
        if release["draft"] or not release["tag_name"].startswith(app + "-test-"):
            continue
        for a in release["assets"]:
            m = re.fullmatch(re.escape(name) + r"-(\d+\.\d+\.\d+)\.apk", a["name"])
            if m and a.get("state") == "uploaded" and re.fullmatch(r"sha256:[0-9a-f]{64}", a.get("digest") or ""):
                found.append(((version(m[1]), a["created_at"]), m[1], a))
    return sorted(found, key=lambda x: x[0], reverse=True)


def publish(app, name, v, asset, target):
    sha256 = digest(target)
    tag = f"{app}-android-{v}-{asset['id']}"
    file = name + ".apk"
    pages = json.loads(gh(["api", "--paginate", "--slurp", f"repos/{DEST}/releases?per_page=100"]))
    matches = [x for page in pages for x in page if x["tag_name"] == tag]
    if len(matches) > 1:
        raise RuntimeError("Multiple releases for " + tag)
    if matches:
        release = matches[0]
    else:
        release = json.loads(gh(["api", "--method", "POST", f"repos/{DEST}/releases",
                                 "-f", f"tag_name={tag}", "-f", "target_commitish=main",
                                 "-f", f"name={name} {v} (Android)",
                                 "-f", "body=Wersja testowa. Test version.",
                                 "-F", "draft=true", "-f", "make_latest=false"]))
    endpoint = f"repos/{DEST}/releases/{release['id']}"
    release = api(endpoint)
    if not any(x["name"] == file for x in release["assets"]):
        upload = release["upload_url"].split("{", 1)[0] + "?name=" + file
        gh(["api", "--method", "POST", upload, "-H", "Content-Type: application/vnd.android.package-archive", "--input", str(target)],
           stdout=subprocess.DEVNULL)
        release = api(endpoint)
    assets = [x for x in release["assets"] if x["name"] == file]
    if len(assets) != 1 or assets[0].get("digest") != "sha256:" + sha256 or assets[0].get("state") != "uploaded":
        raise RuntimeError("Public release asset hash mismatch")
    if release["draft"]:
        gh(["api", "--method", "PATCH", endpoint, "-F", "draft=false", "-f", "make_latest=false"], stdout=subprocess.DEVNULL)
    public = api(endpoint)
    if public["draft"] or public["tag_name"] != tag:
        raise RuntimeError("Release not published")
    return {"version": v, "file": file, "sha256": sha256, "size": target.stat().st_size,
            "date": asset["created_at"], "tag": tag, "source_asset": asset["id"],
            "url": f"https://github.com/{DEST}/releases/download/{tag}/{file}"}


def main():
    if not TOKEN:
        print("::warning::MYAPPZ_BUILDS_READ_TOKEN is not configured; keeping previous Myightroom and Myideo downloads.")
        return
    meta = json.loads(META.read_text()) if META.exists() else {}
    pages = json.loads(gh(["api", "--paginate", "--slurp", f"repos/{SOURCE}/releases?per_page=100"], TOKEN))
    releases = [x for page in pages for x in page]
    failed = []
    for app, name in APPS.items():
        old = meta.get(app)
        old_rank = (version(old["version"]), old["date"]) if old else ((0, 0, 0), "")
        newer = [c for c in candidates(releases, app, name) if c[0] > old_rank]
        for rank, v, asset in newer:
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    target = pathlib.Path(tmp) / (name + ".apk")
                    with target.open("wb") as out:
                        subprocess.run(["gh", "api", "-H", "Accept: application/octet-stream", f"repos/{SOURCE}/releases/assets/{asset['id']}"],
                                       env=dict(os.environ, GH_TOKEN=TOKEN), stdout=out, check=True, timeout=600)
                    if digest(target) != asset["digest"][7:] or target.stat().st_size != asset["size"]:
                        raise ValueError("Source digest mismatch")
                    if not 10_000 < target.stat().st_size < 2_000_000_000:
                        raise ValueError("Invalid size")
                    with zipfile.ZipFile(target) as z:
                        if not {"AndroidManifest.xml", "classes.dex"} <= set(z.namelist()) or z.testzip() is not None:
                            raise ValueError("Invalid APK")
                    meta[app] = publish(app, name, v, asset, target)
                META.write_text(json.dumps(meta, indent=2) + "\n")
                print("Published", name, v, meta[app]["sha256"])
                break
            except Exception as e:
                print("Skipping", name, v, type(e).__name__, e)
        else:
            if newer:
                failed.append(name)
            else:
                print("Up to date:", name, old["version"] if old else "none")
    if failed:
        raise SystemExit("Newer builds found but none verified: " + ", ".join(failed))


if __name__ == "__main__":
    main()
