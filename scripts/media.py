#!/usr/bin/env python3
"""从扫描缓存里给每个项目找适合放进视频的素材：原理图、PCB、接线图、效果图、网页截图、成片。只列清单，不打开文件。

  python3 media.py scan 缓存.jsonl --year 2026 [--only 关键词 ...] [--per 12]
  python3 media.py sheet 素材目录 --out 总览.jpg      # 已取回的图片拼成一张总览，挑图前必看
"""
import argparse, collections, datetime, json, os, re

KIND = [("原理图", 6, r"原理图|电路|schematic|接线|wiring|引脚|pinout|框图|block_?diagram"), ("PCB", 6, r"pcb|走线|铺铜|layout|gerber|board"),
        ("效果图", 5, r"效果|render|渲染|装配|爆炸|exploded|hero|涂装|配色"), ("成片", 5, r"成片|final|最终|showreel|宣传|预告"),
        ("网页或界面", 4, r"screenshot|截图|界面|网页|\bui\b|_ui|web|page|dashboard|demo|preview|预览|mockup|workbench"), ("封面", 4, r"封面|cover|poster|海报|banner")]
# 第三方示例、缓存、逐帧图，以及可能带隐私的东西
SKIP = re.compile(r"node_modules|site-packages|managed_components|/examples?/|/tests?/|ref_imgs|/icons?/|favicon|sprite|emoji|frame_?\d|/frames?/|seg_|thumb|cache|"
                  r"qr_?code|二维码|赞助|收款|支付|pay|login|account|register|账号|密码|身份|护照|证件|发票|合同|简历|resume|微信|wechat|聊天", re.I)
EXT = {"png", "jpg", "jpeg", "webp", "mp4", "mov", "pdf", "svg", "html"}


def scan(a):
    rows, dirs = collections.defaultdict(list), []
    for l in open(a.path, encoding="utf-8"):
        k, v = json.loads(l); dirs.append(k)
        for name, isdir, size, mtime, *_ in v or []:
            ext = name.rsplit(".", 1)[-1].lower()
            if isdir or ext not in EXT or datetime.datetime.fromtimestamp(mtime).year != a.year: continue
            full = k + "/" + name
            if SKIP.search(full) or (ext in ("png", "jpg", "jpeg", "webp") and size < 60_000): continue
            hit = [(w, n) for n, w, p in KIND if re.search(p, name, re.I)]; par = [(w * .5, n) for n, w, p in KIND if re.search(p, k.rsplit("/", 2)[-1], re.I)]
            best = max(hit + par, default=(0, "图片" if ext != "mp4" else "视频"))
            rows[full].append((best[0] - full.count("/") * .3, best[1], size, mtime, full))
    root = os.path.commonpath(dirs) if dirs else ""; g = collections.defaultdict(list)
    for r in rows.values(): g["/".join(os.path.relpath(r[0][4], root).split(os.sep)[:2])].append(r[0])
    for p in sorted(g):
        if a.only and not any(o in p for o in a.only): continue
        print(f"## {p}（{len(g[p])}）"); seen, n = collections.Counter(), 0
        for sc, kind, size, mt, full in sorted(g[p], reverse=True):
            d = os.path.dirname(full)
            if seen[d] >= 4: continue
            seen[d] += 1; n += 1; print(f"  {kind:6s}{size // 1024:>7d}K  {full}")
            if n >= a.per: break


def sheet(a):
    from PIL import Image, ImageDraw, ImageFont
    fs = sorted(os.path.join(r, f) for r, _, x in os.walk(a.path) for f in x if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))); T = []
    try: F = ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 17)
    except OSError: F = None
    for i, f in enumerate(fs):
        im = Image.open(f).convert("RGBA"); bg = Image.new("RGBA", im.size, "white"); bg.alpha_composite(im); s = im.size; im = bg.convert("RGB"); im.thumbnail((470, 330))
        t = Image.new("RGB", (480, 360), "#ccc"); t.paste(im, ((480 - im.width) // 2, 0)); ImageDraw.Draw(t).text((4, 335), f"{i} {s[0]}x{s[1]} {os.path.basename(f)[-28:]}", font=F, fill="black"); T.append(t); print(i, s, f)
    for k in range(0, len(T), 20):
        S = Image.new("RGB", (2400, 1440), "white"); [S.paste(t, (j % 5 * 480, j // 5 * 360)) for j, t in enumerate(T[k:k + 20])]
        S.save(a.out.replace(".jpg", f"_{k // 20}.jpg"), quality=82)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("scan"); p.add_argument("path"); p.add_argument("--year", type=int, default=datetime.datetime.now().year); p.add_argument("--only", nargs="*"); p.add_argument("--per", type=int, default=12)
    p = sp.add_parser("sheet"); p.add_argument("path"); p.add_argument("--out", default="总览.jpg")
    a = ap.parse_args(); globals()[a.cmd](a)
