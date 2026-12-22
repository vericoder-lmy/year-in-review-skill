#!/usr/bin/env python3
"""第 3 步：stats.json + story.json → 单个 HTML 文件（离线可打开）。

用法: python3 build.py stats.json story.json --out 年度总结2026.html
      python3 build.py stats.json story.json --check     只检查文案

文案里的数字一律写成占位符 {路径} 或 {路径|格式}，由这里从 stats.json 取值：
  {overview.moments|n} → 3,214    {late.ratio|pct} → 38%    {latest.time} → 03:47
  {projects.0.name}    {quarters.3.late_ratio|pct}   {focus.median_session_min|n}
占位符找不到就报错；文案里手写的数字会被列出来，逐个核对。
"""
import argparse, base64, html, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PH = re.compile(r"\{([\w.]+)(?:\|(\w+))?\}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stats"); ap.add_argument("story"); ap.add_argument("--out", default="年度总结.html"); ap.add_argument("--check", action="store_true")
    ap.add_argument("--template", default=os.path.join(HERE, "..", "assets", "template.html"))
    a = ap.parse_args()
    stats, story = json.load(open(a.stats, encoding="utf-8")), json.load(open(a.story, encoding="utf-8"))
    errors, typed = [], []

    def get(path):
        v = stats
        for k in path.split("."):
            v = v[int(k)] if isinstance(v, list) else v[k]
        if v is None or isinstance(v, (dict, list)):
            raise KeyError(path)
        return v

    def sub(text, where):
        def one(m):
            try:
                v = get(m[1])
                f = m[2]
                return {None: lambda: str(v), "n": lambda: f"{round(v):,}", "pct": lambda: f"{v * 100:.0f}%", "f1": lambda: f"{v:.1f}",
                        "abspct": lambda: f"{abs(v) * 100:.0f}%", "h": lambda: f"{v / 60:.1f}"}[f]()
            except Exception:
                errors.append(f"{where}: 找不到或无法格式化 {m[0]}")
                return m[0]
        raw = re.sub(r"\b20\d\d\b", "", PH.sub("", text))
        hits = re.findall(r"\d[\d,.:%]*", raw)
        if hits and not re.search(r"\.(action|target|target_label)$|^method", where):
            typed.append(f"{where}: {hits} ← “{text[:50]}”")
        out = PH.sub(one, text)
        if re.search(r"\{[^}]*\}", out) and not PH.search(text):
            errors.append(f"{where}: 占位符写法不对 “{text[:60]}”")
        elif re.search(r"\{[^}]*\}", out):
            errors.append(f"{where}: 有占位符没有被替换 “{out[:80]}”")
        return out

    def walk(v, where=""):
        if isinstance(v, str):
            return sub(v, where)
        if isinstance(v, list):
            return [walk(x, f"{where}[{i}]") for i, x in enumerate(v)]
        if isinstance(v, dict):
            return {k: walk(x, f"{where}.{k}".strip(".")) for k, x in v.items()}
        return v

    story = walk(story)
    for k in ("cover", "total", "closing"):
        if not story.get("scenes", {}).get(k):
            errors.append(f"缺少必需的一幕：scenes.{k}")
    ids = {p["id"] for p in stats["projects"]}
    for k in story.get("scenes", {}).get("project_list", {}).get("notes", {}):
        if k not in ids:
            errors.append(f"project_list.notes 里的项目 id 不存在：{k}")
    for i, it in enumerate(story.get("scenes", {}).get("advice", {}).get("items", [])):
        miss = [k for k in ("title", "now", "now_label", "evidence", "action", "target") if not it.get(k)]
        if miss:
            errors.append(f"advice.items[{i}] 缺少 {miss}：每条建议都要有数据、做法和明年可对照的目标")
    if typed:
        print("手写的数字（不是从统计里取的，请逐个核对或改成占位符）：")
        for t in typed:
            print("  ", t)
    if errors:
        print("\n".join(["错误："] + ["   " + e for e in errors]))
        sys.exit(1)
    if a.check:
        print("文案检查通过")
        return

    keep = ["meta", "overview", "quarters", "latest", "projects", "points", "heatmap", "peak_hour", "after_late_night"]
    data = {"stats": {k: stats[k] for k in keep}, "story": story}
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    font = base64.b64encode(open(os.path.join(HERE, "..", "assets", "num.woff2"), "rb").read()).decode()
    year = stats["meta"]["year"]
    page = open(a.template, encoding="utf-8").read()
    page = page.replace("__TITLE__", html.escape(story.get("title") or f"{year} 年度总结"))
    page = page.replace("__SEARCH__", "A scrolling animated year-in-review page. The sky moves from sunrise through night to sunrise while dots, each an active ten minutes, form calendars, clocks and project clusters. Includes work habits and suggestions. Like Spotify Wrapped for work.")
    page = page.replace("__FONT__", font).replace("__DATA__", blob)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"已生成 {a.out}（{os.path.getsize(a.out) / 1024:.0f} KB）")


if __name__ == "__main__":
    main()
