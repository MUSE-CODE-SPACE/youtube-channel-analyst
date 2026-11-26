#!/usr/bin/env python3
"""studio_data.json → 지표 계산 + 자동 신호(signals) → report.md / summary.json

Usage: analyze.py DIR [--compare PREV_DIR] [--baseline DAY0_DIR]
  DIR/studio_data.json → DIR/report.md, DIR/summary.json
  --compare: 이전 분석 폴더(summary.json)와 최근 28일 지표를 비교해 '지난번 대비' 섹션을 맨 앞에 넣는다.
  --baseline: 실험 시작(Day 0) 폴더와 '전체 기간' 누적값을 빼서 Day 0 이후 실제로 늘어난 조회·구독을 낸다.
              28일 창은 주마다 겹쳐서 효과 판정이 흐려지므로, 실험 결과는 이 누적 차이로 본다.
"""
import json, os, re, sys

args = sys.argv[1:]
d_dir = args[0]
prev_dir = args[args.index("--compare") + 1] if "--compare" in args else None
base_dir = args[args.index("--baseline") + 1] if "--baseline" in args else None
data = json.load(open(os.path.join(d_dir, "studio_data.json"), encoding="utf-8"))
P = data["periods"]
RECENT = "4_weeks" if "4_weeks" in P else list(P)[-1]
LIFE = "lifetime" if "lifetime" in P else list(P)[0]

COLMAP = {  # Studio 열 이름(ko/en) → 키
    "조회수": "views", "Views": "views",
    "시청 시간(단위: 시간)": "watch_h", "Watch time (hours)": "watch_h",
    "구독자": "subs", "Subscribers": "subs",
    "썸네일 노출수": "impr", "Impressions": "impr",
    "썸네일 클릭률": "ctr", "Impressions click-through rate": "ctr",
    "평균 시청 지속 시간": "avd", "Average view duration": "avd",
    "평균 조회율": "avp", "Average percentage viewed": "avp",
}
SHORTS_NAMES = {"Shorts"}
LONG_NAMES = {"동영상", "Videos"}


def num(s):
    s = (s or "").strip().replace(",", "")
    if s in ("", "—", "-"):
        return None
    if re.fullmatch(r"\d+:\d\d(:\d\d)?", s):
        return sum(int(x) * 60 ** i for i, x in enumerate(reversed(s.split(":"))))
    s = s.rstrip("%")
    m = re.fullmatch(r"(-?[\d.]+)\s*(천|만|K|M)?", s)
    if not m:
        return None
    v = float(m.group(1))
    return v * {"천": 1e3, "만": 1e4, "K": 1e3, "M": 1e6}.get(m.group(2), 1)


def table(period, key):
    t = P.get(period, {}).get(key) or {}
    cols = [COLMAP.get(c, c) for c in t.get("columns", [])]
    out = []
    for r in t.get("rows", []):
        row = {"title": r["title"], "video_id": r.get("video_id")}
        for c, v in zip(cols, r["values"]):
            if c:
                row[c] = num(v)
        out.append(row)
    total = next((r for r in out if r["title"] in ("합계", "Total")), {})
    body = [r for r in out if r is not total]
    return total, body, t.get("period", "")


def pct(a, b):
    return 100.0 * a / b if a is not None and b else None


def f(v, nd=0, suf=""):
    if v is None:
        return "—"
    return (f"{v:,.{nd}f}" if nd else f"{v:,.0f}") + suf


empty = [f"{p}/{k}" for p, v in P.items() for k, t in v.items() if isinstance(t, dict) and not t.get("rows")]
if empty:
    print("⚠ 빈 표:", ", ".join(empty), "— Studio가 늦었습니다. collect를 다시 돌리세요.", file=sys.stderr)

summary, signals = {"channel": data.get("channel_name"), "channel_id": data["channel_id"],
                    "collected_at": data["collected_at"]}, []
md = [f"# 유튜브 채널 분석 — {data.get('channel_name') or data['channel_id']}",
      f"수집: {data['collected_at']} · 채널 ID `{data['channel_id']}`", ""]
if empty:
    md.append(f"> ⚠ 비어 있는 표: {', '.join(empty)} — 이 표에 기대는 숫자는 쓰지 말고 다시 수집하세요.\n")

# ── 1. 개요 + 쇼츠 vs 롱폼 ──
md.append("## 1. 개요와 쇼츠 vs 롱폼")
for period in (LIFE, RECENT):
    tot, rows, rng = table(period, "content_type")
    if not tot:
        continue
    md.append(f"\n### {('전체 기간' if period == 'lifetime' else '최근 28일' if period == '4_weeks' else period)} ({rng})")
    md.append(f"조회 {f(tot.get('views'))} · 시청 {f(tot.get('watch_h'), 1)}시간 · 구독 {f(tot.get('subs'), suf='명')}"
              f" · 노출 {f(tot.get('impr'))} · 클릭률 {f(tot.get('ctr'), 1, '%')}\n")
    md.append("| 유형 | 조회 | 조회 비중 | 구독 | 조회 1천당 구독 | 클릭률 |\n|---|---|---|---|---|---|")
    split = {}
    for r in rows:
        if not r.get("views") and not r.get("subs"):
            continue
        per_k = 1000.0 * (r.get("subs") or 0) / r["views"] if r.get("views") else None
        split[r["title"]] = {"views": r.get("views"), "subs": r.get("subs"), "subs_per_1k": per_k, "ctr": r.get("ctr")}
        md.append(f"| {r['title']} | {f(r.get('views'))} | {f(pct(r.get('views'), tot.get('views')), 1, '%')} | "
                  f"{f(r.get('subs'))} | {f(per_k, 2)} | {f(r.get('ctr'), 1, '%')} |")
    summary.setdefault("content_type", {})[period] = {"total": tot, "split": split, "range": rng}
    s = next((v for k, v in split.items() if k in SHORTS_NAMES), None)
    l = next((v for k, v in split.items() if k in LONG_NAMES), None)
    if period == LIFE and s and l and s["subs_per_1k"] and l["subs_per_1k"]:
        ratio = l["subs_per_1k"] / s["subs_per_1k"]
        if ratio >= 2:
            signals.append(f"롱폼 구독 전환이 쇼츠의 {ratio:.1f}배(조회 1천당 {l['subs_per_1k']:.1f} vs {s['subs_per_1k']:.1f}명). "
                           f"쇼츠는 노출용, 구독은 롱폼에서 나온다 → 쇼츠마다 관련 롱폼 연결 필수.")
        elif ratio <= 0.5:
            signals.append(f"쇼츠 구독 전환이 롱폼의 {1/ratio:.1f}배 — 쇼츠 중심 운영이 효율적.")

# ── 2. 유입 경로 변화 ──
md.append("\n## 2. 유입 경로 (전체 기간 → 최근 28일)")
lt, lrows, _ = table(LIFE, "traffic")
rt, rrows, _ = table(RECENT, "traffic")
lmap = {r["title"]: pct(r.get("views"), lt.get("views")) for r in lrows}
rmap = {r["title"]: pct(r.get("views"), rt.get("views")) for r in rrows}
md.append("| 유입 경로 | 전체 기간 | 최근 28일 | 변화 |\n|---|---|---|---|")
traffic = []
for name in sorted(set(lmap) | set(rmap), key=lambda k: -(rmap.get(k) or 0)):
    a, b = lmap.get(name), rmap.get(name)
    delta = (b or 0) - (a or 0)
    traffic.append({"source": name, "lifetime_pct": a, "recent_pct": b, "delta_pp": delta})
    if (a or 0) < 0.5 and (b or 0) < 0.5:
        continue
    md.append(f"| {name} | {f(a, 1, '%')} | {f(b, 1, '%')} | {delta:+.1f}%p |")
summary["traffic"] = traffic
for t in traffic:
    if t["delta_pp"] <= -15:
        signals.append(f"'{t['source']}' 유입이 {t['lifetime_pct']:.0f}% → {t['recent_pct'] or 0:.0f}%로 급감({t['delta_pp']:+.0f}%p).")
    elif t["delta_pp"] >= 15:
        signals.append(f"'{t['source']}' 유입이 {t['lifetime_pct'] or 0:.0f}% → {t['recent_pct']:.0f}%로 급증({t['delta_pp']:+.0f}%p) — 이 경로에 맞춘 제목·주제 강화.")
search_share = rmap.get("YouTube 검색") or rmap.get("YouTube search")
if search_share and search_share >= 35:
    signals.append(f"최근 조회의 {search_share:.0f}%가 검색 — 검색어(아래 3장)를 제목 앞부분에 넣는 SEO가 가장 큰 레버.")

# ── 3. 검색어 ──
md.append("\n## 3. 검색어 상위 (최근 28일 / 전체 기간)")
st_r = table(RECENT, "search_terms")[1][:20]
st_l = table(LIFE, "search_terms")[1][:20]
md.append("| # | 최근 28일 | 조회 | 전체 기간 | 조회 |\n|---|---|---|---|---|")
for i in range(max(len(st_r), len(st_l))):
    a = st_r[i] if i < len(st_r) else {}
    b = st_l[i] if i < len(st_l) else {}
    md.append(f"| {i+1} | {a.get('title', '')} | {f(a.get('views'))} | {b.get('title', '')} | {f(b.get('views'))} |")
summary["search_terms"] = {"recent": [(r["title"], r.get("views")) for r in st_r],
                           "lifetime": [(r["title"], r.get("views")) for r in st_l]}

# ── 4. 영상별 ──
def kind(title, avd):
    m = re.match(r"(\d+):(\d\d)(?::(\d\d))? ", title)
    sec = None
    if m:
        p = [int(x) for x in m.groups() if x is not None]
        sec = p[0] * 60 + p[1] if len(p) == 2 else p[0] * 3600 + p[1] * 60 + p[2]
    # 쇼츠 최대 길이 3분 기준 추정(정확한 합계는 1장의 콘텐츠 유형 표를 쓴다)
    return ("S" if sec is not None and sec <= 180 else "L"), sec


SH = data.get("shorts") or {}
SHORT_IDS = set(SH.get("ids") or []) if SH.get("complete") else None
_, vids_r, _ = table(RECENT, "videos")
_, vids_l, _ = table(LIFE, "videos")
for v in vids_r + vids_l:
    v["kind"], v["dur_s"] = kind(v["title"], v.get("avd"))
    if SHORT_IDS is not None and v.get("video_id"):  # Studio Shorts 탭 기준(정확)
        v["kind"] = "S" if v["video_id"] in SHORT_IDS else "L"
    v["clean_title"] = re.sub(r"^\d+:\d\d(:\d\d)? ", "", v["title"]).replace("|", "/")

md.append("\n## 4. 영상별")
md.append("\n### 최근 28일 조회 상위 10\n| 유형 | 제목 | 조회 | 구독 | 클릭률 | 평균 조회율 |\n|---|---|---|---|---|---|")
for v in vids_r[:10]:
    md.append(f"| {'쇼츠' if v['kind'] == 'S' else '롱폼'} | {v['clean_title'][:48]} | {f(v.get('views'))} | {f(v.get('subs'))} | {f(v.get('ctr'), 1, '%')} | {f(v.get('avp'), 1, '%')} |")

conv = sorted([v for v in vids_l if (v.get("views") or 0) >= 100 and v.get("subs")],
              key=lambda v: -(v["subs"] / v["views"]))[:8]
md.append("\n### 구독 전환 상위 (전체 기간, 조회 100회 이상)\n| 유형 | 제목 | 조회 | 구독 | 1천당 구독 |\n|---|---|---|---|---|")
for v in conv:
    md.append(f"| {'쇼츠' if v['kind'] == 'S' else '롱폼'} | {v['clean_title'][:48]} | {f(v['views'])} | {f(v['subs'])} | {1000 * v['subs'] / v['views']:.1f} |")

# 썸네일 후보는 '최근 28일' 노출로 고른다. 전체 기간 노출이 많아도 지금 노출이 끊긴 오래된 영상은
# 썸네일·제목을 바꿔도 다시 보여 줄 기회가 거의 없다(2026-10~11 실험: 노출이 죽은 영상 4편 교체 → 변화 없음).
ch_ctr = (summary.get("content_type", {}).get(RECENT, {}).get("total") or {}).get("ctr") \
    or (summary.get("content_type", {}).get(LIFE, {}).get("total") or {}).get("ctr")
thumb = sorted([v for v in vids_r if v["kind"] == "L" and (v.get("impr") or 0) >= 1000 and v.get("ctr") is not None and ch_ctr and v["ctr"] < ch_ctr * 0.7],
               key=lambda v: -(v.get("impr") or 0))[:8]
if thumb:
    md.append(f"\n### 썸네일·제목 교체 후보 (최근 28일 노출 1천↑, 클릭률이 채널 평균 {ch_ctr:.1f}%의 70% 미만)\n| 제목 | 28일 노출 | 클릭률 |\n|---|---|---|")
    for v in thumb:
        md.append(f"| {v['clean_title'][:56]} | {f(v['impr'])} | {f(v['ctr'], 1, '%')} |")
    signals.append(f"지금 노출되는데 클릭률이 낮은 롱폼 {len(thumb)}개 — 썸네일·제목 교체 후보(4장 표).")
else:
    md.append("\n### 썸네일·제목 교체 후보\n- 최근 28일 노출 1천↑ 중 클릭률 낮은 롱폼 없음. 노출이 끊긴 오래된 영상은 교체해도 효과가 거의 없으니 새 영상에 힘을 쓴다.")

ret = sorted([v for v in vids_l if v["kind"] == "L" and (v.get("views") or 0) >= 50 and v.get("avp") is not None], key=lambda v: -v["avp"])[:5]
if ret:
    md.append("\n### 롱폼 평균 조회율 상위\n| 제목 | 길이 | 평균 조회율 | 조회 |\n|---|---|---|---|")
    for v in ret:
        md.append(f"| {v['clean_title'][:52]} | {v['title'].split(' ')[0]} | {f(v['avp'], 1, '%')} | {f(v['views'])} |")

# 다음 영상 추천 전에 '이미 만든 주제인지' 확인할 목록(전체 기간 조회 상위 50 — 그 밖의 영상은 채널 페이지 검색으로 확인)
summary["catalog"] = [{"video_id": v["video_id"], "title": v["clean_title"], "kind": v["kind"], "views": v.get("views")} for v in vids_l]
md.append("\n### 이미 있는 영상 (다음 영상 추천 전 중복 확인용, 전체 기간 조회 상위 50)")
md.append(", ".join(f"[{'S' if v['kind'] == 'S' else 'L'}] {v['clean_title'][:40]}" for v in vids_l))

summary["videos_recent_top"] = [{k: v.get(k) for k in ("video_id", "clean_title", "kind", "views", "subs", "ctr", "avp", "impr")} for v in vids_r[:15]]
summary["conversion_top"] = [{k: v.get(k) for k in ("video_id", "clean_title", "kind", "views", "subs")} for v in conv]
summary["thumbnail_candidates"] = [{k: v.get(k) for k in ("video_id", "clean_title", "impr", "ctr")} for v in thumb]

# ── 5. 시청자 국가 ──
ct, crow, _ = table(LIFE, "country")
if crow:
    top = crow[0]
    share = pct(top.get("views"), ct.get("views"))
    md.append(f"\n## 5. 시청자 국가\n상위: " + ", ".join(f"{r['title']} {f(pct(r.get('views'), ct.get('views')), 1, '%')}" for r in crow[:5]))
    summary["country_top"] = [(r["title"], pct(r.get("views"), ct.get("views"))) for r in crow[:5]]

if prev_dir:
    prev = json.load(open(os.path.join(prev_dir, "summary.json"), encoding="utf-8"))
    pc = prev.get("content_type", {}).get(RECENT, {})
    cc = summary.get("content_type", {}).get(RECENT, {})
    rows = ["## 0. 지난번 대비 (최근 28일 창 기준)",
            f"이전 수집 {prev.get('collected_at')} ({pc.get('range', '')}) → 이번 {data['collected_at']} ({cc.get('range', '')})", "",
            "| 지표 | 이전 | 이번 | 변화 |", "|---|---|---|---|"]
    def delta_row(label, a, b, nd=0, suf=""):
        if a is None and b is None:
            return
        ch = "—" if a is None or b is None else (f"{b - a:+,.{nd}f}{suf}" + (f" ({(b - a) / a * 100:+.0f}%)" if a else ""))
        rows.append(f"| {label} | {f(a, nd, suf)} | {f(b, nd, suf)} | {ch} |")
    pt, ct = pc.get("total", {}), cc.get("total", {})
    delta_row("조회", pt.get("views"), ct.get("views"))
    delta_row("구독", pt.get("subs"), ct.get("subs"))
    delta_row("시청 시간(h)", pt.get("watch_h"), ct.get("watch_h"), 1)
    delta_row("노출", pt.get("impr"), ct.get("impr"))
    delta_row("클릭률", pt.get("ctr"), ct.get("ctr"), 1, "%")
    for name in sorted(set(pc.get("split", {})) | set(cc.get("split", {}))):
        a, b = pc.get("split", {}).get(name, {}), cc.get("split", {}).get(name, {})
        delta_row(f"{name} 조회", a.get("views"), b.get("views"))
        delta_row(f"{name} 1천당 구독", a.get("subs_per_1k"), b.get("subs_per_1k"), 2)
    ptr = {t["source"]: t.get("recent_pct") for t in prev.get("traffic", [])}
    for t in summary.get("traffic", []):
        if (t.get("recent_pct") or 0) >= 5 or (ptr.get(t["source"]) or 0) >= 5:
            delta_row(f"유입 · {t['source']}", ptr.get(t["source"]), t.get("recent_pct"), 1, "%")
    old_terms = {k for k, _ in prev.get("search_terms", {}).get("recent", [])}
    new_terms = [k for k, _ in summary.get("search_terms", {}).get("recent", []) if k not in old_terms]
    rows.append("\n새로 상위 20에 든 검색어: " + (", ".join(new_terms[:10]) if new_terms else "없음"))
    md.insert(3, "\n".join(rows) + "\n")
    summary["compared_with"] = prev.get("collected_at")

if base_dir:
    base = json.load(open(os.path.join(base_dir, "summary.json"), encoding="utf-8"))
    b = base.get("content_type", {}).get("lifetime", {})
    c = summary.get("content_type", {}).get(LIFE, {})
    if not (b.get("total") and c.get("total")):
        md.insert(3, "## Day 0 이후 누적\n- 두 폴더 중 하나에 '전체 기간' 콘텐츠 유형 표가 없어 계산할 수 없습니다(다시 collect).\n")
    else:
        bt, ctot = b["total"], c["total"]
        rows = ["## Day 0 이후 누적 (전체 기간 값의 차이)",
                f"Day 0 {base.get('collected_at')} ({b.get('range', '')}) → 이번 {data['collected_at']} ({c.get('range', '')})", "",
                "| 지표 | Day 0 누적 | 지금 누적 | Day 0 이후 |", "|---|---|---|---|"]
        for label, k, nd in (("구독", "subs", 0), ("조회", "views", 0), ("시청 시간(h)", "watch_h", 1), ("노출", "impr", 0)):
            if bt.get(k) is not None and ctot.get(k) is not None:
                rows.append(f"| {label} | {f(bt[k], nd)} | {f(ctot[k], nd)} | {ctot[k] - bt[k]:+,.{nd}f} |")
        gained = {}
        for name in sorted(set(b.get("split", {})) | set(c.get("split", {}))):
            x, y = b.get("split", {}).get(name, {}), c.get("split", {}).get(name, {})
            dv = (y.get("views") or 0) - (x.get("views") or 0)
            ds = (y.get("subs") or 0) - (x.get("subs") or 0)
            if dv or ds:
                gained[name] = {"views": dv, "subs": ds, "subs_per_1k": 1000.0 * ds / dv if dv > 0 else None}
                rows.append(f"| {name} 조회 · 구독 | | | {dv:+,.0f}회 · {ds:+,.0f}명" + (f" (1천당 {1000.0 * ds / dv:.2f})" if dv > 0 else "") + " |")
        md.insert(3, "\n".join(rows) + "\n")
        summary["since_baseline"] = {"baseline_at": base.get("collected_at"), "total": {k: (ctot.get(k) or 0) - (bt.get(k) or 0) for k in ("subs", "views", "watch_h", "impr")},
                                     "split": gained}

md.insert(3, "## 자동 신호\n" + ("\n".join(f"- {s}" for s in signals) if signals else "- (특이 신호 없음)") + "\n")
summary["signals"] = signals
open(os.path.join(d_dir, "report.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
json.dump(summary, open(os.path.join(d_dir, "summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(os.path.join(d_dir, "report.md"))
