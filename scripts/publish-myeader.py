"""Mirror successful main release candidates into public Myappz release assets."""
import base64, hashlib, json, os, pathlib, re, subprocess, tempfile, zipfile
SOURCE="m6a6t6i-hue/myeader"
DEST="m6a6t6i-hue/Myappz"
META=pathlib.Path("myeader-download.json")
TOKEN=os.environ.get("MYEADER_READ_TOKEN","")
def gh(args,token=None):
    env=dict(os.environ)
    if token:env["GH_TOKEN"]=token
    return subprocess.check_output(["gh",*args],env=env,timeout=600)
def api(path,token=None):return json.loads(gh(["api",path],token))
def version(v):return tuple(map(int,v.split(".")))
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def main():
    if not TOKEN:raise SystemExit("Set MYEADER_READ_TOKEN with Actions and Contents read access to myeader.")
    meta=json.loads(META.read_text())
    for platform,workflow,name,source_path in [
        ("android","android.yml","Myeader.apk","app/build.gradle"),
        ("windows","desktop.yml","Myeader-Setup.exe","desktop/package.json")]:
        old=meta.get(platform,{"version":"0.0.0","run":0,"attempt":0})
        old_rank=(version(old["version"]),old["run"],old.get("attempt",0))
        candidates=[]
        runs=api(f"repos/{SOURCE}/actions/workflows/{workflow}/runs?branch=main&status=success&per_page=50",TOKEN)["workflow_runs"]
        for run in runs:
            if run["conclusion"]!="success" or run["head_branch"]!="main":continue
            for a in api(f"repos/{SOURCE}/actions/runs/{run['id']}/artifacts",TOKEN)["artifacts"]:
                m=re.fullmatch("Myeader-Release-"+platform.capitalize()+r"-(\d+\.\d+\.\d+)",a["name"])
                if not m or a["expired"]:continue
                rank=(version(m[1]),run["id"],run.get("run_attempt",1))
                if rank>old_rank:candidates.append((rank,m[1],run,a))
        for rank,v,run,a in sorted(candidates,key=lambda x:x[0],reverse=True):
            sha=run["head_sha"]
            source=api(f"repos/{SOURCE}/contents/{source_path}?ref={sha}",TOKEN)
            raw=base64.b64decode(source["content"]).decode()
            actual=json.loads(raw)["version"] if platform=="windows" else re.search(r"versionName\s+['\"]([^'\"]+)['\"]",raw).group(1)
            if actual!=v:continue
            expected=a.get("digest","")
            if not re.fullmatch(r"sha256:[0-9a-f]{64}",expected):continue
            with tempfile.TemporaryDirectory() as tmp:
                tmp=pathlib.Path(tmp);archive=tmp/"artifact.zip";target=tmp/name
                with archive.open("wb") as out:
                    subprocess.run(["gh","api",f"repos/{SOURCE}/actions/artifacts/{a['id']}/zip"],env=dict(os.environ,GH_TOKEN=TOKEN),stdout=out,check=True,timeout=600)
                if digest(archive)!=expected[7:]:raise RuntimeError("Artifact digest mismatch")
                original=f"Myeader-{v}.apk" if platform=="android" else f"Myeader-{v}-Setup.exe"
                with zipfile.ZipFile(archive) as z:
                    info=z.getinfo(original)
                    if info.file_size<10000 or info.file_size>2_000_000_000:raise ValueError("Invalid asset size")
                    with z.open(info) as inp,target.open("wb") as out:
                        import shutil
                        shutil.copyfileobj(inp,out)
                if platform=="android":
                    with zipfile.ZipFile(target) as z:
                        if not {"AndroidManifest.xml","classes.dex"}<=set(z.namelist()) or z.testzip() is not None:raise ValueError("Invalid APK")
                else:
                    with target.open("rb") as f:
                        if f.read(2)!=b"MZ":raise ValueError("Invalid Windows installer")
                sha256=digest(target);tag=f"myeader-{platform}-{run['id']}-{rank[2]}"
                try:release=api(f"repos/{DEST}/releases/tags/{tag}")
                except subprocess.CalledProcessError:
                    gh(["release","create",tag,str(target),"--repo",DEST,"--target","main","--title",f"Myeader {v} ({platform})","--notes","Noncommercial release. Wilga CC BY-NC 4.0. See the Myeader product page for license information.","--draft","--latest=false"])
                    release=api(f"repos/{DEST}/releases/tags/{tag}")
                assets=[x for x in release["assets"] if x["name"]==name]
                if not assets:
                    gh(["release","upload",tag,str(target),"--repo",DEST])
                    release=api(f"repos/{DEST}/releases/tags/{tag}")
                    assets=[x for x in release["assets"] if x["name"]==name]
                if len(assets)!=1 or assets[0].get("digest")!="sha256:"+sha256:raise RuntimeError("Public release asset hash mismatch")
                if release["draft"]:gh(["release","edit",tag,"--repo",DEST,"--draft=false","--latest=false"])
                meta[platform]={"version":v,"file":name,"sha256":sha256,"size":target.stat().st_size,"commit":sha,"run":run["id"],"attempt":rank[2],"tag":tag,"url":f"https://github.com/{DEST}/releases/download/{tag}/{name}"}
                META.write_text(json.dumps(meta,indent=2)+"\n")
                print("Verified",platform,v,sha256)
                break
if __name__=="__main__":main()
