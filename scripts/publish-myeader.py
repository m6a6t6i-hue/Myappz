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
                # Draft releases are not returned by the published tag endpoint.
                # Locate an existing draft (including one left by a failed run)
                # via the authenticated release listing and use its numeric ID.
                pages=json.loads(gh(["api","--paginate","--slurp",f"repos/{DEST}/releases?per_page=100"]))
                matches=[x for page in pages for x in page if x["tag_name"]==tag]
                if len(matches)>1:raise RuntimeError("Multiple releases for "+tag)
                if matches:
                    release=matches[0]
                else:
                    release=json.loads(gh(["api","--method","POST",f"repos/{DEST}/releases",
                        "-f",f"tag_name={tag}","-f","target_commitish=main",
                        "-f",f"name=Myeader {v} ({platform})",
                        "-f","body=Noncommercial release. Wilga CC BY-NC 4.0. See the Myeader product page for license information.",
                        "-F","draft=true","-f","make_latest=false"]))
                release_endpoint=f"repos/{DEST}/releases/{release['id']}"
                release=api(release_endpoint)
                assets=[x for x in release["assets"] if x["name"]==name]
                if not assets:
                    upload=release["upload_url"].split("{",1)[0]+"?name="+name
                    gh(["api","--method","POST",upload,"-H","Content-Type: application/octet-stream","--input",str(target)])
                    release=api(release_endpoint)
                    assets=[x for x in release["assets"] if x["name"]==name]
                if len(assets)!=1 or assets[0].get("digest")!="sha256:"+sha256 or assets[0].get("state")!="uploaded":raise RuntimeError("Public release asset hash mismatch")
                if release["draft"]:
                    gh(["api","--method","PATCH",release_endpoint,"-F","draft=false","-f","make_latest=false"])
                public=api(release_endpoint)
                if public["draft"] or public["tag_name"]!=tag:raise RuntimeError("Release not published")
                if not any(x["name"]==name and x.get("digest")=="sha256:"+sha256 and x.get("state")=="uploaded" for x in public["assets"]):raise RuntimeError("Published asset verification failed")
                meta[platform]={"version":v,"file":name,"sha256":sha256,"size":target.stat().st_size,"commit":sha,"run":run["id"],"attempt":rank[2],"tag":tag,"url":f"https://github.com/{DEST}/releases/download/{tag}/{name}"}
                META.write_text(json.dumps(meta,indent=2)+"\n")
                print("Verified",platform,v,sha256)
                break
if __name__=="__main__":main()
