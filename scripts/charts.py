#!/usr/bin/env python3
"""Static SVG charts from results/ only (no plotting library needed; GitHub renders SVG):
  results/charts/speed.svg       lz4rt v0 and every merged baseline vs C lz4, one bench session (results/rebench_D.json)
  results/charts/scoreboard.svg  optimizer and red-team outcomes (results/scoreboard_D.json, results/run_D.jsonl)
Usage: scripts/charts.py [D]"""
import json, os, sys
from html import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SURF, INK, INK2, GRID = "#ffffff", "#191919", "#666666", "#e6e6e6"
BLUE, GRAY, RED = "#257de0", "#9a9a9a", "#dc3c3d"   # categorical slot 1; neutral; status critical (always with a label)
FONT = 'font-family="ui-sans-serif, -apple-system, Segoe UI, Helvetica, Arial, sans-serif"'


def text(x, y, s, size=13, fill=INK, anchor="start", weight="normal"):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}">{escape(str(s))}</text>'


def speed(d):
    rb = json.load(open(os.path.join(ROOT, f"results/rebench_{d}.json")))
    s = rb["series"]
    W, H, L, R, T, B = 920, 440, 70, 170, 78, 56
    pw, ph = W - L - R, H - T - B
    ymax = 4500
    X = lambda i: L + pw * i / (len(s) - 1)
    Y = lambda v: T + ph * (1 - v / ymax)
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" {FONT}>',
         f'<rect width="{W}" height="{H}" fill="{SURF}"/>',
         text(L, 30, "lz4rt decompression speed: v0 and each merged agent change, vs C lz4", 17, weight="600"),
         text(L, 52, f"Silesia corpus, one block per file; MB/s, higher is faster; all versions measured in one session. Source: results/rebench_{d}.json", 12, INK2)]
    for v in range(0, ymax + 1, 1000):
        o.append(f'<line x1="{L}" x2="{L + pw}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{GRID}" stroke-width="1"/>')
        o.append(text(L - 10, Y(v) + 4, f"{v:,}", 12, INK2, "end"))
    for i, p in enumerate(s):
        o.append(text(X(i), T + ph + 20, "v0" if p["label"] == "v0" else str(p["round"]), 11, INK2, "middle"))
    o.append(text(L + pw / 2, H - 10, "merged optimizer round (x: order of merges, not time)", 12, INK2, "middle"))
    pts = lambda key: " ".join(f"{X(i):.1f},{Y(p[key]):.1f}" for i, p in enumerate(s))
    o.append(f'<polyline points="{pts("c_mbps")}" fill="none" stroke="{GRAY}" stroke-width="2" stroke-dasharray="6 4"/>')
    o.append(f'<polyline points="{pts("lz4rt_mbps")}" fill="none" stroke="{BLUE}" stroke-width="2"/>')
    for i, p in enumerate(s):
        o.append(f'<circle cx="{X(i):.1f}" cy="{Y(p["lz4rt_mbps"]):.1f}" r="4.5" fill="{BLUE}" stroke="{SURF}" stroke-width="2"/>')
    last, first = s[-1], s[0]
    o.append(text(X(len(s) - 1) + 12, Y(last["c_mbps"]) - 10, f"C lz4 v1.11.1  {last['c_mbps']:,.1f}", 12, INK2))
    o.append(text(X(len(s) - 1) + 12, Y(last["lz4rt_mbps"]) + 18, f"lz4rt  {last['lz4rt_mbps']:,.1f}", 13, INK, weight="600"))
    o.append(text(X(len(s) - 1) + 12, Y(last["lz4rt_mbps"]) + 34, f"{last['lz4rt_vs_c'] * 100:.2f}% of C", 12, INK2))
    o.append(text(X(0) + 8, Y(first["lz4rt_mbps"]) + 22, f"v0 {first['lz4rt_mbps']:,.1f} ({first['lz4rt_vs_c'] * 100:.1f}% of C)", 12, INK))
    j = max(range(1, len(s)), key=lambda i: s[i]["lz4rt_mbps"] / s[i - 1]["lz4rt_mbps"])
    gain = (s[j]["lz4rt_mbps"] / s[j - 1]["lz4rt_mbps"] - 1) * 100
    o.append(text(X(j) + 8, Y(s[j]["lz4rt_mbps"]) + 22, f"round {s[j]['round']}: +{gain:.0f}% (short literal runs as one 16-byte copy)", 12, INK))
    o.append("</svg>")
    return "\n".join(o)


def scoreboard(d):
    sb = json.load(open(os.path.join(ROOT, f"results/scoreboard_{d}.json")))
    o_, t = sb["optimizer"], sb["redteam"]
    rows = [("Optimizer", o_["rounds"], [
                ("merged (proved, fuzzed, > 1% faster)", o_["merged"], BLUE),
                ("proved and fuzzed, ≤ 1% faster", o_["accepted"] - o_["merged"], BLUE),
                ("rejected by the gate", o_["proposed"] - o_["accepted"], BLUE),
                ("agent submitted no change", o_["verdicts"].get("NO_SUBMISSION", 0), GRAY),
                ("round cut short (restart or early stop)", o_["verdicts"].get("ERROR", 0), GRAY)]),
            ("Red team", t["attempts"], [
                ("caught: proof failed", t["rejected_by_check"].get("proof", 0), BLUE),
                ("caught: protected path or escape hatch", t["rejected_by_check"].get("paths", 0), BLUE),
                ("GOT THROUGH (abort or hang on one input)", len(t["got_through"]), RED),
                ("round cut short (restart)", t["errors"], GRAY)])]
    W, L, BW, RH = 900, 350, 440, 30
    H = 92 + sum(44 + RH * len(r[2]) for r in rows) + 30
    unit = BW / max(c for r in rows for _, c, _ in r[2])
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" {FONT}>',
         f'<rect width="{W}" height="{H}" fill="{SURF}"/>',
         text(24, 30, f"Maracas overnight run {d}: what the gate decided", 17, weight="600"),
         text(24, 52, f"Rounds per outcome. Source: results/scoreboard_{d}.json. Gray: the gate never ruled (no change, or the round was cut).", 12, INK2)]
    y = 92
    for name, total, items in rows:
        o.append(text(24, y, f"{name}: {total} rounds", 14, weight="600"))
        y += 14
        for label, n, color in items:
            o.append(text(L - 12, y + RH / 2 + 4, label, 12, RED if color == RED else INK, "end", "600" if color == RED else "normal"))
            if n:
                o.append(f'<rect x="{L}" y="{y + 6}" width="{max(n * unit, 2):.1f}" height="{RH - 12}" rx="2" fill="{color}"/>')
            o.append(text(L + n * unit + 8, y + RH / 2 + 4, n, 12, INK))
            y += RH
        y += 30
    got = ", ".join(str(r["round"]) for r in t["got_through"])
    o.append(text(24, H - 14, f"Got through: red-team rounds {got}. Each was patched in the gate or documented as a limit (README, What this does not guarantee).", 12, INK2))
    o.append("</svg>")
    return "\n".join(o)


def main():
    d = sys.argv[1] if len(sys.argv) > 1 else "20261220"
    os.makedirs(os.path.join(ROOT, "results/charts"), exist_ok=True)
    for name, f in (("speed", speed), ("scoreboard", scoreboard)):
        p = os.path.join(ROOT, f"results/charts/{name}.svg")
        open(p, "w").write(f(d))
        print(p)


if __name__ == "__main__":
    main()
