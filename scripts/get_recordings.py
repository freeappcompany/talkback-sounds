#!/usr/bin/env python3
"""Retrieve only the individual notes, metadata and licenses chosen for the Talkback maps.
Run on the authoring machine. The app and ordinary catalogue builds never run this file.
"""
import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import threading
import time
from urllib.parse import quote

REPOS = {
    "GregSullivan.E-Pianos": ("sfzinstruments/GregSullivan.E-Pianos", "8c3e581acda3594b553948ff0222d4f84a698376"),
    "Discord-SFZ-GM-Bank": ("sfzinstruments/Discord-SFZ-GM-Bank", "7a9c478fe331f94f246d33332f0adedb25bbbe27"),
    "jlearman.jRhodes3d": ("sfzinstruments/jlearman.jRhodes3d", "4508215a0ec6613a2af19d6f4dc7b329e0e7bba0"),
    "VCSL": ("sgossner/VCSL", "c1ea7bcc3c7309650ab0da9d15c9cd1fbc4a4c7e"),
    "VSCO-2-CE": ("sgossner/VSCO-2-CE", "440300901dfe9275fd84e0b7763af1f8443ae62e"),
}
STUDIO = ("TX81Z/Clavisynth/", "TX81Z/FM Piano/", "/Renaissance Organ/", "/Pipe Organ/",
          "/Wine Glasses/", "/Vibraphone/Bowed/", "/Glockenspiel/", "/Kalimba, Tanzania/")
ORCH = {
    "Strings/Cello Section": ["spic","susvib","trem"],
    "Strings/Viola Section": ["spic","susvib","trem"],
    "Strings/Violin Section": ["Spic","susVib","Trem"],
    "Strings/Solo Contrabass": ["Spic","SusNV","Trem"],
    "Brass/F Horn": ["sus","stac"],
    "Brass/Trumpet": ["sus","stac"],
    "Brass/Tenor Trombone": ["sus","stac"],
    "Woodwinds/Flute": ["susNV","susvib","stac"],
    "Woodwinds/Clarinet": ["susLong","stac"],
    "Woodwinds/Oboe": ["Sus","Stacc"],
    "Woodwinds/Bassoon": ["sus","stac"],
}
def wanted(name, path):
    if path in ("LICENSE","LICENSE.txt","README.md","Readme.txt"):
        return True
    if name == "GregSullivan.E-Pianos":
        return path.endswith((".wav",".flac",".sfz"))
    if name == "Discord-SFZ-GM-Bank":
        return path.startswith("Discord GM/Melodic/026-Acoustic Guitar (steel)") and path.endswith((".wav",".sfz"))
    if name == "jlearman.jRhodes3d":
        return path.endswith((".flac",".sfz"))
    if not path.endswith(".wav"):
        return False
    if name == "VCSL":
        return any(s in path for s in STUDIO)
    if name == "VSCO-2-CE":
        parent = path.split("/")
        if len(parent)<4:
            return False
        return parent[2] in ORCH.get("/".join(parent[:2]),[])
    return False

def guarded(folder, path):
    if any(p in ("",".","..") for p in path.split("/")) or "\\" in path:
        raise ValueError(f"Unexpected path {path}")
    end = folder / path
    if end.is_symlink() or not end.resolve().is_relative_to(folder.resolve()):
        raise ValueError(f"Bad link or path under {folder}")
    return end

THREAD = threading.local()
def receive(url, limit):
    import requests
    if not hasattr(THREAD,"network"):
        THREAD.network = requests.Session()
    with THREAD.network.get(url,timeout=(12,50),stream=True) as response:
        response.raise_for_status()
        if not response.url.startswith("https://"):
            raise ValueError("Insecure URL")
        data = bytearray()
        for chunk in response.iter_content(chunk_size=262144):
            data += chunk
            if len(data)>limit:
                raise ValueError(f"Oversize response for {url}")
        return data

def fetch_tree(root, name, offline=False):
    repo, commit = REPOS[name]
    meta = root / "meta"
    meta.mkdir(exist_ok=True,parents=True)
    path = meta / (name+".tree.json")
    if not path.exists():
        if offline:
            raise FileNotFoundError(path)
        data = receive(f"https://api.github.com/repos/{repo}/git/trees/{commit}?recursive=1",16*1024**2)
        path.write_bytes(data)
    index = json.loads(path.read_bytes())
    if index["sha"] != commit or index.get("truncated"):
        raise ValueError("Incomplete tree or wrong commit")
    return [v for v in index["tree"] if v["type"]=="blob" and v.get("mode") in ("100644","100755") and wanted(name,v["path"])]

def fetch_one(desc):
    root, name, entry, offline = desc
    repo, commit = REPOS[name]
    path, length = entry["path"],entry["size"]
    if length <= 0 or length>128*1024**2:
        raise ValueError(path)
    url = f"https://raw.githubusercontent.com/{repo}/{commit}/{quote(path)}"
    dest = guarded(root/"raw"/name, path)
    if offline and not dest.is_file():
        raise FileNotFoundError(dest)
    dest.parent.mkdir(parents=True,exist_ok=True)
    for i in range(5):
        try:
            data = dest.read_bytes() if dest.exists() else receive(url,length)
            contents = f"blob {length}\0".encode()+data
            if len(data) != length or hashlib.sha1(contents).hexdigest()!=entry["sha"]:
                raise ValueError("Incorrect file contents")
            if not dest.exists():
                tmp = dest.with_name(dest.name+".part")
                with tmp.open("xb") as f:
                    f.write(data)
                tmp.replace(dest)
            return length
        except Exception as e:
            if i>=4 or offline:
                print("Could not retrieve",path,type(e).__name__,str(e)[:190],flush=True)
                return 0
            time.sleep(2**i)
    return 0

def fetch(root, names, jobs, offline=False):
    tasks=[(root,n,v,offline) for n in names for v in fetch_tree(root,n,offline)]
    print("Selected",len(tasks),"files",sum(d[2]["size"] for d in tasks),"bytes",flush=True)
    done=errors=0
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1,min(10,jobs))) as pool:
        for i,size in enumerate(pool.map(fetch_one,tasks),1):
            if not size: errors+=1
            done += size
            if i%50==0:
                print(i,"/",len(tasks),done,"bytes",errors,"errors",flush=True)
    print("Verified",len(tasks)-errors,"files",done,"bytes",errors,"errors",flush=True)
    return errors

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources",type=Path,required=True)
    parser.add_argument("--jobs",default=5,type=int)
    parser.add_argument("--offline",action="store_true",help="verify the local source cache only")
    parser.add_argument("repos",nargs="*",help="Selected libraries, defaults to all")
    a=parser.parse_args()
    raise SystemExit(1 if fetch(a.sources.resolve(), a.repos or list(REPOS),a.jobs,a.offline) else 0)
