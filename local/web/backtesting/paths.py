import os
import stat
import sqlite3
from pathlib import Path

def get_center(center=None):
    if center is None:
        from data_center import center
    return center

def checked(path, base):
    abspath = Path(os.path.abspath(path))
    absbase = Path(os.path.abspath(base))
    try:
        abspath.relative_to(absbase)
    except ValueError:
        raise ValueError(f"Path {abspath} is outside base {absbase}")
    current = Path(abspath.anchor)
    rel = abspath.relative_to(current)
    for part in rel.parts:
        current = current / part
        try:
            st = os.lstat(current)
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(st.st_mode) or getattr(st, "st_file_attributes", 0) & 1024:
            raise ValueError(f"Reparse point detected: {current}")
    return abspath

def safe_path(center, *parts):
    center = get_center(center)
    base = Path(os.path.abspath(center.dir))
    parq = Path(os.path.abspath(Path(center.parquet)))
    expected = Path(os.path.abspath(base / "Parquet"))
    if parq != expected:
        raise ValueError("center.parquet must equal center.dir/Parquet")
    for p in parts:
        if not isinstance(p, str) or p in ("", ".", "..") or any(c in p for c in ("/", "\\", ":", "\x00")):
            raise ValueError(f"Invalid path part: {p!r}")
    result = parq.joinpath(*parts)
    checked(result, base)
    return Path(os.path.abspath(result))

def metadata(center):
    center = get_center(center)
    base = Path(os.path.abspath(center.dir))
    with center.disk:
        db = checked(base / "index.sqlite3", base)
        if not db.exists():
            return {}, {}, []
        conn = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)
        try:
            def query(sql):
                try:
                    return conn.execute(sql).fetchall()
                except sqlite3.OperationalError as e:
                    if "no such table" in str(e):
                        return []
                    raise
            companies = {code: name for code, name in query("SELECT code, name FROM companies")}
            indexes = {code: name for code, name in query("SELECT code, name FROM index_directory")}
            inventory = [{"kind": k, "code": c, "lo": lo, "hi": hi, "n": n}
                         for k, c, lo, hi, n in query("SELECT kind, code, lo, hi, n FROM inventory")]
            return companies, indexes, inventory
        finally:
            conn.close()
