"""Static wheel integrity/inventory check; never import or install reviewed packages."""
import base64
import csv
import hashlib
import io
import json
import pathlib
import re
import urllib.request
import zipfile
from urllib.parse import urlsplit

manifest = json.loads(pathlib.Path("audit/wheel-candidates.json").read_text(encoding="utf-8"))
for item in manifest["packages"]:
    name, version = item["name"], item["version"]
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=30) as response:
        meta = json.load(response)
    matches = [f for f in meta["urls"] if f["filename"] == item["wheel"] and f["digests"]["sha256"] == item["sha256"] and not f.get("yanked")]
    if len(matches) != 1:
        raise ValueError(f"Candidate mismatch: {name}")
    url = matches[0]["url"]
    u = urlsplit(url)
    if u.scheme != "https" or u.hostname != "files.pythonhosted.org":
        raise ValueError("Unexpected download origin")
    with urllib.request.urlopen(url, timeout=60) as response:
        final = urlsplit(response.geturl())
        if final.scheme != "https" or final.hostname != "files.pythonhosted.org":
            raise ValueError("Unexpected redirect")
        data = response.read(128*1024*1024+1)
    if len(data) > 128*1024*1024 or hashlib.sha256(data).hexdigest() != item["sha256"]:
        raise ValueError(f"Archive size or SHA256 mismatch: {name}")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        members = [m for m in z.infolist() if not m.is_dir()]
        names = [m.filename for m in members]
        if len(set(names)) != len(names) or sum(m.file_size for m in members) > 512*1024*1024:
            raise ValueError("Duplicate members or excessive uncompressed size")
        for n in names:
            p = pathlib.PurePosixPath(n)
            if p.is_absolute() or ".." in p.parts or "\\" in n or ":" in n:
                raise ValueError("Unsafe archive path")
        # A wheel has one top-level distribution RECORD. Vendored wheels may
        # contain nested .dist-info/RECORD files; those remain hashed as members.
        records = [n for n in names if n.endswith(".dist-info/RECORD") and n.count("/") == 1]
        if len(records) != 1:
            raise ValueError(f"{name}: missing or multiple top-level RECORDs: {records}")
        record = records[0]
        expected = "-".join(item["wheel"].split("-")[:2]) + ".dist-info/RECORD"
        if record != expected:
            raise ValueError(f"{name}: distribution RECORD mismatch: {record}")
        nested_records = [n for n in names if n.endswith(".dist-info/RECORD") and n != record]
        if nested_records:
            print(json.dumps({"name": name, "nested_records": nested_records}))
        indexed = {}
        for row in csv.reader(io.StringIO(z.read(record).decode("utf-8"))):
            if len(row) != 3 or row[0] in indexed:
                raise ValueError("Malformed RECORD")
            indexed[row[0]] = row[1:]
        if set(indexed) - set(names):
            raise ValueError(f"{name}: RECORD refers to missing members")
        for member in members:
            n = member.filename
            if n == record or n in {record+".jws", record+".p7s"}:
                continue
            if n not in indexed:
                raise ValueError(f"Unlisted member: {n}")
            digest, size = indexed[n]
            algo, sep, encoded = digest.partition("=")
            if not sep or algo not in {"sha256","sha384","sha512"} or int(size) != member.file_size:
                raise ValueError(f"Invalid RECORD: {n}")
            actual = base64.urlsafe_b64encode(hashlib.new(algo,z.read(n)).digest()).decode().rstrip("=")
            if actual != encoded:
                raise ValueError(f"Member hash mismatch: {n}")
        native = [n for n in names if n.lower().endswith((".exe",".dll",".pyd",".so",".sys"))]
        startup = [n for n in names if n.lower().endswith(".pth") or n.rsplit("/",1)[-1] in {"sitecustomize.py","usercustomize.py"}]
        license_files = [n for n in names if re.search(r"(^|/)(licenses?/|licen[cs]e[^/]*$|copying[^/]*$|notice[^/]*$)",n,re.I)]
        print(json.dumps({"name":name,"version":version,"sha256":item["sha256"],"files":len(names),"native_files":native,"startup_files":startup,"license_files":license_files}, ensure_ascii=True))
print("Completed static archive integrity check for",len(manifest["packages"]),"wheel candidates")
print("Integrity is not proof of trust. Native binaries, startup files, licenses and upstream provenance require independent review. No imports or installation performed.")
