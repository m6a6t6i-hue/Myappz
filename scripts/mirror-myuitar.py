"""Mirror only completed, successful Myuitar Android builds from the private source repository."""
import base64, hashlib, io, json, os, pathlib, re, subprocess, sys, zipfile

SOURCE = "m6a6t6i-hue/Mytune"
ROOT = pathlib.Path(sys.argv[1] if len(sys.argv)>1 else ".")
META = ROOT / "mytune-download.json"
APK = ROOT / "downloads/Mytune.apk"
TOKEN = os.environ.get("MYUITAR_READ_TOKEN", "")
def api(path):
    env = dict(os.environ, GH_TOKEN=TOKEN)
    return subprocess.check_output(["gh","api",path], env=env, timeout=90)
def get(path):
    return json.loads(api(path))
def version(v):
    if not re.fullmatch(r"\d+\.\d+\.\d+",v): raise ValueError("Invalid version")
    return tuple(map(int,v.split(".")))
def rank(v):
    return version(v["version"]), int(v.get("build",0))
def digest(b): return hashlib.sha256(b).hexdigest()

def main():
    if not TOKEN:
        print("MYUITAR_READ_TOKEN is not configured; retaining previous verified APK.")
        return
    old=json.loads(META.read_text()) if META.exists() else {"version":"0.0.0","build":0}
    candidates=[]
    seen_runs=set()
    for run in get(f"repos/{SOURCE}/actions/runs?branch=main&status=success&per_page=50").get("workflow_runs",[]):
        if run.get("name")!="Android APK" or run.get("conclusion")!="success" or run.get("head_branch")!="main": continue
        sha=run.get("head_sha","")
        if not re.fullmatch(r"[a-f0-9]{40}",sha):continue
        if sha in seen_runs:continue
        seen_runs.add(sha)
        if sha==old.get("commit") and int(run["id"])<=int(old.get("build",0)):continue
        for a in get(f"repos/{SOURCE}/actions/runs/{run['id']}/artifacts").get("artifacts",[]):
            m=re.fullmatch(r"(?:Myuitar|Mytune)-(\d+\.\d+\.\d+)-Android",a["name"])
            if not m or a.get("expired") or not a.get("size_in_bytes"):continue
            if (version(m[1]),run["id"])<=rank(old):continue
            candidates.append((version(m[1]),run["id"],m[1],sha,a))
    for _,run_id,v,sha,a in sorted(candidates,key=lambda x:x[:2],reverse=True):
        try:
            src=get(f"repos/{SOURCE}/contents/app/build.gradle?ref={sha}")
            gradle=base64.b64decode(src["content"]).decode()
            if re.search(r"versionName\s+['\"]([^'\"]+)['\"]",gradle).group(1)!=v:raise ValueError("Source version mismatch")
            expected=a.get("digest","")
            if not re.fullmatch(r"sha256:[a-f0-9]{64}",expected):raise ValueError("Missing artifact digest")
            archive=api(f"repos/{SOURCE}/actions/artifacts/{a['id']}/zip")
            if digest(archive)!=expected[7:]:raise ValueError("Artifact digest mismatch")
            with zipfile.ZipFile(io.BytesIO(archive)) as z:
                names=[n for n in z.namelist() if re.fullmatch(r"(?:Myuitar|Mytune)-"+re.escape(v)+r"\.apk",n)]
                if len(names)!=1:raise ValueError("Missing APK")
                apk=z.read(names[0])
            with zipfile.ZipFile(io.BytesIO(apk)) as z:
                if not {"AndroidManifest.xml","classes.dex"}<=set(z.namelist()) or z.testzip() is not None:raise ValueError("Invalid APK")
            meta={"version":v,"file":"Mytune.apk","sha256":digest(apk),"size":len(apk),"commit":sha,"build":run_id}
            APK.parent.mkdir(parents=True,exist_ok=True)
            APK.write_bytes(apk)
            META.write_text(json.dumps(meta,indent=2)+"\n")
            print("Verified Myuitar",v,sha,meta["sha256"])
            return
        except Exception as e:
            print("Skipping invalid candidate",v, type(e).__name__,str(e))
    if candidates:raise RuntimeError("Newer builds found, but none passed verification; previous APK retained.")
    print("Keeping last verified Myuitar",old["version"])

if __name__=="__main__": main()
