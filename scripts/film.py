#!/usr/bin/env python3
"""把 stats.json + video.json 做成竖屏 MP4（1080×1920，60 帧，自带配乐）。

  python3 film.py build  stats.json video.json --media 素材目录 --work film   # 检查文案、算时间线
  python3 film.py music  --work film                                          # 按时间线合成配乐
  python3 film.py shots  --work film 3.2 10 25.5 ...                          # 抽几帧看效果（不填时间就每幕一帧）
  python3 film.py render --work film --out 年度总结.mp4                         # 正式出片

需要：playwright + chromium、ffmpeg、numpy、scipy、pillow；中文字体用系统里的思源宋体/黑体。
"""
import argparse, base64, functools, http.server, json, os, re, shutil, subprocess, sys, threading, time
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__)); ASSETS = os.path.join(HERE, "..", "assets", "video")
PH = re.compile(r"\{([\w.]+)(?:\|(\w+))?\}")
FMT = {None: str, "n": lambda v: f"{round(v):,}", "pct": lambda v: f"{v * 100:.0f}%", "f1": lambda v: f"{v:.1f}"}


def build(a):
    stats, film = json.load(open(a.stats, encoding="utf-8")), json.load(open(a.film, encoding="utf-8"))
    stats["facts"] = film.get("facts", {})
    errors, typed = [], []

    def get(p):
        v = stats
        for k in p.split("."):
            v = v[int(k)] if isinstance(v, list) else v[k]
        return v

    def walk(v, w=""):
        if isinstance(v, dict):
            return {k: walk(z, f"{w}.{k}") for k, z in v.items()}
        if isinstance(v, list):
            return [walk(z, f"{w}[{i}]") for i, z in enumerate(v)]
        if not isinstance(v, str):
            return v
        m = PH.fullmatch(v)
        try:
            if m and not m[2]:
                return get(m[1])                       # 整个字段就是一个占位符：保留数值类型
            if re.search(r"\d", PH.sub("", v)) and not re.search(r"\.(src|label|type|ground|strike|ticker|names|imgs|target|now|action|bg|name)(\[|$)", w):
                typed.append(f"{w}: {v[:60]}")
            return PH.sub(lambda m: FMT[m[2]](get(m[1])), v)
        except Exception as e:
            errors.append(f"{w}: {v[:60]} → {e!r}")
            return v

    scenes, beat = walk(film["scenes"]), 60 / film.get("bpm", 120)
    y = stats["meta"]["year"]; doy = lambda s: (date.fromisoformat(s) - date(y, 1, 1)).days
    byname = {p["name"]: p for p in stats["projects"]}
    imgs, clips, T, t = set(), {}, [], 0.0

    def media(k):
        d = os.path.join(a.media, k)
        if os.path.isdir(d):
            clips[k] = len(os.listdir(d))
        elif os.path.exists(d + ".jpg"):
            imgs.add(k)
        else:
            errors.append(f"素材不存在：{k}")

    for i, s in enumerate(scenes):
        for q in s.get("shots", []):
            [media(z) for z in ([q["src"]] if "src" in q else []) + q.get("imgs", [])]
        [media(z) for z in s.get("media", [])]
        if s["type"] == "project":
            s["beats"] = sum(q["beats"] for q in s["shots"])
            if s.get("project"):
                if s["project"] in byname: s["days"] = byname[s["project"]]["days"]
                else: errors.append(f"统计里没有这个项目：{s['project']}")
        if s["type"] == "clips": s["beats"] = sum(q["beats"] for q in s["shots"])
        if s["type"] == "roll": s["beats"] = max(s.get("beats", 0), len(s["names"]) * s["step"])
        if s["type"] == "advice": s["beats"] = s["lead_beats"] + s["each"] * len(s["items"])
        if s["beats"] % 1: errors.append(f"第 {i} 幕（{s['type']}）不是整拍，音乐会错位")
        rec = {"t0": round(t, 6), "beats": s["beats"], "type": s["type"]}
        if s["type"] == "prompt":                      # 打字节奏：略有快慢，像真人
            n, st, en = len(s["text"]), s["start"] * beat, (s["send"] - .8) * beat
            ks, acc = [], 0
            for j in range(n):
                acc += .7 + ((j * 37) % 11) / 11 * .9 + (1.1 if s["text"][j] in "，、：" else 0); ks.append(acc)
            rec["keys"] = [round(st + k / acc * (en - st), 4) for k in ks]
        cuts, acc = [], 0
        for q in s.get("shots", []):
            cuts.append(acc)
            if q.get("strike"): rec.setdefault("strikes", []).extend(acc + j * q["step"] for j in range(len(q["strike"])))
            acc += q["beats"]
        rec["cuts"] = cuts
        for k in ("flip", "focus", "sub_at", "clock_at", "ticks", "send", "reply_at", "lead_beats", "each", "step", "dawn", "music"):
            if k in s: rec[k] = s[k]
        if "items" in s: rec["flips"] = [q["flip"] for q in s["items"]]
        if "lines" in s: rec["lines"] = [q["at"] for q in s["lines"]]
        T.append(rec); t += s["beats"] * beat
    nights = {}
    for d, m, _ in stats["points"]:
        if m < 300: nights[d] = max(nights.get(d, 0), m)
    cnt = {}
    for d, _, _ in stats["points"]: cnt[d] = cnt.get(d, 0) + 1
    out = {"beat": beat, "dur": t, "scenes": scenes, "T": T, "from_day": doy(film["from"]), "streak0": stats["streak"]["from_day"], "streak1": stats["streak"]["to_day"],
           "nights": sorted(nights.items()), "cnt": cnt, "images": sorted(imgs), "clips": clips,
           "kick": [r["type"] in ("streak", "project", "clips", "roll") for r in T],
           "stats": {k: stats[k] for k in ("meta", "hours", "peak_hour")}}
    if typed: print("手写的数字，请逐个核对："); [print("  ", z) for z in typed]
    if errors: print("错误："); [print("  ", e) for e in errors]; sys.exit(1)
    os.makedirs(a.work, exist_ok=True)
    json.dump(out, open(os.path.join(a.work, "film.json"), "w", encoding="utf-8"), ensure_ascii=False)
    for f in ("film.html", "serif.woff2"): shutil.copy(os.path.join(ASSETS, f), a.work)
    m = os.path.join(a.work, "m")
    if os.path.abspath(a.media) != os.path.abspath(m):
        if os.path.islink(m): os.remove(m)
        if not os.path.exists(m): os.symlink(os.path.abspath(a.media), m)
    print(f"时长 {t:.1f} 秒，{len(scenes)} 幕"); [print(f"  {r['t0']:6.1f}s  {r['type']:9s} {s.get('name', '')}") for r, s in zip(T, scenes)]


def serve(work):
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Q, directory=work))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_address[1]}/film.html"


def page(p, url):
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 540, "height": 960}); pg.on("pageerror", lambda e: print("页面错误", e))
    pg.goto(url); dur = pg.evaluate("ready"); return b, pg, dur


def shots(a):
    from playwright.sync_api import sync_playwright
    from PIL import Image, ImageDraw
    import io
    D = json.load(open(os.path.join(a.work, "film.json"), encoding="utf-8"))
    ts = a.times or [r["t0"] + r["beats"] * D["beat"] * .62 for r in D["T"]]
    with sync_playwright() as p:
        b, pg, _ = page(p, serve(a.work)); ims = []
        for t in ts:
            im = Image.open(io.BytesIO(base64.b64decode(pg.evaluate("t=>frame(t,.85)", t).split(",")[1]))).resize((a.width, a.width * 16 // 9))
            ImageDraw.Draw(im).text((6, 4), f"{t:.2f}", fill="#c00"); ims.append(im)
        b.close()
    c = a.cols; w, h = ims[0].size; sh = Image.new("RGB", (c * (w + 6), -(-len(ims) // c) * (h + 6)), "#777")
    for i, im in enumerate(ims): sh.paste(im, (i % c * (w + 6), i // c * (h + 6)))
    sh.save(a.out or os.path.join(a.work, "shots.jpg"), quality=86)


def lane(work, url, f0, f1, fps, out, crf):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b, pg, _ = page(p, url)
        ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(fps), "-c:v", "mjpeg", "-i", "-", "-vf", "scale=in_color_matrix=bt601:in_range=pc:out_color_matrix=bt709:out_range=tv,format=yuv420p",
                               "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", out + ".tmp.mp4"], stdin=subprocess.PIPE)
        for f in range(f0, f1): ff.stdin.write(base64.b64decode(pg.evaluate("t=>frame(t)", f / fps).split(",", 1)[1]))
        ff.stdin.close(); assert ff.wait() == 0; b.close(); os.replace(out + ".tmp.mp4", out)


def render(a):
    from concurrent.futures import ProcessPoolExecutor
    D = json.load(open(os.path.join(a.work, "film.json"), encoding="utf-8")); n = round(D["dur"] * a.fps); url = serve(a.work); t0 = time.time()
    cut = [0] + [round(r["t0"] * a.fps) for r in D["T"][1:]] + [n]; seg = os.path.join(a.work, "seg"); os.makedirs(seg, exist_ok=True)
    jobs = [(i, cut[i], cut[i + 1], os.path.join(seg, f"{i:02d}.mp4")) for i in range(len(cut) - 1)]
    if a.only: jobs = [j for j in jobs if j[0] in a.only or not os.path.exists(j[3])]
    with ProcessPoolExecutor(a.lanes) as ex:
        fs = [ex.submit(lane, a.work, url, x, y, a.fps, o, a.crf) for _, x, y, o in sorted(jobs, key=lambda j: j[1] - j[2])]
        for i, f in enumerate(fs): f.result(); print(f"{i + 1}/{len(fs)}  {time.time() - t0:.0f}s", flush=True)
    lst = os.path.join(a.work, "list.txt"); open(lst, "w").write("".join(f"file 'seg/{i:02d}.mp4'\n" for i in range(len(cut) - 1)))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-i", os.path.join(a.work, "music.wav"), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k",
                    "-t", f"{D['dur']:.3f}", "-movflags", "+faststart", a.out], check=True)
    print("完成", a.out, f"{os.path.getsize(a.out) / 1e6:.1f} MB")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("build"); p.add_argument("stats"); p.add_argument("film"); p.add_argument("--media", required=True); p.add_argument("--work", default="film")
    p = sp.add_parser("music"); p.add_argument("--work", default="film")
    p = sp.add_parser("shots"); p.add_argument("--work", default="film"); p.add_argument("--out"); p.add_argument("--cols", type=int, default=6); p.add_argument("--width", type=int, default=360); p.add_argument("times", nargs="*", type=float)
    p = sp.add_parser("render"); p.add_argument("--work", default="film"); p.add_argument("--out", required=True); p.add_argument("--fps", type=int, default=60); p.add_argument("--crf", type=int, default=20); p.add_argument("--lanes", type=int, default=os.cpu_count() or 2)
    p.add_argument("--only", type=int, nargs="*", help="只重画这几幕，其余沿用上次的")
    a = ap.parse_args()
    if a.cmd == "music":
        sys.path.insert(0, HERE); import music; music.main(a.work)
    else: globals()[a.cmd](a)
