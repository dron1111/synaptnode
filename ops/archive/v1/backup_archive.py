"""Local rotating backup of the guest archive only; never alters the live database."""
import argparse,gzip,hashlib,json,os,re,shutil,sqlite3,tempfile,time
from pathlib import Path
from datetime import datetime,timezone

SOURCE=Path("/var/lib/synaptnode-guest-trial/guest-pilot.sqlite3")
ROOT=Path("/var/lib/synaptnode-guest-backups")
KEEP=7
BUDGET=1024**3
RESERVE=2*1024**3
MANAGED=re.compile(r"archive-[0-9]{8}T[0-9]{12}Z\Z")
def digest(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()
def sqlite_ro(p):
    return sqlite3.connect(p.resolve().as_uri()+"?mode=ro",uri=True,timeout=5)
def check(p):
    with sqlite_ro(p) as db:
        db.execute("PRAGMA query_only=ON")
        if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise RuntimeError("Archive integrity check failed")
        return {"records":db.execute("SELECT count(*) FROM proposals").fetchone()[0],
                "articles":db.execute("SELECT count(*) FROM articles").fetchone()[0]}
def existing(root):
    found=[]
    for p in root.iterdir():
        if not MANAGED.fullmatch(p.name) or p.is_symlink() or not p.is_dir():continue
        if {x.name for x in p.iterdir()}!={"archive.sqlite3.gz","receipt.json"}:continue
        a=p/"archive.sqlite3.gz";r=p/"receipt.json"
        if any(x.is_symlink() or not x.is_file() for x in (a,r)):continue
        try:m=json.loads(r.read_text())
        except (ValueError,OSError):continue
        if m.get("format")!="synapt-guest-backup/1" or m.get("status")!="PASS" or m.get("compressed_bytes")!=a.stat().st_size:continue
        found.append((p,a.stat().st_size))
    return sorted(found,key=lambda v:v[0].name,reverse=True)
def backup(source=SOURCE,root=ROOT,keep=KEEP,budget=BUDGET,reserve=RESERVE):
    if source.name!="guest-pilot.sqlite3":raise ValueError("Dedicated guest archive required")
    if not source.is_file() or root.is_symlink():raise RuntimeError("Invalid archive paths")
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    os.chmod(root,0o700)
    # Reserve room for temporary SQLite snapshot and compressed copy.
    sz=source.stat().st_size
    wal=source.with_name(source.name+"-wal")
    if wal.is_file():sz+=wal.stat().st_size
    if shutil.disk_usage(root).free < reserve+max(8*1024**2,3*sz):
        raise RuntimeError("Not enough disk reserve for verified snapshot; prior snapshots retained")
    with tempfile.TemporaryDirectory(prefix=".staging-",dir=root) as tmp:
        stage=Path(tmp);raw=stage/"snapshot.sqlite3";archive=stage/"archive.sqlite3.gz"
        with sqlite_ro(source) as src,sqlite3.connect(raw) as dst:
            src.execute("PRAGMA query_only=ON")
            deadline=time.monotonic()+120
            def progress(status,remaining,total):
                if time.monotonic()>deadline:raise TimeoutError("Snapshot timed out")
            src.backup(dst,pages=128,progress=progress,sleep=.05)
        raw.chmod(0o600)
        counts=check(raw);raw_sha=digest(raw);raw_size=raw.stat().st_size
        with raw.open("rb") as f,gzip.open(archive,"wb",compresslevel=5) as g:shutil.copyfileobj(f,g,1024*1024)
        archive.chmod(0o600)
        n=archive.stat().st_size
        if n>budget:raise RuntimeError("Snapshot exceeds managed backup budget")
        restored=stage/"restore.sqlite3"
        with gzip.open(archive,"rb") as g,restored.open("wb") as f:shutil.copyfileobj(g,f,1024*1024)
        restored.chmod(0o600)
        if digest(restored)!=raw_sha or check(restored)!=counts:raise RuntimeError("Restore verification failed")
        raw.unlink();restored.unlink()
        ts=datetime.now(timezone.utc)
        record={"format":"synapt-guest-backup/1","status":"PASS","utc":ts.isoformat(),"counts":counts,
                "sqlite_sha256":raw_sha,"sqlite_bytes":raw_size,"compressed_sha256":digest(archive),"compressed_bytes":n,
                "restore_verified":True}
        receipt=stage/"receipt.json";receipt.write_text(json.dumps(record,indent=2)+"\n");receipt.chmod(0o600)
        # Flush files before publishing a completed snapshot directory.
        for p in (archive,receipt):
            with p.open("rb") as f:os.fsync(f.fileno())
        final=root/("archive-"+ts.strftime("%Y%m%dT%H%M%S%fZ"))
        if final.exists():raise RuntimeError("Snapshot name collision")
        os.rename(stage,final)
        fd=os.open(root,os.O_RDONLY)
        try:os.fsync(fd)
        finally:os.close(fd)
    # Only remove recognized snapshots from this new managed directory after a new verified snapshot.
    retained=0;used=0;rotated=0
    for p,n in existing(root):
        if p==final or (retained<keep and used+n<=budget):
            retained+=1;used+=n;continue
        shutil.rmtree(p);rotated+=1
    return {**record,"snapshot":str(final),"retained":retained,"managed_bytes":used,"old_managed_backups_rotated":rotated}
if __name__=="__main__":
    os.umask(0o077)
    print(json.dumps(backup(),indent=2))
