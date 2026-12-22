#!/usr/bin/env python3
"""第 2 步：scan.json + mapping.json → stats.json（所有数字都从这里来，文案不许自己编数字）。

用法: python3 analyze.py scan.json --mapping mapping.json --out stats.json

mapping.json（可选，先看 scan 的项目列表再写）:
{"projects": {"<项目 id>": {"name": "给人看的名字", "category": "分类"},
              "<项目 id>": {"merge_into": "<另一个 id>"},
              "<项目 id>": {"hide": true}}}
"""
import argparse, json, re, statistics as st
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone

DAY_START = 5 * 60          # 一天从早上 5 点算起：凌晨 2 点还没睡，算前一天
SLOT = 10                   # 活跃时刻的粒度：10 分钟
SESSION_GAP = 60            # 两次动静相隔不到 60 分钟，算同一段工作
WD = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
FIXED = {(1, 1): "元旦", (2, 14): "情人节", (5, 1): "劳动节", (6, 1): "儿童节", (10, 1): "国庆节", (12, 24): "平安夜",
         (12, 25): "圣诞节", (12, 31): "跨年夜"}
LUNAR = {2024: {"春节": (2, 10), "端午节": (6, 10), "中秋节": (9, 17)}, 2025: {"春节": (1, 29), "端午节": (5, 31), "中秋节": (10, 6)},
         2026: {"春节": (2, 17), "端午节": (6, 19), "中秋节": (9, 25)}, 2027: {"春节": (2, 6), "端午节": (6, 9), "中秋节": (9, 15)},
         2028: {"春节": (1, 26), "端午节": (5, 28), "中秋节": (10, 3)}}
KINDS = {
    "代码": "py js ts tsx jsx mjs java go rs c cc cpp h hpp cs swift kt rb php sh ps1 vue svelte html css scss sql ipynb r lua dart",
    "文档": "md txt doc docx pages pdf rtf wps tex epub", "表格与数据": "xls xlsx csv tsv numbers et json yaml yml xml parquet",
    "演示": "ppt pptx key dps", "设计": "psd ai sketch fig xd indd afdesign afphoto svg procreate xmind drawio",
    "图片": "jpg jpeg png gif webp heic tif tiff bmp raw cr2 cr3 nef arw dng", "视频": "mp4 mov avi mkv webm m4v prproj aep drp fcpxml srt",
    "音频": "mp3 wav aac flac m4a ogg aiff logicx als", "三维与硬件": "blend fbx stl step stp dwg dxf skp max c4d 3mf ino v sv vhd vhdl xdc sch pcb schdoc pcbdoc kicad_pcb kicad_sch eprj epro",
}
KIND_OF = {e: k for k, v in KINDS.items() for e in v.split()}
MACHINE = {"json", "xml", "yaml", "yml", "parquet", "tsv", "ogg"}   # 多半由程序写出，不当作“人在工作”的证据
VERSION = re.compile(r"([\s_\-（(\[]*(最终|终稿|终版|定稿|最新|修改|改|final|finally|new|copy|副本|拷贝|备份|draft|初稿|确认)版?[)）\]]*"
                     r"|[\s_\-（(\[]*v(er)?\.?\s*\d+(\.\d+)*[)）\]]*|[\s_\-]*第?[\d一二三四五六七八九十]+[版稿]"
                     r"|[\s_\-]+(19|20)\d{6}|[\s_\-]+\d{4}(?=$))+", re.I)
UNTITLED = re.compile(r"^(未命名|无标题|新建|untitled|new (text )?document|文档\d*$|工作簿\d*$|演示文稿\d*$|截屏|屏幕截图|screenshot)", re.I)


def hm(m):
    m = int(m) % 1440
    return f"{m // 60:02d}:{m % 60:02d}"


def zh(d):
    return f"{d.month}月{d.day}日"


def since5(m):
    return (m - DAY_START) % 1440


def rnd(x, n=1):
    return round(x, n) if x is not None else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scan"); ap.add_argument("--mapping"); ap.add_argument("--out", default="stats.json")
    ap.add_argument("--commit-tz", action="store_true", help="跨时区旅行的人用：提交按各自记录的时区换算，而不是统一按 --tz")
    a = ap.parse_args()
    S = json.load(open(a.scan, encoding="utf-8"))
    M = json.load(open(a.mapping, encoding="utf-8")).get("projects", {}) if a.mapping else {}
    year = S["year"]
    try:
        from scan import resolve_tz
    except ImportError:
        import os, sys
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from scan import resolve_tz
    tz = resolve_tz(S["tz"] if S["tz"] != "local" else None) if re.search(r"[/+\-]|UTC|GMT", S["tz"]) else None
    tz = tz or resolve_tz(S["tz_offset"])
    scanned = datetime.fromisoformat(S["scanned_at"])

    ids = {p["id"]: i for i, p in enumerate(S["projects"])}
    unknown = [k for k in M if k not in ids]
    if unknown:
        raise SystemExit(f"mapping 里有 scan 中不存在的项目 id：{unknown}")
    target = {}
    for i, p in enumerate(S["projects"]):
        k, hop = p["id"], 0
        while M.get(k, {}).get("merge_into") and hop < 9:
            k = M[k]["merge_into"]; hop += 1
            if k not in ids:
                raise SystemExit(f"merge_into 指向了不存在的 id：{k}")
        target[i] = None if M.get(k, {}).get("hide") or M.get(p["id"], {}).get("hide") else ids[k]

    # ---------- 事件 ----------
    def local(ts, off=None):
        if off and off != "+0000" and re.fullmatch(r"[+-]\d{4}", off):
            s = 1 if off[0] == "+" else -1
            return datetime.fromtimestamp(ts, timezone(s * timedelta(hours=int(off[1:3]), minutes=int(off[3:])))).replace(tzinfo=None)
        return datetime.fromtimestamp(ts, tz).replace(tzinfo=None)

    ev = []  # (dt, proj, kind, label)
    for pi, rel, size, m, b, ext, copied in S["files"]:
        t = target[pi]
        if t is None or copied or ext not in KIND_OF or ext in MACHINE:
            continue
        ev.append((local(m), t, "edit", rel))
        if b and abs(m - b) > 60:
            ev.append((local(b), t, "new", rel))
    commits = []
    for pi, ts, off, subj, add, rem in S["commits"]:
        t = target[pi]
        if t is not None:
            d = local(ts, off if a.commit_tz else None)
            if d.year == year:
                commits.append((d, t, subj, add, rem)); ev.append((d, t, "commit", subj))
    ev = [e for e in ev if e[0].year == year]

    per_min = Counter((e[1], e[0].replace(second=0)) for e in ev if e[2] != "commit")
    bulk = {k for k, n in per_min.items() if n >= 15}
    n0 = len(ev)
    ev = [e for e in ev if e[2] == "commit" or (e[1], e[0].replace(second=0)) not in bulk]
    n_bulk = n0 - len(ev)
    # 整点前后 2 秒内、每天同一分钟反复出现的，多半是定时任务
    tot = Counter(e[1] for e in ev)
    rep = defaultdict(set)
    for e in ev:
        rep[(e[1], e[0].hour * 60 + e[0].minute)].add(e[0].date())
    robot = {k for k, ds in rep.items() if len(ds) >= max(8, 6 + 4 * tot[k[0]] / 720)}
    n1 = len(ev)
    ev = [e for e in ev if (e[1], e[0].hour * 60 + e[0].minute) not in robot]
    n_robot = n1 - len(ev)
    ev.sort(key=lambda e: e[0])
    alive = {(e[1], e[3]) for e in ev if e[2] != "commit"}   # 批量解压、定时任务碰过的文件不算“你动过”
    files = [f for f in S["files"] if (target[f[0]], f[1]) in alive]
    if not ev:
        raise SystemExit("这个文件夹今年没有可用的活动痕迹。换一个文件夹，或检查 --year")

    minute = lambda d: d.hour * 60 + d.minute
    y0 = date(year, 1, 1)
    lday = lambda d: max(y0, (d - timedelta(minutes=DAY_START)).date())
    cutoff = min(date(year, 12, 31), scanned.date())

    slots = {}
    for d, p, k, lab in ev:
        slots.setdefault((lday(d), minute(d) // SLOT * SLOT), Counter())[p] += 1
    slot_list = sorted((d, m, c.most_common(1)[0][0]) for (d, m), c in slots.items())
    day_slots = Counter(d for d, _, _ in slot_list)
    days = sorted(day_slots)
    evd = defaultdict(list)
    for e in ev:
        evd[lday(e[0])].append(e)
    span = (cutoff - y0).days + 1

    def pname(i):
        p = S["projects"][i]
        return M.get(p["id"], {}).get("name") or p["name"]

    def moment(d, p, k, lab):
        what = {"commit": f"提交了“{lab}”", "edit": f"改完了 {lab.rsplit('/', 1)[-1]}", "new": f"新建了 {lab.rsplit('/', 1)[-1]}"}[k]
        ld = lday(d)
        return {"date": d.date().isoformat(), "date_zh": zh(d.date()), "weekday": WD[d.weekday()], "time": f"{d:%H:%M}",
                "night_of": zh(ld), "project": pname(p), "kind": k, "what": what, "label": lab.rsplit("/", 1)[-1]}

    # ---------- 总览、月份、连续 ----------
    ses = []
    for ld in days:
        ts = sorted({e[0] for e in evd[ld]})
        s = e = ts[0]
        for t in ts[1:]:
            if (t - e).total_seconds() / 60 <= SESSION_GAP:
                e = t
            else:
                ses.append((ld, s, e)); s = e = t
        ses.append((ld, s, e))
    mins = [(e - s).total_seconds() / 60 for _, s, e in ses]
    months = []
    for m in range(1, 13):
        ds = [d for d in days if d.month == m]
        months.append({"month": m, "name": f"{m}月", "moments": sum(day_slots[d] for d in ds), "active_days": len(ds)})
    live_m = [m for m in months if date(year, m["month"], 1) <= cutoff]

    best = cur = (days[0], days[0])
    for x, y in zip(days, days[1:]):
        cur = (cur[0], y) if (y - x).days == 1 else (y, y)
        if (cur[1] - cur[0]) > (best[1] - best[0]):
            best = cur
    gaps = sorted((((y - x).days - 1, x, y) for x, y in zip(days, days[1:])), reverse=True)
    brk = gaps[0] if gaps and gaps[0][0] > 0 else None
    busiest = max(days, key=lambda d: day_slots[d])

    # ---------- 作息 ----------
    hours = [0] * 24
    grid = [[0] * 24 for _ in range(7)]
    for d, m, _ in slot_list:
        hours[m // 60] += 1; grid[d.weekday()][m // 60] += 1
    N = len(slot_list)
    share = lambda hs: sum(hours[h] for h in hs) / N
    parts = {"dawn_5_8": share(range(5, 8)), "morning_8_12": share(range(8, 12)), "afternoon_12_18": share(range(12, 18)),
             "evening_18_23": share(range(18, 23)), "night_23_5": share([23, 0, 1, 2, 3, 4])}
    peak = max(range(24), key=lambda h: hours[h])
    ends = {d: max(since5(minute(e[0])) for e in evd[d]) for d in days}
    starts = {d: min(since5(minute(e[0])) for e in evd[d]) for d in days}
    late23 = [d for d in days if ends[d] >= since5(23 * 60)]
    late0 = [d for d in days if ends[d] >= since5(0)]
    late2 = [d for d in days if ends[d] >= since5(120)]
    run = bestrun = (late23[0], late23[0]) if late23 else None
    for x, y in zip(late23, late23[1:]):
        run = (run[0], y) if (y - x).days == 1 else (y, y)
        if run[1] - run[0] > bestrun[1] - bestrun[0]:
            bestrun = run
    tail = {d: max(evd[d], key=lambda e: (since5(minute(e[0])), e[2] == "commit")) for d in days}
    top_late = sorted(days, key=lambda d: -ends[d])[:6]
    late_by_m = Counter(d.month for d in late23)
    late_m = max(late_by_m, key=late_by_m.get) if late_by_m else None
    late_proj = Counter(p for d, m, p in slot_list if since5(m) >= since5(23 * 60))

    after = None
    if len(late0) >= 5:
        L = set(late0)
        nxt = [d + timedelta(days=1) for d in late0 if d + timedelta(days=1) <= cutoff]
        base = [d for d in (x + timedelta(days=1) for x in days if x not in L) if d <= cutoff]
        # 只比工作日，免得周末拉偏；当天没动静按 0 算
        f = lambda xs: [day_slots.get(d, 0) for d in xs if d.weekday() < 5]
        A, B = f(nxt), f(base)
        sa = [starts[d] for d in nxt if d in starts and d.weekday() < 5]; sb = [starts[d] for d in base if d in starts and d.weekday() < 5]
        if len(A) >= 5 and len(B) >= 10 and st.mean(B) > 0 and sa and sb:
            after = {"nights": len(A), "next_day_moments": rnd(st.mean(A)), "normal_day_moments": rnd(st.mean(B)),
                     "change": rnd(st.mean(A) / st.mean(B) - 1, 3), "drop": rnd(max(0, 1 - st.mean(A) / st.mean(B)), 3),
                     "next_day_start": hm(st.median(sa) + DAY_START), "normal_start": hm(st.median(sb) + DAY_START),
                     "start_delay_min": round(st.median(sa) - st.median(sb))}

    quarters = []
    for q in range(4):
        ds = [d for d in days if (d.month - 1) // 3 == q]
        if ds:
            n = sum(d in set(late23) for d in ds)
            quarters.append({"name": f"第{'一二三四'[q]}季度", "active_days": len(ds), "late_nights": n, "late_ratio": rnd(n / len(ds), 3),
                             "moments": sum(day_slots[d] for d in ds)})
    weekend = [d for d in days if d.weekday() >= 5]
    n_we = sum((y0 + timedelta(i)).weekday() >= 5 for i in range(span))

    # ---------- 项目 ----------
    pday, pslots, plate = defaultdict(Counter), Counter(), Counter()
    for d, m, p in slot_list:
        pslots[p] += 1
        plate[p] += since5(m) >= since5(23 * 60)
    for e in ev:
        pday[e[1]][lday(e[0])] += 1
    fcount, fnew = Counter(), Counter()
    for pi, rel, size, m, b, ext, _ in files:
        t = target[pi]
        if t is not None:
            fcount[t] += 1
            fnew[t] += bool(b and local(b).year == year)
    docmin, docrev = Counter(), []
    for pi, rel, mn, rv in S["docs"]:
        t = target[pi]
        if t is not None:
            docmin[t] += mn if mn < 6000 else 0
            docrev.append((rv, rel.rsplit("/", 1)[-1], pname(t)))
    projects = []
    for p in sorted(pday, key=lambda p: (-pslots[p], -fcount[p])):
        ds = sorted(pday[p]); src = S["projects"][p]; mp = M.get(src["id"], {})
        gp = max(((y - x).days for x, y in zip(ds, ds[1:])), default=0)
        exts = Counter()
        for i, q in enumerate(S["projects"]):
            if target[i] == p:
                exts.update({k: v for k, v in q["ext"].items()})
        kind = Counter()
        for e, n in exts.items():
            kind[KIND_OF.get(e, "其他")] += n
        idle = (cutoff - ds[-1]).days
        projects.append({
            "id": src["id"], "loose": src["kind"] == "loose", "name": pname(p), "category": mp.get("category") or kind.most_common(1)[0][0], "moments": pslots[p],
            "share": rnd(pslots[p] / N, 3), "active_days": len(ds), "files": fcount[p], "files_new": fnew[p],
            "commits": sum(c[1] == p for c in commits), "lines_added": sum(c[3] for c in commits if c[1] == p),
            "first": ds[0].isoformat(), "first_zh": zh(ds[0]), "last": ds[-1].isoformat(), "last_zh": zh(ds[-1]),
            "span_days": (ds[-1] - ds[0]).days + 1, "longest_gap_days": gp, "idle_days": idle,
            "status": "散落" if src["kind"] == "loose" else "一次性" if len(ds) <= 2 else "停下来了" if idle > 60 else "进行中" if idle <= 21 else "放缓",
            "late_moments": plate[p], "late_share": rnd(plate[p] / pslots[p], 3) if pslots[p] else 0, "doc_edit_minutes": docmin[p],
            "peak_month": Counter(d.month for d in ds).most_common(1)[0][0], "top_ext": [k for k, _ in exts.most_common(4)],
            "days": [(d - y0).days for d in ds]})
    cats = Counter()
    for p in projects:
        cats[p["category"]] += p["moments"]

    # ---------- 专注 ----------
    ppd = {d: len({e[1] for e in evd[d]}) for d in days}
    deep = [m for m in mins if m >= 90]
    wd_avg = []
    for w in range(7):
        poss = sum((y0 + timedelta(i)).weekday() == w for i in range(span))
        wd_avg.append(rnd(sum(day_slots[d] for d in days if d.weekday() == w) / max(1, poss)))
    single = [d for d in days if ppd[d] == 1]; multi = [d for d in days if ppd[d] >= 3]

    # ---------- 文件习惯 ----------
    fam, untitled, dup, loose, kinds = defaultdict(set), [], 0, 0, Counter()
    for pi, rel, size, m, b, ext, _ in files:
        t = target[pi]
        if t is None or rel.startswith("（"):
            continue
        name = rel.rsplit("/", 1)[-1]; stem = name.rsplit(".", 1)[0]
        kinds[KIND_OF.get(ext, "其他")] += 1
        loose += S["projects"][pi]["kind"] == "loose"
        untitled += [name] if UNTITLED.match(stem) else []
        dup += bool(re.search(r"([(（]\d+[)）]|副本|拷贝| copy( \d+)?)$", stem, re.I))
        if KIND_OF.get(ext) not in ("图片", "代码", "音频") and not re.fullmatch(r"[\d\W_]+", stem):
            root = VERSION.sub("", stem).strip(" _-").lower()
            if len(root) >= 2:
                fam[(t, root, ext)].add(name)
    fams = sorted(((len(v), k, sorted(v)) for k, v in fam.items() if len(v) >= 3), key=lambda x: -x[0])

    # ---------- 值得讲的瞬间 ----------
    first, last = ev[0], ev[-1]
    longest_day = max(days, key=lambda d: ends[d] - starts[d])
    hol = []
    for (m, d), n in list(FIXED.items()) + [(v, k) for k, v in LUNAR.get(year, {}).items()] + (
            [((date(year, *LUNAR[year]["春节"]) - timedelta(1)).timetuple()[1:3], "除夕")] if year in LUNAR else []):
        dd = date(year, m, d)
        if dd in day_slots:
            hol.append({"name": n, "date": dd.isoformat(), "date_zh": zh(dd), "moments": day_slots[dd],
                        "from": hm(starts[dd] + DAY_START), "to": hm(ends[dd] + DAY_START), "projects": sorted({pname(e[1]) for e in evd[dd]})[:3]})
    hol.sort(key=lambda h: h["date"])
    comeback = sorted((p for p in projects if p["longest_gap_days"] >= 45), key=lambda p: -p["longest_gap_days"])[:3]
    commit_words = Counter()
    for c in commits:
        for k, pat in {"修复": r"\bfix|修复|修正|bug", "新功能": r"\bfeat|新增|添加|实现", "重构": r"refactor|重构", "撤回": r"revert|回滚|撤回", "临时": r"\bwip\b|临时|tmp|先这样"}.items():
            commit_words[k] += bool(re.search(pat, c[2], re.I))

    n_active = len(days)
    res = {
        "meta": {"year": year, "roots": S["roots"], "tz": S["tz"], "tz_offset": S["tz_offset"], "scanned_at": S["scanned_at"], "cutoff": cutoff.isoformat(),
                 "cutoff_zh": zh(cutoff), "year_complete": cutoff == date(year, 12, 31), "days_so_far": span},
        "overview": {"moments": N, "active_days": n_active, "active_ratio": rnd(n_active / span, 3), "idle_days": span - n_active,
                     "files_touched": sum(fcount.values()), "files_new": sum(fnew.values()), "projects": sum(not p["loose"] for p in projects),
                     "commits": len(commits), "lines_added": sum(c[3] for c in commits), "lines_removed": sum(c[4] for c in commits),
                     "sessions": len(ses), "visible_hours": round(sum(m + SLOT for m in mins) / 60)},
        "months": months, "busiest_month": max(live_m, key=lambda m: m["moments"]), "quietest_month": min(live_m, key=lambda m: m["moments"]),
        "quarters": quarters,
        "streak": {"days": (best[1] - best[0]).days + 1, "from_day": (best[0] - y0).days, "to_day": (best[1] - y0).days, "from_zh": zh(best[0]), "to_zh": zh(best[1])},
        "break": {"days": brk[0], "from_zh": zh(brk[1] + timedelta(1)), "to_zh": zh(brk[2] - timedelta(1))} if brk else None,
        "busiest_day": {"date": busiest.isoformat(), "date_zh": zh(busiest), "weekday": WD[busiest.weekday()], "moments": day_slots[busiest],
                        "from": hm(starts[busiest] + DAY_START), "to": hm(ends[busiest] + DAY_START), "projects": sorted({pname(e[1]) for e in evd[busiest]})},
        "longest_day": {"date_zh": zh(longest_day), "weekday": WD[longest_day.weekday()], "from": hm(starts[longest_day] + DAY_START),
                        "to": hm(ends[longest_day] + DAY_START), "span_hours": rnd((ends[longest_day] - starts[longest_day]) / 60)},
        "hours": hours, "heatmap": grid, "peak_hour": {"hour": peak, "label": f"{peak} 点到 {peak + 1} 点", "share": rnd(hours[peak] / N, 3)},
        "dayparts": {k: rnd(v, 3) for k, v in parts.items()}, "top_daypart": max(parts, key=parts.get),
        "rhythm": {"typical_start": hm(st.median(starts.values()) + DAY_START), "typical_end": hm(st.median(ends.values()) + DAY_START)},
        "late": {"after_23": len(late23), "after_0": len(late0), "after_2": len(late2), "ratio": rnd(len(late23) / n_active, 3),
                 "worst_month": f"{late_m}月" if late_m else None, "worst_month_nights": late_by_m[late_m] if late_m else 0,
                 "run_days": (bestrun[1] - bestrun[0]).days + 1 if bestrun else 0,
                 "run_from_zh": zh(bestrun[0]) if bestrun else None, "run_to_zh": zh(bestrun[1]) if bestrun else None,
                 "top_project": pname(late_proj.most_common(1)[0][0]) if late_proj else None,
                 "top_project_share": rnd(late_proj.most_common(1)[0][1] / sum(late_proj.values()), 3) if late_proj else None},
        "latest": moment(*tail[top_late[0]]), "latest_candidates": [moment(*tail[d]) for d in top_late],
        "after_late_night": after,
        "weekend": {"active_days": len(weekend), "total": n_we, "ratio": rnd(len(weekend) / max(1, n_we), 3)},
        "weekday_avg": {WD[i]: v for i, v in enumerate(wd_avg)}, "best_weekday": WD[max(range(7), key=lambda i: wd_avg[i])],
        "focus": {"reliable": N / n_active >= 8, "median_session_min": round(st.median([m for m in mins if m > 0] or [0])), "deep_sessions": len(deep), "deep_per_week": rnd(len(deep) / (span / 7)),
                  "longest_session_min": round(max(mins)), "projects_per_day": rnd(st.mean(ppd.values()), 2), "single_project_days": len(single),
                  "multi_project_days": len(multi), "multi_ratio": rnd(len(multi) / n_active, 3)},
        "concentration": {"top1_share": projects[0]["share"], "top3_share": rnd(sum(p["share"] for p in projects[:3]), 3)},
        "projects": projects, "categories": [{"name": k, "moments": v, "share": rnd(v / N, 3)} for k, v in cats.most_common()],
        "project_status": dict(Counter(p["status"] for p in projects)),
        "files": {"kinds": dict(kinds.most_common()), "version_families": len(fams), "version_files": sum(f[0] for f in fams),
                  "top_family": {"count": fams[0][0], "project": pname(fams[0][1][0]), "samples": fams[0][2][:8]} if fams else None,
                  "untitled": len(untitled), "duplicates": dup, "loose": loose,
                  "most_revised_doc": {"revision": max(docrev)[0], "name": max(docrev)[1], "project": max(docrev)[2]} if docrev else None},
        "commit_words": dict(commit_words), "first": moment(*first), "last": moment(*last), "holidays": hol,
        "comebacks": [{"name": p["name"], "gap_days": p["longest_gap_days"]} for p in comeback],
    }

    # ---------- 改进信号：达到阈值才亮，证据用 stats 路径标明 ----------
    sig = []
    def add(key, sev, why, paths):
        sig.append({"key": key, "severity": rnd(sev, 2), "why": why, "evidence": paths})
    L, F, fl = res["late"], res["focus"], res["files"]
    if L["ratio"] >= .2:
        add("late_nights", L["ratio"] * 1.6, f"{n_active} 个活跃日里有 {L['after_23']} 天在 23 点后还有动静", ["late.after_23", "late.ratio", "late.worst_month"])
    if after and after["change"] <= -.12:
        add("late_costs_next_day", -after["change"] * 2.5, f"过零点之后的下一个工作日，活跃时刻少 {after['drop']:.0%}", ["after_late_night.drop", "after_late_night.nights", "after_late_night.next_day_start"])
    if after and after["change"] >= .1:
        add("late_in_crunch", .3, "过零点后的第二天反而更忙：熬夜集中在赶工期，而不是换来了休息", ["after_late_night.change"])
    if F["multi_ratio"] >= .25:
        add("fragmented", F["multi_ratio"] * 1.4, f"{F['multi_project_days']} 天同时碰了 3 个以上项目", ["focus.multi_project_days", "focus.multi_ratio", "focus.projects_per_day"])
    if F["reliable"] and F["deep_per_week"] < 2 and n_active >= 60:
        add("few_deep_sessions", .45, f"连续 90 分钟以上的时段每周只有 {F['deep_per_week']} 段", ["focus.deep_per_week", "focus.median_session_min", "peak_hour.label"])
    stalled = [p for p in projects if p["status"] == "停下来了" and p["active_days"] >= 5]
    if len(stalled) >= 2:
        add("stalled_projects", min(.9, .2 + .12 * len(stalled)), f"{len(stalled)} 个投入过 5 天以上的项目已停 60 天以上", ["stalled.count", "stalled.names"])
    res["stalled"] = {"count": len(stalled), "names": "、".join(p["name"] for p in stalled[:4]), "active_days": sum(p["active_days"] for p in stalled)}
    if fams and (fams[0][0] >= 4 or len(fams) >= 4):
        add("version_sprawl", min(.8, .2 + .03 * res["files"]["version_files"]), f"{len(fams)} 组文件靠改名存版本", ["files.version_families", "files.version_files", "files.top_family.count"])
    if fl["loose"] >= 30:
        add("loose_files", min(.6, fl["loose"] / 250), f"{fl['loose']} 个文件没有归进任何项目", ["files.loose", "files.untitled", "files.duplicates"])
    if res["weekend"]["ratio"] >= .45:
        add("weekends", res["weekend"]["ratio"], f"{n_we} 个周末日里有 {len(weekend)} 天在工作", ["weekend.active_days", "weekend.total", "weekend.ratio"])
    if res["streak"]["days"] >= 14:
        add("no_rest", min(.8, res["streak"]["days"] / 40), f"最长连续 {res['streak']['days']} 天没有停", ["streak.days", "streak.from_zh", "streak.to_zh"])
    mv = [m["moments"] for m in live_m]
    if len(mv) >= 6 and st.mean(mv) and st.pstdev(mv) / st.mean(mv) >= .6:
        add("feast_or_famine", min(.7, st.pstdev(mv) / st.mean(mv) / 1.6), "月与月之间忙闲差距很大", ["busiest_month.moments", "quietest_month.moments"])
    good = []
    if len(quarters) >= 3 and quarters[0]["active_days"] >= 10 and quarters[-1]["active_days"] >= 10 and quarters[-1]["late_ratio"] < quarters[0]["late_ratio"] - .08:
        good.append({"key": "late_improving", "why": "深夜占比在下降", "evidence": ["quarters.0.late_ratio", f"quarters.{len(quarters) - 1}.late_ratio"]})
    if L["ratio"] < .1: good.append({"key": "sleeps_well", "why": "很少熬夜", "evidence": ["late.ratio"]})
    if F["deep_per_week"] >= 4: good.append({"key": "deep_worker", "why": "长时间专注很稳定", "evidence": ["focus.deep_per_week"]})
    if res["concentration"]["top1_share"] >= .4: good.append({"key": "one_big_thing", "why": "把最多的时间给了一件事", "evidence": ["concentration.top1_share"]})
    if comeback: good.append({"key": "came_back", "why": "停了很久的项目又捡了起来", "evidence": ["comebacks.0.name", "comebacks.0.gap_days"]})
    res["signals"], res["strengths"] = sorted(sig, key=lambda s: -s["severity"]), good

    res["quality"] = {
        "events_used": len(ev), "excluded_bulk": n_bulk, "excluded_scheduled": n_robot, "excluded_copied": S["stats"].get("copied_files", 0), "from_commits": sum(e[2] == "commit" for e in ev),
        "from_files": sum(e[2] != "commit" for e in ev), "level": "充足" if n_active >= 100 and N >= 500 else "一般" if n_active >= 30 else "偏少",
        "warnings": S["warnings"] + ([] if N / n_active >= 8 else ["痕迹较稀疏，focus 里的时段长度不可靠（focus.reliable=false），不要拿来下结论"]) + ([f"{sum(L_ is None for L_ in target.values())} 个项目按要求隐藏"] if None in target.values() else []),
        "caveat": "每个文件只留下最后一次修改时间，反复改的文件只算最后那次，所以活跃天数和时长都是下限。"}
    top = [p["id"] for p in projects]
    order = {ids[i]: k for k, i in enumerate(top)}
    res["points"] = [[(d - y0).days, m, order[p]] for d, m, p in slot_list]
    json.dump(res, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    brief = {k: v for k, v in res.items() if k not in ("points", "heatmap", "hours", "months")}
    brief["projects"] = [{k: v for k, v in p.items() if k != "days"} for p in projects[:14]]
    print(json.dumps(brief, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
