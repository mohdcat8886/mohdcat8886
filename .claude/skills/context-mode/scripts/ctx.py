#!/usr/bin/env python3
"""ctx: keep large command/file output out of the context window.

Output is stored in a per-project SQLite FTS5 index; only a short summary
and the chunks you search for are printed.

  ctx.py exec  "<shell command>" [-q QUERY ...] [--label L] [--timeout S]
  ctx.py batch -c "<cmd>" [-c "<cmd>" ...] [-q QUERY ...]
  ctx.py index PATH|- [PATH ...] [--label L] [-q QUERY ...]
  ctx.py search QUERY [QUERY ...] [--source ID|LABEL] [--limit N]
  ctx.py show  CHUNK_ID [CHUNK_ID ...]
  ctx.py list | stats
  ctx.py purge [--source ID|LABEL] [--all]
"""
import argparse
import hashlib
import os
import re
import sqlite3
import subprocess
import sys
import time

INLINE_MAX = 4096        # output this small is printed whole, not indexed
MAX_CHUNK = 4096         # max bytes per indexed chunk
SNIPPET_MAX = 800        # max bytes per search hit
RRF_K = 60               # reciprocal rank fusion constant
PREVIEW_LINES = 8        # head/tail lines shown for indexed output
EXEC_TIMEOUT = 600


def project_root():
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, timeout=5)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except Exception:
        pass
    return os.getcwd()


def db_path():
    home = os.environ.get("CTX_HOME", os.path.expanduser("~/.context-mode"))
    os.makedirs(home, exist_ok=True)
    root = project_root()
    tag = hashlib.sha1(root.encode()).hexdigest()[:12]
    name = re.sub(r"[^A-Za-z0-9_.-]", "_", os.path.basename(root)) or "root"
    return os.path.join(home, f"{name}-{tag}.db")


def connect():
    con = sqlite3.connect(db_path(), timeout=5)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript("""
    CREATE TABLE IF NOT EXISTS sources(
      id INTEGER PRIMARY KEY, label TEXT, kind TEXT, created REAL,
      bytes INTEGER, lines INTEGER, exit_code INTEGER);
    CREATE TABLE IF NOT EXISTS chunks(
      id INTEGER PRIMARY KEY, source_id INTEGER, seq INTEGER,
      title TEXT, body TEXT, start_line INTEGER);
    CREATE VIRTUAL TABLE IF NOT EXISTS fts_words USING fts5(
      title, body, tokenize='porter unicode61');
    CREATE VIRTUAL TABLE IF NOT EXISTS fts_tri USING fts5(
      title, body, tokenize='trigram');
    """)
    return con


# ---------- chunking ----------

HEADING = re.compile(r"^(#{1,6})\s+(.*)")


def chunk_text(text):
    """Split into <=MAX_CHUNK byte chunks, keeping markdown sections and
    fenced code blocks together where they fit. Yields (title, body, line)."""
    lines = text.splitlines(keepends=True)
    sections, cur, title, start, in_fence = [], [], "", 1, False
    for i, ln in enumerate(lines, 1):
        if ln.lstrip().startswith("```"):
            in_fence = not in_fence
        m = None if in_fence else HEADING.match(ln)
        if m and cur:
            sections.append((title, cur, start))
            cur, start = [], i
        if m:
            title = m.group(2).strip()
        cur.append(ln)
    if cur:
        sections.append((title, cur, start))

    for title, sec, start in sections:
        buf, size, bstart = [], 0, start
        for off, ln in enumerate(sec):
            n = len(ln.encode())
            if buf and size + n > MAX_CHUNK:
                yield title, "".join(buf), bstart
                buf, size, bstart = [], 0, start + off
            while n > MAX_CHUNK:  # pathological single long line
                yield title, ln[:MAX_CHUNK], start + off
                ln = ln[MAX_CHUNK:]
                n = len(ln.encode())
            buf.append(ln)
            size += n
        if buf:
            yield title, "".join(buf), bstart


def store(con, label, kind, text, exit_code=None):
    cur = con.execute(
        "INSERT INTO sources(label,kind,created,bytes,lines,exit_code) "
        "VALUES(?,?,?,?,?,?)",
        (label, kind, time.time(), len(text.encode()),
         text.count("\n") + (1 if text and not text.endswith("\n") else 0),
         exit_code))
    sid = cur.lastrowid
    n = 0
    for seq, (title, body, line) in enumerate(chunk_text(text)):
        cid = con.execute(
            "INSERT INTO chunks(source_id,seq,title,body,start_line) "
            "VALUES(?,?,?,?,?)", (sid, seq, title, body, line)).lastrowid
        con.execute("INSERT INTO fts_words(rowid,title,body) VALUES(?,?,?)",
                    (cid, title, body))
        con.execute("INSERT INTO fts_tri(rowid,title,body) VALUES(?,?,?)",
                    (cid, title, body))
        n += 1
    con.commit()
    return sid, n


# ---------- search ----------

def _terms(q):
    return [t for t in re.findall(r"[\w./:-]+", q, re.UNICODE) if t]


def _quote(t):
    return '"' + t.replace('"', '""') + '"'


def _fts(con, table, match, src, limit):
    sql = (f"SELECT f.rowid FROM {table} f JOIN chunks c ON c.id=f.rowid "
           f"WHERE {table} MATCH ? " + ("AND c.source_id=? " if src else "") +
           "ORDER BY bm25(" + table + ", 2.0, 1.0) LIMIT ?")
    args = [match] + ([src] if src else []) + [limit]
    try:
        return [r[0] for r in con.execute(sql, args)]
    except sqlite3.OperationalError:
        return []


def search(con, query, src=None, limit=5):
    terms = _terms(query)
    if not terms:
        return []
    pool = limit * 4
    words = _fts(con, "fts_words", " AND ".join(map(_quote, terms)), src, pool)
    if not words:
        words = _fts(con, "fts_words", " OR ".join(map(_quote, terms)), src, pool)
    tri_terms = [t for t in terms if len(t) >= 3]
    tri = []
    if tri_terms:
        tri = _fts(con, "fts_tri", " AND ".join(map(_quote, tri_terms)), src, pool)
        if not tri:
            tri = _fts(con, "fts_tri", " OR ".join(map(_quote, tri_terms)), src, pool)
    score = {}
    for lst in (words, tri):
        for rank, cid in enumerate(lst, 1):
            score[cid] = score.get(cid, 0) + 1.0 / (RRF_K + rank)
    return sorted(score, key=score.get, reverse=True)[:limit]


def snippet(body, terms):
    """Matching lines with 2 lines of context each, capped at SNIPPET_MAX."""
    lines = body.splitlines()
    if len(lines) <= 12 and len(body.encode()) <= SNIPPET_MAX:
        return body
    keys = [t.lower() for t in terms]
    # crude stem so porter-matched words ("failing" ~ "failed") still highlight
    stems = [k[:len(k) - 2] for k in keys if k.isalpha() and len(k) >= 6]
    hit = [i for i, l in enumerate(lines)
           if any(k in l.lower() for k in keys + stems)]
    if not hit:
        hit = [0]
    keep = sorted({j for i in hit for j in range(i - 2, i + 3)
                   if 0 <= j < len(lines)})
    out, size, prev = [], 0, None
    for j in keep:
        if prev is not None and j != prev + 1:
            out.append("…")
        ln = lines[j][:300]
        size += len(ln.encode()) + 1
        if size > SNIPPET_MAX:
            out.append("…")
            break
        out.append(ln)
        prev = j
    if keep and keep[0] > 0:
        out.insert(0, "…")
    return "\n".join(out)


def print_hits(con, queries, src=None, limit=5):
    for q in queries:
        ids = search(con, q, src, limit)
        print(f"\n=== search: {q!r} — {len(ids)} hit(s)")
        terms = _terms(q)
        for cid in ids:
            row = con.execute(
                "SELECT c.id,c.source_id,c.title,c.body,c.start_line,s.label "
                "FROM chunks c JOIN sources s ON s.id=c.source_id WHERE c.id=?",
                (cid,)).fetchone()
            cid, sid, title, body, line, label = row
            head = f"--- chunk {cid} | source {sid} ({label}) | line ~{line}"
            if title:
                head += f" | § {title}"
            print(head)
            print(snippet(body, terms).rstrip())
        if not ids:
            print("(no matches — try other words, a shorter term, or `list`)")


# ---------- commands ----------

def resolve_source(con, ref):
    if ref is None:
        return None
    if str(ref).isdigit():
        return int(ref)
    row = con.execute("SELECT id FROM sources WHERE label=? ORDER BY id DESC",
                      (ref,)).fetchone()
    if not row:
        sys.exit(f"ctx: no source labelled {ref!r}")
    return row[0]


def summarize(con, sid, nchunks, text, label, exit_code=None):
    lines = text.splitlines()
    ec = "" if exit_code is None else f" | exit {exit_code}"
    print(f"[ctx] indexed source {sid} ({label}): {len(text.encode()):,} B, "
          f"{len(lines):,} lines, {nchunks} chunk(s){ec}")
    if len(lines) > 2 * PREVIEW_LINES:
        print("\n".join(l[:300] for l in lines[:PREVIEW_LINES]))
        print(f"  … {len(lines) - 2 * PREVIEW_LINES:,} lines indexed, not shown …")
        print("\n".join(l[:300] for l in lines[-PREVIEW_LINES:]))
    else:
        print("\n".join(l[:300] for l in lines))
    print(f"[ctx] search it: ctx.py search \"<terms>\" --source {sid}")


def run_one(con, cmd, label, timeout, queries):
    try:
        p = subprocess.run(cmd, shell=True, capture_output=True, text=True,
                           errors="replace", timeout=timeout)
        out, code = p.stdout + (("\n[stderr]\n" + p.stderr) if p.stderr else ""), p.returncode
    except subprocess.TimeoutExpired as e:
        def _s(x):
            return x.decode(errors="replace") if isinstance(x, bytes) else (x or "")
        out = _s(e.stdout) + "\n[stderr]\n" + _s(e.stderr) + f"\n[ctx] TIMEOUT after {timeout}s"
        code = -1
    if len(out.encode()) <= INLINE_MAX and not queries:
        print(f"[ctx] $ {cmd}  (exit {code}, {len(out.encode())} B, not indexed)")
        print(out.rstrip())
        return
    sid, n = store(con, label or cmd[:80], "exec", out, code)
    print(f"[ctx] $ {cmd}")
    summarize(con, sid, n, out, label or cmd[:80], code)
    if queries:
        print_hits(con, queries, sid)


def main():
    ap = argparse.ArgumentParser(prog="ctx.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    e = sub.add_parser("exec"); e.add_argument("command")
    e.add_argument("-q", "--query", action="append", default=[])
    e.add_argument("--label"); e.add_argument("--timeout", type=int, default=EXEC_TIMEOUT)

    b = sub.add_parser("batch")
    b.add_argument("-c", "--command", action="append", required=True)
    b.add_argument("-q", "--query", action="append", default=[])
    b.add_argument("--timeout", type=int, default=EXEC_TIMEOUT)

    i = sub.add_parser("index"); i.add_argument("paths", nargs="+")
    i.add_argument("--label"); i.add_argument("-q", "--query", action="append", default=[])

    s = sub.add_parser("search"); s.add_argument("queries", nargs="+")
    s.add_argument("--source"); s.add_argument("--limit", type=int, default=5)

    sh = sub.add_parser("show"); sh.add_argument("ids", nargs="+", type=int)
    sub.add_parser("list"); sub.add_parser("stats")
    pu = sub.add_parser("purge"); pu.add_argument("--source")
    pu.add_argument("--all", action="store_true")

    a = ap.parse_args()
    con = connect()

    if a.cmd == "exec":
        run_one(con, a.command, a.label, a.timeout, a.query)
    elif a.cmd == "batch":
        for c in a.command:
            run_one(con, c, None, a.timeout, [])
            print()
        if a.query:
            print_hits(con, a.query)
    elif a.cmd == "index":
        sids = []
        for pth in a.paths:
            text = sys.stdin.read() if pth == "-" else open(
                pth, encoding="utf-8", errors="replace").read()
            label = a.label or ("stdin" if pth == "-" else pth)
            sid, n = store(con, label, "index", text)
            sids.append(sid)
            print(f"[ctx] indexed source {sid} ({label}): "
                  f"{len(text.encode()):,} B, {n} chunk(s)")
        if a.query:
            print_hits(con, a.query, sids[0] if len(sids) == 1 else None)
    elif a.cmd == "search":
        print_hits(con, a.queries, resolve_source(con, a.source), a.limit)
    elif a.cmd == "show":
        for cid in a.ids:
            row = con.execute("SELECT body FROM chunks WHERE id=?", (cid,)).fetchone()
            print(f"--- chunk {cid}\n" + (row[0].rstrip() if row else "(not found)"))
    elif a.cmd == "list":
        for r in con.execute("SELECT id,kind,label,bytes,lines,exit_code,"
                             "datetime(created,'unixepoch') FROM sources "
                             "ORDER BY id DESC LIMIT 50"):
            ec = "" if r[5] is None else f" exit={r[5]}"
            print(f"{r[0]:>4} {r[1]:<5} {r[3]:>10,} B {r[4]:>7,} lines{ec}  {r[6]}  {r[2]}")
    elif a.cmd == "stats":
        n, b_ = con.execute("SELECT count(*), coalesce(sum(bytes),0) FROM sources").fetchone()
        c = con.execute("SELECT count(*) FROM chunks").fetchone()[0]
        print(f"[ctx] db: {db_path()}\n[ctx] {n} source(s), {c} chunk(s), "
              f"{b_:,} B kept out of context (~{b_ // 4:,} tokens)")
    elif a.cmd == "purge":
        if a.all:
            ids = [r[0] for r in con.execute("SELECT id FROM sources")]
        elif a.source:
            ids = [resolve_source(con, a.source)]
        else:
            sys.exit("ctx: purge needs --source or --all")
        for sid in ids:
            cids = [r[0] for r in con.execute(
                "SELECT id FROM chunks WHERE source_id=?", (sid,))]
            for cid in cids:
                con.execute("DELETE FROM fts_words WHERE rowid=?", (cid,))
                con.execute("DELETE FROM fts_tri WHERE rowid=?", (cid,))
            con.execute("DELETE FROM chunks WHERE source_id=?", (sid,))
            con.execute("DELETE FROM sources WHERE id=?", (sid,))
        con.commit()
        print(f"[ctx] purged {len(ids)} source(s)")


if __name__ == "__main__":
    main()
