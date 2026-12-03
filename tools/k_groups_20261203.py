#!/usr/bin/env python3
"""K1/K3 の処置・対照の群分け（計画 company/affiliate_growth_plan_20261203.md）。

GSC（kozureyado-navi.com）の直近28日（データがある最終日まで）を宿ページ単位に集計し
（?utm 等のクエリ付きURLは同じ宿にまとめる）、clk 降順 → imp 降順 → hotelNo 昇順で並べる。
- K1: 上位60宿。奇数位=処置、偶数位=対照
- K3: 上位60宿以外で 平均順位 1-10・imp>=10・clk 0 の宿を、平均順位の昇順で交互に処置・対照
群ごとの 28日 clk / imp / 平均順位（imp 加重）を基準値として一緒に保存する。
一度保存した群は固定（再実行で上書きしない。--force のときだけ）。

  python3 tools/k_groups_20261203.py            # 群を作って tools/experiments/ に保存
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path.home() / "workspace/scripts"))
from gsc_kozure_query import query, service  # noqa: E402  (read-only の照会関数だけ使う)

SITE = Path(__file__).resolve().parents[1]
OUT = SITE / "tools/experiments"
K1 = OUT / "k1_groups_20261203.json"
K3 = OUT / "k3_groups_20261203.json"


def hotel_rows(s, start: str, end: str) -> list[dict]:
    rows = query(s, {"startDate": start, "endDate": end, "dimensions": ["page"], "rowLimit": 5000})
    agg = defaultdict(lambda: {"clk": 0, "imp": 0, "posw": 0.0})
    for r in rows:
        m = re.match(r"https://kozureyado-navi\.com/hotels/(\d+)/(\?.*)?$", r["keys"][0])
        if not m:
            continue
        a = agg[int(m.group(1))]
        a["clk"] += r["clicks"]
        a["imp"] += r["impressions"]
        a["posw"] += r["position"] * r["impressions"]
    exist = {int(p.name) for p in (SITE / "content/hotels").iterdir() if p.name.isdigit()}
    out = [{"hotelNo": no, "clk": a["clk"], "imp": a["imp"], "pos": round(a["posw"] / a["imp"], 2) if a["imp"] else None}
           for no, a in agg.items() if no in exist]
    out.sort(key=lambda x: (-x["clk"], -x["imp"], x["hotelNo"]))
    return out


def summary(rows: list[dict]) -> dict:
    clk = sum(r["clk"] for r in rows)
    imp = sum(r["imp"] for r in rows)
    pos = sum(r["pos"] * r["imp"] for r in rows) / imp if imp else None
    return {"n": len(rows), "clk": clk, "imp": imp, "ctr": round(clk / imp, 4) if imp else None,
            "pos": round(pos, 2) if pos else None}


def main(force: bool = False):
    if (K1.exists() or K3.exists()) and not force:
        raise SystemExit("群は保存済み（固定）。作り直すときは --force")
    s = service()
    days = query(s, {"startDate": (date.today() - timedelta(days=14)).isoformat(),
                     "endDate": date.today().isoformat(), "dimensions": ["date"], "rowLimit": 50})
    end = date.fromisoformat(days[-1]["keys"][0])
    start = end - timedelta(days=27)
    rows = hotel_rows(s, start.isoformat(), end.isoformat())
    top = rows[:60]
    for i, r in enumerate(top, 1):
        r["rank"] = i
    treat = [r for r in top if r["rank"] % 2 == 1]
    ctrl = [r for r in top if r["rank"] % 2 == 0]
    top_nos = {r["hotelNo"] for r in top}
    k3 = sorted([r for r in rows if r["hotelNo"] not in top_nos and r["pos"] and r["pos"] <= 10
                 and r["imp"] >= 10 and r["clk"] == 0], key=lambda r: (r["pos"], -r["imp"], r["hotelNo"]))
    for i, r in enumerate(k3, 1):
        r["rank"] = i
    meta = {"created": date.today().isoformat(), "gsc_window": [start.isoformat(), end.isoformat()],
            "order": "clk desc, imp desc, hotelNo asc (query-string URLs merged into the hotel)",
            "plan": "company/affiliate_growth_plan_20261203.md"}
    OUT.mkdir(parents=True, exist_ok=True)
    K1.write_text(json.dumps({**meta, "assign": "odd rank = treatment, even rank = control",
                              "baseline_28d": {"treatment": summary(treat), "control": summary(ctrl)},
                              "treatment": treat, "control": ctrl}, ensure_ascii=False, indent=1) + "\n")
    K3.write_text(json.dumps({**meta, "filter": "not in K1 top60, avg pos 1-10, imp>=10, clk 0",
                              "assign": "sorted by avg pos asc; odd = treatment, even = control",
                              "baseline_28d": {"treatment": summary(k3[0::2]), "control": summary(k3[1::2])},
                              "treatment": k3[0::2], "control": k3[1::2]}, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps({"window": meta["gsc_window"], "k1": {"t": summary(treat), "c": summary(ctrl)},
                      "k3": {"t": summary(k3[0::2]), "c": summary(k3[1::2])}}, ensure_ascii=False))


if __name__ == "__main__":
    main(force="--force" in sys.argv)
