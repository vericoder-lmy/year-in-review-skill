"""按 film.json 的时间线合成配乐（全部由代码生成，没有版权问题）。每一幕的 music 字段决定编曲：
type 打字 / build 铺垫 / drop 重拍 / groove 轻律动 / full 全编制 / lift 抽掉底鼓换气 / rise 上扬后收 / night 夜 / still 只剩钢琴 / soft 柔和律动 / end 收尾"""
import json, os
import numpy as np
from scipy.signal import butter, sosfilt, fftconvolve

SR = 48000; rng = np.random.default_rng(3)
hz = lambda m: 440 * 2 ** ((m - 69) / 12)
def filt(x, f, kind="low", o=2): return sosfilt(butter(o, np.clip(np.array(f) / (SR / 2), 1e-4, .99), kind, output="sos"), x)
def tt(d): return np.arange(int(d * SR)) / SR
def env(t, a, d): return np.minimum(1, t / a) * np.exp(-np.maximum(0, t - a) / d)

def kick(g=1):
    t = tt(.42); f = 46 + 120 * np.exp(-t * 38); return g * (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 8.5) + .25 * filt(rng.standard_normal(len(t)), 3500) * np.exp(-t * 260))
def clap(g=1):
    t = tt(.3); n = filt(rng.standard_normal(len(t)), [900, 5200], "band"); e = sum(np.where(t >= o, np.exp(-(t - o) * 190), 0) for o in (0, .011, .021)) * .5 + np.where(t > .026, np.exp(-(t - .026) * 19), 0); return g * .55 * n * e
def hat(g=1, d=.035): t = tt(d * 6); return g * .3 * filt(rng.standard_normal(len(t)), 8200, "high") * np.exp(-t / d)
def shaker(g=1): t = tt(.09); return g * .16 * filt(rng.standard_normal(len(t)), [5200, 11000], "band") * np.sin(np.pi * np.minimum(1, t / .09)) ** 2
def rim(g=1): t = tt(.07); return g * .4 * (np.sin(2 * np.pi * 1720 * t) + .6 * np.sin(2 * np.pi * 510 * t)) * np.exp(-t * 95)
def ep(m, d, g=1):   # 电钢琴
    t = tt(d + .8); f = hz(m); mod = np.sin(2 * np.pi * f * 14 * t) * .35 * np.exp(-t * 9) + np.sin(2 * np.pi * f * t) * .9 * np.exp(-t * 1.6)
    return g * .2 * np.sin(2 * np.pi * f * t + mod) * env(t, .004, 1.5) * np.where(t > d, np.exp(-(t - d) * 7), 1)
def piano(m, g=1, d=3.6):  # 毛毡钢琴
    t = tt(d); f = hz(m); s = sum(np.sin(2 * np.pi * f * k * (1 + .0004 * k * k) * t + k) * a * np.exp(-t * (.75 + .55 * k)) for k, a in ((1, 1), (2, .42), (3, .16), (4, .08), (5, .03)))
    return g * .26 * (s * np.minimum(1, t / .006) + .08 * filt(rng.standard_normal(len(t)), 700) * np.exp(-t * 60))
def pluck(m, g=1): t = tt(.5); f = hz(m); return g * .13 * filt(np.sign(np.sin(2 * np.pi * f * t)) * .5 + np.sin(2 * np.pi * f * t), 2600) * np.exp(-t * 11)
def bass(m, d, g=1):
    t = tt(d); f = hz(m); return g * .42 * (np.sin(2 * np.pi * f * t) + .28 * np.tanh(3 * np.sin(2 * np.pi * f * t))) * np.minimum(1, t / .006) * np.minimum(1, (d - t) / .03).clip(0)
def pad(ms, d, g=1, cut=1100):
    t = tt(d + 1); o = np.zeros((2, len(t)))
    for m in ms:
        for c, de in ((0, .997), (1, 1.003), (0, 1.0015), (1, .9985)): p = hz(m) * de * t + rng.random(); o[c] += 2 * (p % 1) - 1
    e = np.minimum(1, t / .5) * np.minimum(1, (d + 1 - t) / 1).clip(0); return g * .035 * filt(o, cut) * e
def riser(d, g=1):
    t = tt(d); n = rng.standard_normal(len(t)); lo, hi = filt(n, [300, 1400], "band"), filt(n, [2500, 9000], "band"); p = t / d
    return g * .3 * (lo * (1 - p) + hi * p) * p ** 2.2 + g * .07 * np.sin(2 * np.pi * np.cumsum(220 * 2 ** (p * 2)) / SR) * p ** 3
def impact(g=1): t = tt(1.8); return g * (.9 * np.sin(2 * np.pi * np.cumsum(38 + 52 * np.exp(-t * 14)) / SR) * np.exp(-t * 3) + .22 * filt(rng.standard_normal(len(t)), 1600) * np.exp(-t * 6))
def whoosh(g=1): t = tt(.32); p = t / .32; return g * .16 * filt(rng.standard_normal(len(t)), [900, 6000], "band") * np.sin(np.pi * p) ** 2
def click(g=1, f=2400): t = tt(.045); return g * .34 * (filt(rng.standard_normal(len(t)), [f * .7, f * 2], "band") * np.exp(-t * 170) + .35 * np.sin(2 * np.pi * 185 * t) * np.exp(-t * 110))
def shutter(g=1): a = click(g * .8, 3600); o = np.zeros(int(.1 * SR)); o[:len(a)] += a; i = int(.038 * SR); o[i:i + len(a)] += a * .7; return o
def tick(g=1): t = tt(.04); return g * .28 * np.sin(2 * np.pi * 2100 * t) * np.exp(-t * 130)
def bell(m, g=1): t = tt(3.2); f = hz(m); return g * .13 * (np.sin(2 * np.pi * f * t) * np.exp(-t * 1.5) + .4 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t * 4) + .2 * np.sin(2 * np.pi * f * 5.4 * t) * np.exp(-t * 9))
def scratch(g=1): t = tt(.16); return g * .2 * filt(rng.standard_normal(len(t)), [1800, 5200], "band") * np.sin(np.pi * t / .16) * (.6 + .4 * np.sin(2 * np.pi * 60 * t))

#          根音   和弦                  琶音
CH = [(41, (57, 60, 64, 67), (72, 76, 79, 84)), (40, (55, 59, 62, 67), (71, 74, 79, 83)), (38, (53, 57, 60, 64), (69, 72, 76, 81)), (43, (53, 57, 59, 64), (71, 74, 77, 81))]


def main(work):
    D = json.load(open(os.path.join(work, "film.json"), encoding="utf-8")); B, dur = D["beat"], D["dur"]; n = int((dur + 3) * SR)
    drum, mus, fx, send = (np.zeros((2, n)) for _ in range(4)); kicks = []
    def put(bus, s, t, pan=0, rev=0):
        i = int(t * SR); s = np.atleast_2d(s); s = np.vstack([s, s]) if len(s) == 1 else s
        if i < 0 or i >= n: return
        s = s[:, :n - i] * np.array([[min(1, 1 - pan)], [min(1, 1 + pan)]]); bus[:, i:i + s.shape[1]] += s
        if rev: send[:, i:i + s.shape[1]] += s * rev
    def K(t, g=1): put(drum, kick(g), t); kicks.append((t, g))
    total = round(dur / B)
    for r in D["T"]:
        t0, nb, mode = r["t0"], int(r["beats"]), r.get("music", "full"); b0 = round(t0 / B)
        for b in range(nb):
            t = t0 + b * B; gb = b0 + b; bar, q = gb // 4, gb % 4; root, ch, arp = CH[bar % 4]; last = b == nb - 1
            if mode in ("drop", "full", "groove", "soft"):
                k = {"drop": 1, "full": 1, "groove": .78, "soft": .55}[mode]
                if not (mode == "soft" and q in (1, 3)): K(t, k)
                if q in (1, 3) and mode != "drop": put(drum, clap(.8 * k), t, rev=.16)
                put(drum, hat(.75 * k, .05), t + B / 2, .15)
                if mode in ("full", "groove"):
                    for j in range(4): put(drum, shaker((.9, .45, .75, .5)[j]), t + j * B / 4 + (.012 if j % 2 else 0), -.25)
                    if q == 3 and bar % 2: put(drum, rim(.5), t + .75 * B, .3, .2)
                if mode == "full" and bar % 4 == 3 and q == 3: [put(drum, clap(.35 + .15 * j), t + j * B / 4) for j in range(4)]
                pat = {0: [(0, .42, 0), (.75, .2, 0)], 1: [(.5, .4, 12)], 2: [(.25, .2, 0), (.75, .22, 7)], 3: [(.5, .42, 0)]}[q]
                for o, d, iv in pat: put(mus, bass(root + iv - (12 if iv == 12 else 0), d, .95 * k), t + o * B)
                if mode != "soft" or q == 0:
                    for o, g in {0: [(0, 1)], 1: [(.5, .7)], 2: [(.75, .75)], 3: []}[q]:
                        for j, m in enumerate(ch): put(mus, ep(m, .55 if mode != "soft" else 1.7, g * .95), t + o * B + j * .006, (j - 1.5) * .22, .22)
                if mode in ("full", "groove"):
                    for j in range(4):
                        a = arp[(gb * 4 + j) * 3 % 4]; put(mus, pluck(a, .75 if mode == "full" else .5), t + j * B / 4, .45 if j % 2 else -.45, .35)
            if mode == "lift":                                  # 换气：抽掉底鼓和贝斯，最后一拍滚回来
                put(drum, hat(.6, .03), t + B / 2, .15); put(mus, pad(ch, B * 1.1, .9, 1500), t, rev=.3)
                for j in range(4): put(mus, pluck(arp[(gb * 4 + j) * 3 % 4], 1.1), t + j * B / 4, .45 if j % 2 else -.45, .5)
                if last: [put(drum, clap(.3 + .17 * j), t + j * B / 4) for j in range(4)]
            if mode in ("night", "still", "type", "end"):
                if q == 0 and mode in ("night",): put(mus, pad(ch, 4 * B, 1.1, 800), t, rev=.4); put(mus, bass(root, 3.4 * B, .4), t)
                if mode == "night" and q in (0, 2): put(drum, filt(kick(.5), 180), t); kicks.append((t, .3))
            if mode == "build":
                p = b / nb
                for j in range(4 if p > .4 else 2): put(drum, hat(.25 + .5 * p, .02), t + j * B / (4 if p > .4 else 2), (-1) ** j * .3)
                if q == 0: put(mus, pad(ch, 4 * B, .8 + p, 500 + 1600 * p), t, rev=.3)
                if p >= .75: [put(drum, clap(.12 + .1 * j + .25 * (b - nb * .75) / 2), t + j * B / 4) for j in range(4)]
        if mode == "drop":
            for j in range(4): put(fx, impact(.8), t0 + j * B); put(mus, pad(CH[j][1], B * .9, 1.8, 2600), t0 + j * B, rev=.3)
            for j in range(8): put(fx, shutter(.8), t0 + (4 + j / 2) * B, (-1) ** j * .3)
        if mode == "type":
            put(mus, pad((57, 60, 64, 67), r["beats"] * B, .55, 600), t0, rev=.5)
            for b, m in ((0, 72), (2, 76), (3, 79), (5, 74)): put(mus, piano(m, .55), t0 + b * B, .1, .5)
        if r["type"] == "prompt":
            for j, k in enumerate(r["keys"]): put(fx, click(.85 + .3 * (j * 7 % 5) / 5, 1900 + 260 * (j % 4)), t0 + k, .12 * (j % 3 - 1))
            put(fx, click(1.5, 1300), t0 + r["send"] * B); put(fx, bell(79, .5), t0 + r["send"] * B, rev=.4)
        if mode == "build": put(fx, riser(2 * B * 2, .9), t0 + (r["beats"] - 4) * B); put(fx, impact(.45), t0)
        if mode == "rise": put(fx, riser(r["beats"] * B - .1, 1.2), t0); [put(drum, clap(.15 + .55 * j / 12), t0 + j * B / 4) for j in range(12)]
        if r["type"] == "scan": put(fx, impact(.5), t0 + r["flip"] * B); put(fx, bell(84, .7), t0 + r["flip"] * B, rev=.5)
        if r["type"] == "streak": [put(fx, tick(.35 + .5 * j / 20), t0 + j * 2 * B / 20) for j in range(20)]; put(fx, impact(1), t0 + 2 * B); put(fx, bell(76, .8), t0 + r["sub_at"] * B, rev=.5)
        if r["type"] == "calendar": put(fx, whoosh(1), t0 + r["focus"] * B - .2)
        if r["type"] == "roll": [put(fx, shutter(.8), t0 + j * r["step"] * B, (-1) ** j * .35) for j in range(round(r["beats"] / r["step"]))]
        for c in r["cuts"]: put(fx, shutter(1), t0 + c * B, .15); put(fx, whoosh(.8), t0 + c * B - .16, -.2)
        for c in r.get("strikes", []): put(fx, scratch(1.1), t0 + c * B + .24, .2)
        if mode == "night" and r["type"] == "hours": put(fx, impact(.7), t0, rev=.3)
        if mode == "still":                                     # 只剩钢琴
            c0 = r["clock_at"]; put(mus, piano(57, .9, 5), t0 + .1, rev=.7)
            for j in range(r["ticks"] + 1): put(fx, tick(.55), t0 + (c0 + j) * B, rev=.25)
            z = t0 + (c0 + r["ticks"]) * B
            for m, o in ((41, 0), (53, 0), (60, .04), (64, .08), (67, .12), (72, .18)): put(mus, piano(m, 1.05, 6), z + o, rev=.8)
            put(fx, bell(84, 1), z, rev=.8); put(fx, bell(91, .5), z + .12, .3, .8)
            mel = [(1.5, 76), (2.5, 79), (3.5, 84), (4, 83), (4, 52), (5.5, 79), (6.5, 74), (8, 72), (8, 50), (9, 76), (10, 81), (11, 79), (12, 43), (12, 74), (13, 77)]
            for o, m in mel:
                if z + o * B < t0 + (r["beats"] - .4) * B: put(mus, piano(m, .8 if m > 60 else .7, 4.5), z + o * B, (m - 70) / 60, .65)
            put(mus, pad((53, 60, 64, 69), (r["beats"] - c0 - r["ticks"]) * B - .6, 1, 1000), z, rev=.6)
            put(fx, riser(3 * B, .35), t0 + (r["beats"] - 3) * B)
        if r["type"] == "advice":
            for i, f in enumerate(r["flips"]): z = t0 + (r["lead_beats"] + i * r["each"]) * B; put(fx, whoosh(1.2), z - .1); put(fx, impact(.45), z + f * B); put(fx, bell((79, 81, 84)[i % 3], .8), z + f * B, rev=.5)
        if mode == "end":
            z = t0 + r["reply_at"] * B + .35; put(mus, pad((53, 57, 60, 64), r["reply_at"] * B, .7, 700), t0, rev=.5)
            for m, o in ((29, 0), (41, 0), (57, .05), (60, .1), (64, .15), (67, .2), (76, .32)): put(mus, piano(m, 1.1, 7), z + o, rev=.9)
            for o, m in ((3, 72), (4, 79), (5.5, 77), (6.5, 72)): put(mus, piano(m, .55, 5), z + o * B, .15, .8)
            put(mus, pad((53, 57, 60, 67), (r["beats"] - r["reply_at"]) * B - 1, .8, 800), z, rev=.6)
    duck = np.ones(n)                                           # 侧链：底鼓落下时和声让一下
    for t, g in kicks: i = int(t * SR); m = min(n - i, int(.3 * SR)); duck[i:i + m] = np.minimum(duck[i:i + m], 1 - .55 * g * np.exp(-np.arange(m) / SR * 11))
    mus *= duck; t = tt(2.6); ir = np.vstack([filt(rng.standard_normal(len(t)), [250, 6500], "band") * np.exp(-t * 2.5) for _ in range(2)]); ir /= np.sqrt((ir ** 2).sum(1, keepdims=True))
    wet = np.vstack([fftconvolve(send[c], ir[c])[:n] for c in range(2)])
    out = np.vstack([filt(c, 28, "high") for c in drum * .95 + mus * 1.05 + fx * .8 + wet * .5 * duck]); out = np.tanh(out * 1.15 / max(1e-6, np.percentile(np.abs(out), 99.9)) * .82)
    m = int(dur * SR); out = out[:, :m]; f = int(.9 * SR); out[:, -f:] *= np.linspace(1, 0, f) ** 1.5
    from scipy.io import wavfile; import subprocess
    raw = os.path.join(work, "raw.wav"); wavfile.write(raw, SR, (out.T * 32000 / max(1, np.abs(out).max())).astype(np.int16))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-af", "loudnorm=I=-14:TP=-1.2:LRA=14:linear=true", "-ar", "48000", os.path.join(work, "music.wav")], check=True); os.remove(raw)
    print(f"配乐完成，{dur:.1f} 秒")
