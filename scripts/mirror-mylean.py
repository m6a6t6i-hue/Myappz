"""Mylean uses its verified public release directly; no binary mirror or token needed.
Keep approved download metadata separate from the MyAppz mirror release tag."""
import json
from pathlib import Path
APPROVED = json.loads("{\"myleaner-windows\":{\"version\":\"0.3.0\",\"build\":\"\",\"date\":\"2026-12-02T11:09:48Z\",\"sha256\":\"c8bfe726a43ce9d5f48c73394071b9db0b312c05fe94b387bab2738e396f0eb6\",\"commit\":\"915af4f906eb1366adf325bfb139a2f8da09be5a\",\"url\":\"https://github.com/m6a6t6i-hue/mycleaner/releases/download/v0.2.93/Myleaner-Windows-x64.exe\",\"file\":\"Myleaner-Windows-x64.exe\"},\"myleaner-android\":{\"version\":\"0.3.0\",\"build\":\"\",\"date\":\"2026-12-02T11:09:43Z\",\"sha256\":\"e49535f971b8093de5f2dc7ad2780cff3c56940e317db391476933be9f98ac4a\",\"commit\":\"915af4f906eb1366adf325bfb139a2f8da09be5a\",\"url\":\"https://github.com/m6a6t6i-hue/mycleaner/releases/download/v0.2.93/Myleaner-Android.apk\",\"file\":\"Myleaner-Android.apk\"}}")
path = Path("versions.json")
meta = json.loads(path.read_text())
meta.update(APPROVED)
meta.pop("myleanerLicensesSha256", None)
path.write_text(json.dumps(meta, indent=2) + "\n")
print("Mylean: verified direct public release 0.3.0")
