"""Select the newest complete successful public Mylean release."""
import json,re,urllib.request,urllib.error,base64,sys,os
from pathlib import Path
REPO="m6a6t6i-hue/mycleaner"
BASE=f"https://api.github.com/repos/{REPO}"
NAMES={"myleaner-windows":"Myleaner-Windows-x64.exe","myleaner-android":"Myleaner-Android.apk"}
def get(path):
    headers={"Accept":"application/vnd.github+json","User-Agent":"MyAppz-release-verifier"}
    token=os.environ.get("GH_TOKEN")
    if token:headers["Authorization"]="Bearer "+token
    try:
        with urllib.request.urlopen(urllib.request.Request(BASE+path,headers=headers),timeout=25) as r:return json.load(r)
    except urllib.error.HTTPError as e:
        if not token or e.code not in (401,403,404):raise
        headers.pop("Authorization",None)
        with urllib.request.urlopen(urllib.request.Request(BASE+path,headers=headers),timeout=25) as r:return json.load(r)
def version(v):return tuple(map(int,v.split(".")))
def refresh(meta):
    old=meta.get("myleaner-android",{})
    best=None
    # Discover from successful build runs as well as the release listing. The
    # latter can lag behind direct tag lookups immediately after publication.
    releases={}
    known_runs={}
    try:
        for run in get("/actions/runs?per_page=50").get("workflow_runs",[]):
            if run.get("name")!="Myleaner builds" or run.get("head_branch")!="main" or run.get("conclusion")!="success":continue
            sha=run.get("head_sha","")
            if not re.fullmatch(r"[a-f0-9]{40}",sha):continue
            tag="v0.2."+str(run["run_number"])
            if old.get("build") and run["run_number"]<=int(old["build"]):continue
            try:
                rel=get("/releases/tags/"+tag)
                if rel.get("target_commitish")==sha:
                    releases[tag]=rel
                    known_runs[sha]=run
            except urllib.error.HTTPError as e:
                if e.code!=404:print("Mylean tag lookup failed",tag,str(e))
    except Exception as e:print("Mylean build discovery failed:",str(e))
    try:
        for release in get("/releases?per_page=20"):
            tag=release["tag_name"]
            match=re.fullmatch(r"v0\.2\.(\d+)",tag)
            if match and old.get("build") and int(match.group(1))<=int(old["build"]):continue
            releases.setdefault(tag,release)
    except Exception as e:print("Mylean release list failed:",str(e))
    for release in releases.values():
        if release.get("draft") or str(release.get("name","")).startswith("Unsupported"):continue
        sha=release.get("target_commitish","")
        if not re.fullmatch(r"[a-f0-9]{40}",sha):continue
        assets={a["name"]:a for a in release.get("assets",[]) if a.get("state")=="uploaded" and a.get("size",0)>0 and re.fullmatch(r"sha256:[a-f0-9]{64}",a.get("digest") or "")}
        if not set(NAMES.values()).union({"SHA256SUMS.txt","Myleaner-Licenses.zip"})<=assets.keys():continue
        run=known_runs.get(sha)
        if not run:
            try:
                runs=get("/actions/workflows/build.yml/runs?branch=main&status=success&head_sha="+sha+"&per_page=5").get("workflow_runs",[])
                run=next((x for x in runs if x.get("head_sha")==sha and x.get("head_branch")=="main" and x.get("conclusion")=="success"),None)
            except Exception as e:
                print("Skipping unverified release",release.get("tag_name"),str(e));continue
        if not run:continue
        raw=get("/contents/android/app/build.gradle?ref="+sha)
        v=re.search(r"versionName\s+['\"]([0-9]+\.[0-9]+\.[0-9]+)['\"]",base64.b64decode(raw["content"]).decode()).group(1)
        win=get("/contents/windows/Myleaner.csproj?ref="+sha)
        if "<Version>"+v+"</Version>" not in base64.b64decode(win["content"]).decode():continue
        rank=(version(v),run["run_number"])
        if old.get("version") and rank<(version(old["version"]),int(old.get("build") or 0)):continue
        candidate={}
        for key,name in NAMES.items():
            a=assets[name];url=f"https://github.com/{REPO}/releases/download/{release['tag_name']}/{name}"
            if a["browser_download_url"]!=url:raise ValueError("Unexpected asset URL")
            candidate[key]={"version":v,"build":str(run["run_number"]),"date":a["updated_at"],"sha256":a["digest"][7:],"commit":sha,"url":url,"file":name}
        if best is None or rank>best[0]:best=(rank,candidate)
    if best:meta.update(best[1]);print("Mylean: verified public version",best[1]["myleaner-android"]["version"])
    return meta
def render_fallback(root,meta):
    for path in (root/"index.html",root/"myleaner/index.html"):
        html=path.read_text(encoding="utf-8")
        for key in NAMES:
            v=meta[key]
            html=re.sub(r'data-download="'+key+r'" href="[^"]+" data-fallback-version="[^"]+" data-fallback-url="[^"]+" data-fallback-file="[^"]+" data-fallback-sha256="[^"]+"',f'data-download="{key}" href="{v["url"]}" data-fallback-version="{v["version"]}" data-fallback-url="{v["url"]}" data-fallback-file="{v["file"]}" data-fallback-sha256="{v["sha256"]}"',html)
            html=re.sub(r'<small data-version="'+key+r'">[^<]*</small>',f'<small data-version="{key}">v{v["version"]}</small>',html)
        path.write_text(html,encoding="utf-8")
if __name__=="__main__":
    root=Path(sys.argv[1]) if len(sys.argv)>1 else Path(".")
    path=root/"versions.json";meta=json.loads(path.read_text())
    try:refresh(meta)
    except Exception as e:print("Keeping last verified Mylean release:",str(e))
    path.write_text(json.dumps(meta,indent=2)+"\n")
    if len(sys.argv)>1:render_fallback(root,meta)
