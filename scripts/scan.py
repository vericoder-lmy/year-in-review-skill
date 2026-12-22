#!/usr/bin/env python3
"""第 1 步：只读扫描指定文件夹，产出 scan.json。只用标准库，不联网，不修改被扫描的文件夹。

用法:
  python3 scan.py <文件夹> [<文件夹2> ...] --year 2026 --tz Asia/Shanghai --out scan.json
  python3 scan.py --listing listing.json --root-name 工作 --year 2026 --tz Asia/Shanghai --out scan.json

默认读取的内容：文件名、大小、修改/创建时间、你自己的 git 提交记录、
README 第一个标题和 package.json 的名称/简介、Office 文档自带的“编辑时长/修订次数”。
加 --no-peek 则后两项不读，只看文件名和时间。
"""
import argparse, json, os, re, subprocess, sys, time, zipfile
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

SKIP_DIRS = {
    "node_modules", "bower_components", "__pycache__", "venv", "env", "site-packages", "dist", "build", "out",
    "target", "vendor", "pods", "deriveddata", "coverage", "library", "appdata", "application data",
    "$recycle.bin", "system volume information", "windows", "program files", "program files (x86)",
    "_to_delete", "_年度总结", "bin", "obj", "cache", "caches", "temp", "tmp", "logs", "managed_components", "profiles", "user data", "miniconda3", "anaconda3", "__macosx", "found.000",
}
SKIP_BUNDLES = (".app", ".photoslibrary", ".framework", ".bundle", ".lrdata", ".fcpcache", ".musiclibrary")
SKIP_FILES = {"thumbs.db", "desktop.ini", "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock",
              "cargo.lock", "composer.lock", "icon\r", "uv.lock"}
# 这些多半由程序自动写入，不能当作“人在工作”的证据
AUTO_EXT = {"log", "tmp", "temp", "cache", "db", "sqlite", "sqlite3", "db-wal", "db-shm", "lock", "pid", "bak",
            "crdownload", "part", "download", "swp", "pyc", "class", "o", "tsbuildinfo", "map", "journal"}
SECRETISH = re.compile(r"(^\.env)|(\.(pem|key|p12|pfx|kdbx|ovpn)$)|(^id_(rsa|ed25519|ecdsa))|password|passwd|credential|密码|助记词", re.I)
MARKERS = {".git", "package.json", "pyproject.toml", "requirements.txt", "cargo.toml", "go.mod", "pom.xml",
           "build.gradle", "cmakelists.txt", "makefile", "composer.json", "gemfile", "pubspec.yaml", "skill.md"}
MARKER_EXT = {"xcodeproj", "xcworkspace", "sln", "uproject", "prproj", "aep", "drp", "fcpbundle", "blend", "psd1"}
CONTAINER = re.compile(
    r"^(\d{4}\s*年?|\d{1,2}\s*月|projects?|repos?|code|coding|dev|develop(er|ment)?|src|github|gitlab|workspaces?|"
    r"work|works|documents?|desktop|personal|clients?|archive[sd]?|project files|"
    r"项目|工作|代码|开发|作品|客户|文档|桌面|个人|归档|资料|我的项目|学习|课程)$", re.I)
OFFICE = {"docx", "xlsx", "pptx", "docm", "xlsm", "pptm"}


def resolve_tz(name):
    if not name:
        return None
    m = re.fullmatch(r"(?:UTC|GMT)?([+-])(\d{1,2})(?::?(\d{2}))?", name.strip(), re.I)
    if m:
        d = timedelta(hours=int(m[2]), minutes=int(m[3] or 0))
        return timezone(d if m[1] == "+" else -d)
    if name.upper() in ("UTC", "GMT"):
        return timezone.utc
    from zoneinfo import ZoneInfo
    try:
        return ZoneInfo(name)
    except Exception:
        sys.exit(f"不认识的时区：{name}。可以写 Asia/Shanghai，也可以写 +08:00")


def ext_of(name):
    return name.rsplit(".", 1)[1].lower() if "." in name[1:] else ""


class Projects:
    def __init__(self):
        self.items, self.index = [], {}

    def get(self, key, name, path, kind):
        if key not in self.index:
            self.index[key] = len(self.items)
            self.items.append({"id": key, "name": name, "path": path, "kind": kind, "files_total": 0,
                               "bytes_total": 0, "ext": Counter(), "samples": []})
        return self.index[key]


def has_marker(names):
    low = {n.lower() for n in names}
    return bool(low & MARKERS) or any(ext_of(n) in MARKER_EXT for n in low)


class Ent:
    """目录项；和 os.DirEntry 用法一致，但信息已经读好，可以存盘续扫。"""
    __slots__ = ("name", "path", "d", "size", "mtime", "btime", "cloud")

    def __init__(self, parent, row):
        self.name, self.d, self.size, self.mtime, self.btime, self.cloud = row
        self.path = os.path.join(parent, self.name)


CACHE = {}
OFFLINE = False   # True：只用 --cache 里的清单，不碰硬盘（在另一台机器上算）


def read_dir(path):
    rows = []
    if OFFLINE:
        return path, None
    try:
        with os.scandir(path) as it:
            for e in it:
                try:
                    if e.is_symlink():
                        continue
                    if e.is_dir():
                        rows.append([e.name, 1, 0, 0, None, 0])
                    elif e.is_file():
                        low = e.name.lower()
                        if e.name.startswith((".", "~$")) or ext_of(low) in AUTO_EXT:
                            continue
                        st = e.stat()
                        bt = getattr(st, "st_birthtime", None) or (st.st_ctime if os.name == "nt" else None)
                        rows.append([e.name, 0, st.st_size, st.st_mtime, bt, int(st.st_size > 0 and getattr(st, "st_blocks", 1) == 0)])
                except OSError:
                    continue
    except OSError:
        return path, None
    return path, rows


def listdir(path):
    rows = CACHE.get(path, 0)
    if rows == 0:
        rows = CACHE[path] = read_dir(path)[1]
    return None if rows is None else [Ent(path, x) for x in rows]


def crawl(roots, exclude, cache_file, budget, threads):
    """多线程走完目录树，边走边存盘。到时间就停，再跑一次会接着走。返回是否走完。"""
    from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
    if cache_file and os.path.exists(cache_file):
        with open(cache_file, encoding="utf-8") as f:
            for line in f:
                try:
                    k, v = json.loads(line)
                    CACHE[k] = v
                except ValueError:
                    pass
    todo, stack = [], list(roots)
    subs = lambda p, rows: [os.path.join(p, x[0]) for x in rows or [] if x[1] and keep_dir(x[0]) and x[0].lower() not in exclude]
    while stack:
        p = stack.pop()
        if p in CACHE:
            stack.extend(subs(p, CACHE[p]))
        else:
            todo.append(p)
    t0, out = time.time(), open(cache_file, "a", encoding="utf-8") if cache_file else None
    with ThreadPoolExecutor(threads) as ex:
        run = set()
        while todo or run:
            late = budget and time.time() - t0 > budget
            while todo and len(run) < threads * 3 and not late:
                run.add(ex.submit(read_dir, todo.pop()))
            if not run:
                break
            done, run = wait(run, return_when=FIRST_COMPLETED)
            for f in done:
                p, rows = f.result()
                CACHE[p] = rows
                if out:
                    out.write(json.dumps([p, rows], ensure_ascii=False) + "\n")
                todo.extend(subs(p, rows))
    if out:
        out.close()
    return len(todo)


def keep_dir(name):
    low = name.lower()
    return not (name.startswith(".") or low in SKIP_DIRS or low.endswith(SKIP_BUNDLES) or low.endswith((".egg-info", "-env")))


def birthtimes(paths):
    """macOS/Windows 直接有；Linux 用 stat -c %W 批量补。拿不到就算了。"""
    out = {}
    for i in range(0, len(paths), 400):
        chunk = paths[i:i + 400]
        try:
            r = subprocess.run(["stat", "-c", "%W", "--", *chunk], capture_output=True, text=True, timeout=60)
            lines = r.stdout.split("\n")[:-1]
            if len(lines) == len(chunk):
                out.update({p: int(v) for p, v in zip(chunk, lines) if v.isdigit() and int(v) > 0})
        except Exception:
            return out
    return out


def git(repo, *args, timeout=25):
    cmd = ["git", "-c", "safe.directory=*", "-c", "core.fsmonitor=false", "-c", "core.quotepath=false",
           "-C", repo, "--no-pager", *args]
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", LC_ALL="C.UTF-8")
    r = subprocess.run(cmd, capture_output=True, timeout=timeout, env=env)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""


def read_commits(repo, year, authors):
    """只取用户本人的提交。返回 (commits, note)。"""
    me = {a.lower() for a in authors}
    if not me:
        me = {x.strip().lower() for x in (git(repo, "config", "user.email"), git(repo, "config", "user.name")) if x.strip()}
    # 已知是谁时让 git 先筛人，克隆来的大仓库就不会拖慢扫描
    esc = lambda m: "".join("\\" + c if c in ".[]*^$\\" else c for c in m)
    who = ["--author=" + esc(m) for m in sorted(me)] + (["-i"] if me else [])
    raw = git(repo, "log", "--branches", "HEAD", "--no-merges", *who, f"--since={year - 1}-12-30", f"--until={year + 1}-01-03",
              "--date=format:%z", "--no-ext-diff", "--no-textconv", "--numstat",
              "--pretty=format:%x01%at%x02%ad%x02%ae%x02%an%x02%s")
    rows, seen, others = [], set(), Counter()
    for block in raw.split("\x01")[1:]:
        head, _, body = block.partition("\n")
        parts = head.split("\x02")
        if len(parts) < 5:
            continue
        at, off, email, name, subj = int(parts[0]), parts[1], parts[2], parts[3], parts[4]
        add = rem = 0
        for line in body.split("\n"):
            f = line.split("\t")
            if len(f) == 3 and f[0].isdigit() and f[1].isdigit():
                if f[2].rsplit("/", 1)[-1].lower() in SKIP_FILES or int(f[0]) + int(f[1]) > 5000:
                    continue  # 锁文件、整包导入的大文件不算你写的行
                add += int(f[0]); rem += int(f[1])
        if (at, subj) in seen:
            continue
        seen.add((at, subj))
        rows.append((at, off, email, name, subj[:120], add, rem))
    everyone = Counter((r[2], r[3]) for r in rows)
    if not me and len(everyone) == 1:
        me = {rows[0][2].lower()}
    mine = [r for r in rows if r[2].lower() in me or r[3].lower() in me]
    for (e, n), c in everyone.items():
        if e.lower() not in me and n.lower() not in me:
            others[f"{n} <{e}>"] += c
    return mine, others


def office_meta(path):
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            app = z.read("docProps/app.xml").decode("utf-8", "replace") if "docProps/app.xml" in names else ""
            core = z.read("docProps/core.xml").decode("utf-8", "replace") if "docProps/core.xml" in names else ""
    except Exception:
        return None
    g = lambda s, t: (re.search(rf"<{t}[^>]*>([^<]*)</{t}>", s) or [None, ""])[1]
    mins, rev = g(app, "TotalTime"), g(core, "cp:revision")
    return {"minutes": int(mins) if mins.isdigit() else 0, "revision": int(rev) if rev.isdigit() else 0}


def peek(path, names):
    low = {n.lower(): n for n in names}
    title = desc = ""
    for cand in ("readme.md", "readme.zh.md", "readme.txt", "readme"):
        if cand in low:
            try:
                with open(os.path.join(path, low[cand]), encoding="utf-8", errors="replace") as f:
                    for line in f.read(3000).splitlines():
                        s = re.sub(r"<[^>]+>|[#*_`>]|!?\[[^\]]*\]\([^)]*\)", "", line).strip()
                        if s and not title:
                            title = s[:80]
                        elif s:
                            desc = s[:160]
                            break
            except OSError:
                pass
            break
    if "package.json" in low:
        try:
            with open(os.path.join(path, low["package.json"]), encoding="utf-8") as f:
                j = json.load(f)
            title = title or str(j.get("name", ""))[:80]
            desc = str(j.get("description") or desc)[:160]
        except Exception:
            pass
    return title, desc


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folders", nargs="*")
    ap.add_argument("--year", type=int, default=datetime.now().year)
    ap.add_argument("--tz", help="用户所在时区，如 Asia/Shanghai 或 +08:00。熬夜统计全靠它，务必传对")
    ap.add_argument("--out", default="scan.json")
    ap.add_argument("--author", action="append", default=[], help="用户的 git 邮箱或名字，可多次传")
    ap.add_argument("--container", action="append", default=[], help="强制当作“项目的上级目录”的文件夹名，可多次传")
    ap.add_argument("--exclude", action="append", default=[], help="跳过的文件夹名，可多次传")
    ap.add_argument("--no-peek", action="store_true", help="完全不打开文件，只看文件名和时间")
    ap.add_argument("--max-files", type=int, default=400000)
    ap.add_argument("--cache", help="目录缓存文件。配合 --budget 分几次扫完大硬盘")
    ap.add_argument("--budget", type=int, default=0, help="本次最多走多少秒；没走完时退出码为 3，用同样的命令再跑一次即可续扫")
    ap.add_argument("--offline", action="store_true", help="只用 --cache 清单计算，配合 gitdump.py 的结果，适合电脑端很慢的时候")
    ap.add_argument("--git-dump", help="gitdump.py 导出的提交记录")
    ap.add_argument("--threads", type=int, default=24)
    ap.add_argument("--listing", help="没有命令行权限时：device_list_dir 结果拼成的 JSON 数组 [{name,size,mtimeMs,type}]")
    ap.add_argument("--root-name", default="文件夹")
    a = ap.parse_args()
    if not a.folders and not a.listing:
        ap.error("请给出要扫描的文件夹")

    tz = resolve_tz(a.tz) or datetime.now().astimezone().tzinfo
    lo = datetime(a.year, 1, 1, tzinfo=tz).timestamp()
    hi = datetime(a.year + 1, 1, 1, tzinfo=tz).timestamp()
    now = time.time()
    extra_c = {c.lower() for c in a.container}
    exclude = {x.lower() for x in a.exclude}

    P, files, repos, warnings, stats = Projects(), [], [], [], Counter()
    global OFFLINE
    OFFLINE = a.offline
    dump = {k: v for k, v in json.load(open(a.git_dump, encoding="utf-8")) if isinstance(v, list)} if a.git_dump else {}
    if a.folders:
        left = crawl([os.path.abspath(os.path.expanduser(f)) for f in a.folders], exclude, a.cache, a.budget, a.threads)
        if left:
            print(f"还没扫完：已读 {len(CACHE)} 个文件夹，至少还有 {left} 个。用同样的命令再跑一次。")
            sys.exit(3)

    def add_file(pi, rel, name, size, mtime, btime, full, cloud):
        low, ext = name.lower(), ext_of(name)
        if name.startswith((".", "~$")) or low in SKIP_FILES or ext in AUTO_EXT:
            stats["ignored_files"] += 1
            return
        p = P.items[pi]
        p["files_total"] += 1; p["bytes_total"] += size; p["ext"][ext or "无后缀"] += 1
        stats["files_seen"] += 1
        in_m, in_b = lo <= mtime < hi and mtime <= now + 86400, bool(btime) and lo <= btime < hi
        if in_m or in_b:
            shown = "（已隐藏）" if SECRETISH.search(name) else rel
            files.append([pi, shown, size, round(mtime), round(btime) if btime else None, ext, full, cloud, int(abs(mtime - round(mtime)) < 1e-6)])

    if a.listing:
        entries = json.load(open(a.listing, encoding="utf-8"))
        entries = entries.get("entries", entries) if isinstance(entries, dict) else entries
        kids = defaultdict(set)
        for e in entries:
            parts = e["name"].replace("\\", "/").strip("/").split("/")
            for i, x in enumerate(parts):
                kids["/".join(parts[:i])].add(x)
        for e in entries:
            if e.get("type") != "file" or not e.get("mtimeMs"):
                continue
            parts = e["name"].replace("\\", "/").strip("/").split("/")
            if any(not keep_dir(d) or d.lower() in exclude for d in parts[:-1]):
                continue
            i = 1
            while i < len(parts) - 1 and not has_marker(kids["/".join(parts[:i])]) and (
                    CONTAINER.match(parts[i - 1]) or parts[i - 1].lower() in extra_c):
                i += 1
            key = "/".join(parts[:i]) if len(parts) > 1 else "(散落文件)"
            pi = P.get(key, parts[i - 1] if len(parts) > 1 else f"{a.root_name}里的散落文件", key,
                       "folder" if len(parts) > 1 else "loose")
            add_file(pi, "/".join(parts), parts[-1], e.get("size", 0), e["mtimeMs"] / 1000, None, None, True)
        warnings.append("用的是目录清单模式：没有创建时间、没有 git 记录，超过 5 层的内容可能看不到")
        roots = [a.root_name]
    else:
        roots = []
        for folder in a.folders:
            root = os.path.abspath(os.path.expanduser(folder))
            if not OFFLINE and not os.path.isdir(root):
                sys.exit(f"找不到文件夹：{root}")
            rname = os.path.basename(root.rstrip(os.sep)) or root
            roots.append(rname)
            pre = f"{rname}/" if len(a.folders) > 1 else ""
            stack = [(root, "", None)]
            while stack:
                path, rel, owner = stack.pop()
                ents = listdir(path)
                if ents is None:
                    stats["unreadable_dirs"] += 1
                    continue
                names = [e.name for e in ents]
                dirs = [e for e in ents if e.d and keep_dir(e.name) and e.name.lower() not in exclude]
                base = os.path.basename(path)
                if owner is None:
                    marked = has_marker(names)
                    is_root = rel == ""
                    container = is_root and not marked
                    if not is_root and not marked:
                        container = bool(dirs) and (bool(CONTAINER.match(base)) or base.lower() in extra_c)
                        if not container and len(dirs) >= 2:
                            hit = 0
                            for d in dirs[:60]:
                                sub = listdir(d.path)
                                hit += bool(sub and has_marker([x.name for x in sub]))
                                if hit >= 2:
                                    container = True
                                    break
                    if not container:
                        owner = P.get(pre + (rel or rname), base, pre + (rel or rname), "code" if marked else "folder")
                        if not a.no_peek:
                            t, d = peek(path, names)
                            P.items[owner]["title_hint"], P.items[owner]["desc_hint"] = t, d
                if ".git" in names:
                    repos.append((path, rel, owner))
                here = owner
                for e in ents:
                    if e.d:
                        continue
                    if here is None:
                        k = pre + (rel or "") + "(散落文件)"
                        here = P.get(k, f"{base}里的散落文件", pre + rel, "loose")
                    add_file(here, pre + (rel + "/" if rel else "") + e.name, e.name, e.size, e.mtime, e.btime, e.path, bool(e.cloud))
                if stats["files_seen"] > a.max_files:
                    warnings.append(f"文件超过 {a.max_files} 个，后面的没有扫描，建议缩小范围")
                    break
                for d in dirs:
                    stack.append((d.path, (rel + "/" if rel else "") + d.name, owner))

        need = [f[6] for f in files if f[4] is None]
        if need and not OFFLINE and os.name == "posix" and sys.platform != "darwin":
            bt = birthtimes(need)
            for f in files:
                f[4] = f[4] or bt.get(f[6])

    # 创建时间晚于修改时间 = 文件是拷贝/下载/解压来的，创建时间说明不了什么时候动笔
    for f in files:
        if f[4] and f[4] > f[3] + 120:
            f[4] = None

    commits, others, offsets, seen_c = [], Counter(), Counter(), set()
    for path, rel, owner in repos:
        if OFFLINE or path in dump:
            for at, off, subj, add, rem in dump.get(path, []):
                if (at, subj) not in seen_c and lo - 86400 <= at < hi + 86400:
                    seen_c.add((at, subj)); offsets[off] += 1
                    commits.append([owner, at, off, subj, add, rem])
            continue
        try:
            mine, oth = read_commits(path, a.year, a.author)
        except Exception as e:
            warnings.append(f"读不到 git 记录：{rel or '根目录'}（{type(e).__name__}）")
            continue
        others.update(oth)
        for at, off, _, _, subj, add, rem in mine:
            if lo - 86400 <= at < hi + 86400 and (at, subj) not in seen_c:  # 仓库被整份复制过时，同一次提交只算一次
                seen_c.add((at, subj))
                commits.append([owner, at, off, subj, add, rem])
                offsets[off] += 1
    if not commits and others:
        pass
    if repos and not commits and not a.listing:
        warnings.append("找到了 git 仓库，但没有匹配到你本人的提交。可能需要用 --author 指定你的邮箱（git log 里能看到）")

    docs = []
    if not a.no_peek and not OFFLINE:
        for f in files:
            if f[5] in OFFICE and f[6] and not f[7] and f[2] < 150e6 and lo <= f[3] < hi:
                m = office_meta(f[6])
                if m and (m["minutes"] or m["revision"]):
                    docs.append([f[0], f[1], m["minutes"], m["revision"]])

    tzname = a.tz or str(tz)
    now_off = datetime.now(tz).strftime("%z")
    if not a.tz:
        warnings.append(f"没有传 --tz，用了这台机器的时区 {tzname}（{now_off}）。请和用户确认，否则熬夜统计可能整体错位")
    if offsets:
        top = offsets.most_common(1)[0][0]
        if top != now_off and top != "+0000":
            warnings.append(f"时区不一致：git 提交里最常见的是 {top}，当前用的是 {now_off}。请向用户确认所在时区")

    # 本机写出的文件时间带小数秒；整秒的多半是解压、克隆、拷贝来的，时间不代表用户在电脑前（还可能差一个时区）
    whole = sum(f[8] for f in files)
    if not files or whole > .7 * len(files):
        for f in files:
            f[8] = 0
    stats["copied_files"] = sum(f[8] for f in files)

    used = {f[0] for f in files} | {c[0] for c in commits}
    recent = defaultdict(list)
    for f in sorted(files, key=lambda x: -x[3]):
        if len(recent[f[0]]) < 12 and "已隐藏" not in f[1]:
            recent[f[0]].append(f[1])
    projects = []
    for i, p in enumerate(P.items):
        p["ext"] = dict(p["ext"].most_common(8))
        p["samples"], p["in_year"] = recent[i], i in used
        projects.append(p)

    out = {"version": 1, "roots": roots, "year": a.year, "tz": tzname, "tz_offset": now_off,
           "scanned_at": datetime.now(tz).isoformat(timespec="seconds"), "peek": not a.no_peek, "projects": projects,
           "files": [f[:6] + [f[8]] for f in files], "docs": docs, "commits": commits, "stats": dict(stats),
           "repos": len(repos), "other_authors": dict(others.most_common(8)), "warnings": warnings}
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)

    print(f"扫描完成 → {a.out}")
    print(f"看过 {stats['files_seen']} 个文件，{a.year} 年动过 {len(files)} 个；git 仓库 {len(repos)} 个，你的提交 {len(commits)} 次")
    print(f"时区 {tzname} ({now_off})")
    for w in warnings:
        print("⚠", w)
    if others:
        print("其他提交者：", dict(others.most_common(5)))
    print("\n自动识别的项目（今年有动静的）：")
    n = Counter(f[0] for f in files); c = Counter(x[0] for x in commits)
    for i in sorted(used, key=lambda k: -(n[k] + 3 * c[k]))[:60]:
        p = projects[i]
        print(json.dumps({"id": p["id"], "kind": p["kind"], "files": n[i], "commits": c[i], "ext": list(p["ext"])[:5],
                          "hint": " / ".join(x for x in (p.get("title_hint"), p.get("desc_hint")) if x)[:120],
                          "samples": p["samples"][:4]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
