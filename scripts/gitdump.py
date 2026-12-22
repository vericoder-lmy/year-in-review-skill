#!/usr/bin/env python3
"""电脑端很慢时用：只导出用户本人的提交记录，供 scan.py --offline --git-dump 使用。只读。
用法: python3 gitdump.py 缓存1.jsonl [缓存2.jsonl] --author 邮箱 --year 2026 --out git.json"""
import argparse, json, subprocess
from concurrent.futures import ThreadPoolExecutor

ap = argparse.ArgumentParser(description=__doc__); ap.add_argument("cache", nargs="+"); ap.add_argument("--author", action="append", required=True); ap.add_argument("--year", type=int, required=True); ap.add_argument("--out", default="git.json"); a = ap.parse_args()
repos = [k for f in a.cache for k, v in map(json.loads, open(f, encoding="utf-8")) if v and any(x[0] == ".git" and x[1] for x in v)]
esc = lambda m: "".join("\\" + c if c in ".[]*^$\\" else c for c in m)


def go(r):
    try:
        p = subprocess.run(["git", "-c", "safe.directory=*", "-c", "core.fsmonitor=false", "-C", r, "--no-pager", "log", "--branches", "HEAD", "--no-merges", "-i", *["--author=" + esc(m) for m in a.author], f"--since={a.year - 1}-12-30",
                            "--no-ext-diff", "--no-textconv", "--numstat", "--date=format:%z", "--pretty=format:%x01%at%x02%ad%x02%s"], capture_output=True, timeout=60)
    except Exception as e:
        return r, str(e)
    out = []
    for b in p.stdout.decode("utf-8", "replace").split("\x01")[1:]:
        h, _, body = b.partition("\n"); at, off, s = h.split("\x02", 2); add = rem = 0
        for l in body.split("\n"):
            y = l.split("\t")
            if len(y) == 3 and y[0].isdigit() and y[1].isdigit() and int(y[0]) + int(y[1]) <= 5000: add += int(y[0]); rem += int(y[1])
        out.append([int(at), off, s[:120], add, rem])
    return r, out


with ThreadPoolExecutor(12) as ex: R = list(ex.map(go, repos))
json.dump(R, open(a.out, "w", encoding="utf-8"), ensure_ascii=False)
for r, o in R:
    if o: print(len(o) if isinstance(o, list) else o, r)
