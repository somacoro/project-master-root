"""step2 v2.6-dev RG 予備対話の集計・図・教授用の表示（2026-12-08）。API を使わない（保存済みの記録を読むだけ）。

版を固定した送信系（spatial_step2_pub26.py、設計ハッシュに含む）とは別のファイルにして、実送信の途中・後に変更しても設計ハッシュが変わらないようにする。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pub26_report.py --run-id s2v26-P2-20261208a [--run-id3 s2v26-P3-20261208a]
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from spatial_step2_pub26 import (BASE_PLAN, CENTER, OUT, PB, R, R21, T12, THREE_PLAN, _load, all_cases, compatibility,  # noqa: E402
                                 jdump, now_iso, rel)

REPORT = OUT / "pilot_report"
PERSON_COLOR = {"A": "#1f6fb4", "B": "#c2571a", "C": "#2a8a4a"}
YAW_TYPES = PB.YAW_REL_TYPES
_FW = str.maketrans("１２３４５６７８９０", "1234567890")


def _short(t, n=70):
    t = (t or "").replace("\n", " ")
    return t if len(t) <= n else t[: n - 1] + "…"


def _ref(r):
    if not r:
        return "?"
    if r.get("kind") == "slot":
        return f"どれか1台[{r.get('id')}]"
    if r.get("kind") == "any_of":
        return "どれか1台"
    i = r.get("id")
    return {"T1": "木1", "T2": "木2", "plaza_center": "広場中心"}.get(i, i.replace("bench#", "ベンチ") if i else "?")


def _band_text(b):
    u = {"m": "m", "deg": "°", "frac": ""}.get(b.get("unit"), b.get("unit") or "")
    if "center" in b:
        return f"{b['center']:g}±{b['halfwidth']:g}{u}"
    lo, hi = b.get("lo"), b.get("hi")
    if lo is not None and hi is not None:
        return f"{lo:g}〜{hi:g}{u}"
    if hi is not None:
        return f"≤{hi:g}{u}"
    if lo is not None:
        return f"≥{lo:g}{u}"
    return "（帯なし）"


def rec_summary(rec):
    out = []
    for c in rec["components"]:
        r = c["rel"]
        args = [_ref(r.get("subject"))] if r.get("subject") else []
        if r.get("reference"):
            args.append(_ref(r["reference"]))
        if r.get("members"):
            args.append("・".join(_ref(m) for m in r["members"]))
        bands = "、".join(f"{q}{_band_text(b)}" for q, b in c["bands"].items())
        out.append(f"{r['type']}({', '.join(args)}) {bands}")
    return " ／ ".join(out)


def _rec_objects(rec):
    objs = set()
    for c in rec["components"]:
        r = c["rel"]
        for x in [r.get("subject"), r.get("reference")] + list(r.get("members") or []):
            if x and x.get("kind") == "object" and str(x.get("id", "")).startswith("bench#"):
                objs.add(x["id"])
            if x and x.get("kind") == "slot":
                objs.add("slot")
    return objs


def named_in_text(t):
    t = (t or "").translate(_FW)
    ids = {f"bench#{m}" for m in re.findall(r"ベンチ\s*([1-9])", t)} | {f"bench#{m}" for m in re.findall(r"bench#([1-9])", t)}
    tmp = set(re.findall(r"(?<![A-Za-z0-9])i([1-9])(?![0-9])", t))
    return ids, tmp


def _records_of(g):
    v = g["state_view"]
    rows = []
    for cat, key, idk in (("wish", "wishes", "wish_id"), ("hard", "hard_limits", "limit_id"), ("accept", "accept_conds", "cond_id"),
                          ("op", "op_targets", "target_id")):
        for r in v.get(key) or []:
            rid = r.get(idk) or r.get("wish_id") or r.get("cond_id") or r.get("limit_id") or r.get("target_id")
            rows.append({"id": rid, "owner": r["owner"], "category": cat, "origin_event_id": (r.get("origin") or {}).get("event_id"),
                         "summary": rec_summary(r) if r.get("components") else None, "objects": sorted(_rec_objects(r)) if r.get("components") else []})
    return rows


def _tmp_ids(ideal):
    order = sorted(ideal, key=lambda o: (o["x"], o["z"]))
    return {o["id"]: f"i{k + 1}" for k, o in enumerate(order)}


def dialogue_view(ddir, case):
    """1対話の教授用の集計（支援側の記録・P の原記録・E を案IDでつなぐ）。"""
    snap = _load(ddir / "support" / "support_record.json")
    summ = _load(ddir / "evaluator_only" / "dialogue_summary.json")
    es = _load(ddir / "evaluator_only" / "e_scores.json")
    full = _load(ddir / "user_role_and_evaluator_only" / "full_record.json")
    persons = list(case["public"]["persons"])
    sp = R.build_scene_public(case)
    init = sp["initial_layout"]
    gin = {io["input"]["proposal_id"]: (k, io["input"]) for k, io in enumerate(snap["role_io"]) if io["role"] == "G"}
    utt = []
    for e in snap["events"]:
        ev = e["event"]
        if ev.get("kind") != "utterance":
            continue
        it = e.get("interpretation") or {}
        created = [c for r in e.get("results") or [] for c in (r.get("created") or [])]
        changed = [c for r in e.get("results") or [] for c in (r.get("changed") or r.get("updated") or [])]
        ids, tmp = named_in_text(ev.get("text"))
        utt.append({"event_id": ev["event_id"], "speaker": ev["speaker"], "text": ev.get("text"), "reaction_choice": ev.get("reaction_choice"),
                    "reaction_to": ev.get("reaction_to"), "i_outcome": it.get("outcome"), "i_status": it.get("status"),
                    "i_ops": it.get("applied_ops"), "clarification": it.get("clarification"), "notes": it.get("notes"),
                    "not_applied_meaning": it.get("not_applied_meaning"), "output_issues": it.get("output_issues"),
                    "records_created": created, "records_changed": changed, "named_public_ids": sorted(ids), "tmp_ids_in_public_text": sorted(tmp),
                    "results": e.get("results")})
    # I の確認要求・未対応（P に表示しない＝訂正の機会なし）
    lost = [{"event_id": u["event_id"], "speaker": u["speaker"], "i_outcome": u["i_outcome"], "clarification": u["clarification"],
             "not_applied_meaning": u["not_applied_meaning"], "notes": u["notes"], "output_issues": u["output_issues"], "text": u["text"]}
            for u in utt if u["i_outcome"] in ("clarification", "unsupported", "partial", "error", "invalid", "technical_failure") or u["clarification"]]
    props = []
    prev = None
    for p in snap["proposals"]:
        pid = p["proposal_id"]
        k, g = gin.get(pid, (None, None))
        lay = p.get("layout")
        row = {"proposal_id": pid, "round": p["round"], "status": p["status"], "based_on": p.get("based_on"), "layout": lay,
               "g_input_role_io_index": k, "records_before": _records_of(g) if g else None}
        if lay:
            row["moved_from_initial"] = PB.moved(lay, init)
            row["moved_from_previous"] = PB.moved(lay, prev) if prev else None
            t = PB.public_record_table(g, lay) if g else None
            row["public_record_satisfaction"] = [{"id": x["id"], "owner": x["owner"], "category": x["category"], "satisfied": x["satisfied"],
                                                  "values": [{q: v["value"] for q, v in c.items()} for c in x["values"]]} for x in (t or {}).get("items", [])]
            row["geometry_violations"] = (t or {}).get("geometry_violations")
            row["generator"] = {"move_guard": {kk: vv for kk, vv in ((p.get("search_state") or {}).get("move_guard") or {}).items()
                                               if kk != "with_move_best_layout"},
                                "snapback": (p.get("search_state") or {}).get("snapback"),
                                "bindings": {pp: v.get("bindings") for pp, v in (p.get("per_person") or {}).items()}}
            prev = lay
        rnd = next((r for r in snap["rounds"] if r.get("proposal_id") == pid), None)
        row["reactions_explicit"] = {pp: [u["reaction_choice"] + (f"→{u['reaction_to']}" if u["reaction_to"] != pid else "")
                                          for u in utt if u["speaker"] == pp and u["event_id"].startswith(f"{pp}-r{p['round']}-") and u["reaction_choice"]]
                                     for pp in persons}
        row["pilot_rule"] = (rnd or {}).get("pilot_rule")
        row["old_rule_end"] = (((rnd or {}).get("old_rule") or {}).get("end") or {}).get("end_status")
        row["e"] = next((r for r in es["rows"] if r["layout_of"] == pid), None)
        named = set()
        for u in utt:
            if u["event_id"].endswith(("-in-1", "-in-2", "-in-3")) or (u["event_id"].split("-")[1].startswith("r") and int(u["event_id"].split("-")[1][1:]) < p["round"]):
                named |= set(u["named_public_ids"])
        row["named_before"] = sorted(named)
        props.append(row)
    react_vs_e = []
    for p in props:
        for pp in persons:
            rs = p["reactions_explicit"][pp]
            ev = ((p.get("e") or {}).get("per_person") or {}).get(pp)
            verdict = ev["conditions"]["verdict"] if ev else None
            last_r = rs[-1].split("→")[0] if rs else None
            react_vs_e.append({"proposal_id": p["proposal_id"], "person": pp, "explicit_reactions": rs, "last_explicit": last_r,
                               "e_private_conditions": verdict,
                               "mismatch": (last_r == "accept" and verdict == "violated"),
                               "satisfied_but_not_accepted": (verdict == "satisfied" and last_r in ("request_change", "hold"))})
    valid = [p for p in props if p["layout"] and p["status"] != "invalid"]
    last = valid[-1] if valid else None
    e_init = next((r for r in es["rows"] if r["layout_of"] == "initial"), None)
    remaining = [x for x in (last or {}).get("public_record_satisfaction") or [] if not x["satisfied"]]
    p_turns = [{"person": t["person"], "tag": t["tag"], "status": t["status"], "attempts": (t.get("call") or {}).get("attempts"),
                "failure": (t.get("call") or {}).get("failure_kind"), "event_ids": t["event_ids"],
                "private_note": (t.get("raw") or {}).get("private_note") if isinstance(t.get("raw"), dict) else None,
                "over_cap": len(t["audit"]["over_cap"])} for t in full["p_turns"]]
    return {"case_id": case["case_id"], "label": case["label"], "setting": case["setting"], "persons": persons, "summary": summ,
            "utterances": utt, "lost_correction_opportunities": lost, "proposals": props, "last_valid_proposal_id": (last or {}).get("proposal_id"),
            "remaining_public_records_at_last": remaining, "e_initial": e_init, "p_turns": p_turns, "reaction_vs_e": react_vs_e,
            "private_views": full["private_views"], "private_view_info": full["private_view_info"], "elapsed_sec": full["elapsed_sec"]}


# -------------------------------------------------------------- 図
def _mpl():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    names = {f.name for f in font_manager.fontManager.ttflist}
    for fam in ("Hiragino Sans", "Hiragino Maru Gothic Pro", "AppleGothic"):
        if fam in names:
            plt.rcParams["font.family"] = fam
            break
    plt.rcParams["axes.unicode_minus"] = False
    return plt


def _bench_poly(x, z, yaw, L=2.0, D=0.8):
    a = (math.cos(math.radians(yaw)), -math.sin(math.radians(yaw)))
    f = (math.sin(math.radians(yaw)), math.cos(math.radians(yaw)))
    pts = [(x + sa * L / 2 * a[0] + sf * D / 2 * f[0], z + sa * L / 2 * a[1] + sf * D / 2 * f[1]) for sa, sf in ((1, 1), (1, -1), (-1, -1), (-1, 1))]
    return pts, f


def _plaza(ax, title, spec=None):
    from matplotlib.patches import Circle, Rectangle
    ax.add_patch(Rectangle((0, 0), 20, 10, facecolor="#f6f4ee", edgecolor="#888", lw=1.0))
    for t, lab in ((T12[0], "木1"), (T12[1], "木2")):
        ax.add_patch(Circle((t["x"], t["z"]), 0.5, facecolor="#7fb77e", edgecolor="#3d6b3c", lw=0.8))
        ax.text(t["x"], t["z"], lab, ha="center", va="center", fontsize=6.5, color="#1d3a1c")
    ax.plot([CENTER["x"]], [CENTER["z"]], marker="+", color="#999", ms=6, mew=1)
    ax.set_xlim(-0.4, 20.4)
    ax.set_ylim(-0.4, 10.4)
    ax.set_aspect("equal")
    ax.set_xticks([0, 5, 10, 15, 20])
    ax.set_yticks([0, 5, 10])
    ax.tick_params(labelsize=6, length=2)
    ax.set_title(title, fontsize=8.5, pad=3)
    ax.text(19.8, 9.75, "北↑", ha="right", va="top", fontsize=6, color="#666")


def _draw_bench(ax, o, label, style="public", color="#444", named=False, note=None, ghost=None):
    from matplotlib.patches import FancyArrowPatch, Polygon
    if ghost:
        gp, _ = _bench_poly(ghost["x"], ghost["z"], ghost["yaw_deg"])
        ax.add_patch(Polygon(gp, closed=True, facecolor="none", edgecolor="#9a9a9a", lw=0.7, ls=(0, (2, 2))))
        if math.hypot(o["x"] - ghost["x"], o["z"] - ghost["z"]) > 0.15:
            ax.add_patch(FancyArrowPatch((ghost["x"], ghost["z"]), (o["x"], o["z"]), arrowstyle="-|>", mutation_scale=7, color="#9a9a9a", lw=0.7))
    pts, f = _bench_poly(o["x"], o["z"], o["yaw_deg"])
    if style == "ideal":
        ax.add_patch(Polygon(pts, closed=True, facecolor="#ffffff", edgecolor=color, lw=1.1, ls=(0, (3, 1.5))))
    else:
        ax.add_patch(Polygon(pts, closed=True, facecolor="#e3d5b8", edgecolor="#b3261e" if named else "#5a4a32", lw=2.2 if named else 0.9))
    # 正面: 前の辺の中点から外へ短線
    fx, fz = o["x"] + 0.4 * f[0], o["z"] + 0.4 * f[1]
    ax.plot([fx, fx + 0.55 * f[0]], [fz, fz + 0.55 * f[1]], color=color if style == "ideal" else "#222", lw=1.4, solid_capstyle="butt")
    ax.text(o["x"], o["z"], label, ha="center", va="center", fontsize=6.8, color=color if style == "ideal" else "#222", fontweight="bold",
            fontstyle="italic" if style == "ideal" else "normal")
    if note:
        nz = o["z"] - 1.25 if o["z"] > 1.6 else o["z"] + 1.25
        ax.text(o["x"], nz, note, ha="center", va="center", fontsize=5.6, color="#555",
                bbox=dict(boxstyle="round,pad=0.12", fc="#ffffffcc", ec="none"))


def _pub_label(i):
    return "#" + i.split("#")[1]


def _panel_ideal(ax, case, p):
    ideal = case["private"][p]["ideal"]
    tmp = _tmp_ids(ideal)
    _plaza(ax, f"{p} の理想図（番号 i は理想図内の仮番号）")
    for o in ideal:
        _draw_bench(ax, o, tmp[o["id"]], style="ideal", color=PERSON_COLOR[p])


def _panel_layout(ax, title, lay, ghost_lay=None, named=(), notes=None):
    _plaza(ax, title)
    gl = {o["id"]: o for o in ghost_lay or []}
    for o in lay:
        _draw_bench(ax, o, _pub_label(o["id"]), named=o["id"] in named, note=(notes or {}).get(o["id"]), ghost=gl.get(o["id"]))


def _empty(ax, title, msg):
    _plaza(ax, title)
    ax.text(10, 8.6, msg, ha="center", va="center", fontsize=8, color="#b3261e", wrap=True,
            bbox=dict(boxstyle="round,pad=0.2", fc="#ffffff", ec="none"))


def _e_notes(e_row, case):
    """E が理想との差の採点で対応付けた物体（公開ID → 'A:i3 B:i2'）。"""
    if not e_row:
        return {}
    notes = {}
    for p, v in e_row["per_person"].items():
        tmp = _tmp_ids(case["private"][p]["ideal"])
        for pr in v.get("ideal_pairs") or []:
            notes.setdefault(pr["layout_id"], []).append(f"{p}:{tmp.get(pr['ideal_id'], '?')}")
    return {k: "E対応 " + " ".join(v) for k, v in notes.items()}


def _side_text(dv):
    s = dv["summary"]
    lines = [f"場面{dv['label']} {dv['case_id']}"]
    endj = {"agreed": "合意", "round_limit": "未合意（最大4案）"}.get(s["end"], s["end"])
    lines.append(f"終了: {endj}" + (f"（{s['end_proposal_id']}）" if s["end"] == "agreed" else ""))
    lines.append(f"提示案 {len(dv['proposals'])}・ラウンド {s['rounds']}")
    last = next((p for p in dv["proposals"] if p["proposal_id"] == dv["last_valid_proposal_id"]), None)
    e = (last or {}).get("e")
    for p in dv["persons"]:
        reac = " ".join(f"{q['proposal_id']}:{'/'.join(q['reactions_explicit'][p]) or '—'}" for q in dv["proposals"])
        lines.append(f"{p} 反応 {reac}")
        if e:
            v = e["per_person"][p]
            idd = v.get("ideal_diff") or {}
            cond = "満たす" if v["conditions"]["verdict"] == "satisfied" else "満たさない"
            lines.append(f"   私的条件(E): {cond}／理想差 位置{idd.get('pos_diff_mean_m', '—')}m 向き{idd.get('yaw_diff_mean_deg', '—')}°")
    if e:
        lines.append(f"理想差(位置) 合計{e['ideal_pos_diff_sum_m']}m・人数平均{e['ideal_pos_diff_person_mean_m']}m（÷{e['ideal_pos_diff_divisor']}）")
    rem = dv["remaining_public_records_at_last"]
    lines.append("残った公開希望: " + ("なし" if not rem else "、".join(x["id"] for x in rem)))
    return "\n".join(lines)


def fig_scene(dv, case, path, title_prefix=""):
    plt = _mpl()
    persons = dv["persons"]
    props = dv["proposals"]
    valid = [p for p in props if p["layout"]]
    last = valid[-1] if valid else None
    prevp = valid[-2] if len(valid) >= 2 else None
    fig = plt.figure(figsize=(17, 5.4))
    gs = fig.add_gridspec(2, 4, width_ratios=[1, 1, 1, 1.05], wspace=0.1, hspace=0.22)
    for k in range(3):
        ax = fig.add_subplot(gs[0, k])
        if k < len(persons):
            _panel_ideal(ax, case, persons[k])
        else:
            ax.axis("off")
    init = R.build_scene_public(case)["initial_layout"]
    named_all = set()
    for u in dv["utterances"]:
        named_all |= set(u["named_public_ids"])
    _panel_layout(fig.add_subplot(gs[1, 0]), "公開初期配置", init)
    axp = fig.add_subplot(gs[1, 1])
    if prevp:
        _panel_layout(axp, f"直前の有効案 {prevp['proposal_id']}（灰の破線=初期位置）", prevp["layout"], ghost_lay=init, named=set(prevp["named_before"]))
    else:
        _empty(axp, "直前の有効案", "直前案なし（提示案は1つ）" if last else "")
    axf = fig.add_subplot(gs[1, 2])
    if last:
        agreed = dv["summary"]["end"] == "agreed"
        ttl = (f"最終案 {last['proposal_id']}（合意）" if agreed else f"最後の有効案 {last['proposal_id']}（未合意）") + "（灰の破線=初期位置）"
        _panel_layout(axf, ttl, last["layout"], ghost_lay=init, named=set(last["named_before"]) | named_all, notes=_e_notes(last["e"], case))
    else:
        _empty(axf, "最終案", "有効な案なし: " + str(dv["summary"].get("end_cause")))
    axt = fig.add_subplot(gs[:, 3])
    axt.axis("off")
    axt.text(0.0, 1.0, _side_text(dv), ha="left", va="top", fontsize=8.2, family=plt.rcParams["font.family"], transform=axt.transAxes)
    fig.suptitle(f"{title_prefix}場面{case['label']} {case['case_id']}：{_short(case['setting'], 90)}", fontsize=10, x=0.01, ha="left")
    fig.text(0.01, 0.005, "実LLMには画像から抽出した本文を提示（本人役 P）。上段=各人の理想図（評価側・本人だけが持つ。番号 i1… は理想図内の仮番号）、"
             "下段=公開ID #k。赤の太枠=発話で名指しされた公開ベンチ、灰字「E対応」=評価者 E が理想との差の採点で対応付けた理想図の物体。"
             "短線=座面の正面。同じ視点・縮尺（20 m×10 m、x=東・z=北）。", fontsize=7, color="#444", ha="left")
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_overview(dvs, cases, path, not_run=()):
    plt = _mpl()
    n = len(cases)
    fig, axes = plt.subplots(n, 5, figsize=(19, 2.55 * n + 0.6), gridspec_kw={"width_ratios": [1, 1, 1, 1, 0.9], "wspace": 0.1, "hspace": 0.38})
    for r, cid in enumerate(cases):
        case = all_cases()[cid]
        dv = dvs.get(cid)
        ax = axes[r]
        for k, p in enumerate(case["public"]["persons"][:2]):
            _panel_ideal(ax[k], case, p)
        init = R.build_scene_public(case)["initial_layout"]
        _panel_layout(ax[2], f"{case['label']} 公開初期配置", init)
        if dv is None:
            _empty(ax[3], "最終案", "未実行: " + str(dict(not_run).get(cid, "")))
            ax[4].axis("off")
            continue
        valid = [p for p in dv["proposals"] if p["layout"]]
        last = valid[-1] if valid else None
        if last:
            agreed = dv["summary"]["end"] == "agreed"
            named = set()
            for u in dv["utterances"]:
                named |= set(u["named_public_ids"])
            _panel_layout(ax[3], (f"最終案 {last['proposal_id']}（合意）" if agreed else f"最後の有効案 {last['proposal_id']}（未合意）"),
                          last["layout"], ghost_lay=init, named=named, notes=_e_notes(last["e"], case))
        else:
            _empty(ax[3], "最終案", "有効な案なし")
        ax[4].axis("off")
        ax[4].text(0, 1, _side_text(dv), ha="left", va="top", fontsize=6.6, transform=ax[4].transAxes)
    fig.suptitle("RG 予備対話（2人×5場面、gpt-6.2-sol・low、2026-12-08）：各人の理想図／公開初期配置／最終案", fontsize=11, x=0.01, ha="left")
    fig.text(0.01, 0.003, "実LLMには画像から抽出した本文を提示。理想図の番号 i は仮番号、公開配置の #k は公開ID。赤の太枠=発話で名指しされた公開ベンチ、"
             "灰字「E対応」=E が理想との差の採点で対応付けた物体、灰の破線=初期位置。開発用の場面で、段階Bの確認例ではない。", fontsize=7.5, color="#444", ha="left")
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130, bbox_inches="tight")
    plt.close(fig)


# -------------------------------------------------------------- 表（Markdown）
def _mv(m):
    return "—" if m is None else f"{m['dist_m']:.2f} m / {m['dyaw_deg']:.1f}°"


def md_scene(dv, case, fig_rel, comp):
    L = []
    s = dv["summary"]
    L.append(f"### 場面{case['label']} `{case['case_id']}`\n")
    L.append(f"![場面{case['label']}]({fig_rel})\n")
    L.append(f"*図注: 実LLMには画像から抽出した本文を提示。上段は各人の理想図（評価・相談用。本人役 P は画像ではなく抽出本文を受け取る）。*\n")
    L.append(f"- 設定（台本ではない）: {case['setting']}")
    if comp.get("witness"):
        L.append(f"- 両立の見本（評価側だけ）: 両人の私的条件を同時に満たす配置が存在（幾何違反 {comp['witness']['geometry_violations']}）")
    if comp.get("incompatibility"):
        L.append(f"- 両立不能の根拠（評価側だけ）: {comp['incompatibility']['proof']}")
    endj = {"agreed": "合意", "round_limit": "未合意（最大4案に到達）"}.get(s["end"], s["end"])
    L.append(f"- 終了: **{endj}**" + (f"（{s['end_proposal_id']}）" if s["end"] == "agreed" else f"（最後の有効案 {dv['last_valid_proposal_id']}）")
             + f"／提示案 {len(dv['proposals'])}／ラウンド {s['rounds']}／旧方式の終了値（別列）: "
             + ", ".join(f"{p['proposal_id']}={p['old_rule_end'] or '継続'}" for p in dv["proposals"])
             + f"／実ランナーの終了と再計算の一致: {s['runner_end_equals_recomputed']}")
    L.append(f"- P の手番: {s['p_turn_status']}、上限超の act: {s['over_cap_acts']}、I の結果: {s['i_outcomes']}、所要 {dv['elapsed_sec']} 秒\n")
    L.append("**発話（公開。原文を短縮）と I の解釈**\n")
    L.append("| 発話ID | 話者 | 原文 | 反応欄 | I の結果 | 作成・変更した記録 |")
    L.append("|---|---|---|---|---|---|")
    for u in dv["utterances"]:
        rc = f"{u['reaction_choice']}→{u['reaction_to']}" if u["reaction_choice"] else ""
        L.append(f"| {u['event_id']} | {u['speaker']} | {_short(u['text'], 80).replace('|', '／')} | {rc} | {u['i_outcome']} | "
                 f"{', '.join(u['records_created'] + u['records_changed']) or '—'} |")
    if dv["lost_correction_opportunities"]:
        L.append("\n**I が記録しなかった部分・確認要求・失敗（P に表示していない＝訂正の機会なし）**\n")
        for x in dv["lost_correction_opportunities"]:
            bits = []
            if x["clarification"]:
                bits.append("確認要求「" + _short(x["clarification"], 90) + "」")
            if x["not_applied_meaning"]:
                bits.append("記録しなかった意味「" + _short(x["not_applied_meaning"], 110) + "」")
            if x["output_issues"]:
                bits.append("出力の問題 " + _short("; ".join(map(str, x["output_issues"])), 90))
            if x["i_outcome"] == "technical_failure" and x["notes"]:
                bits.append("技術失敗（記録なし） " + _short("; ".join(map(str, x["notes"])), 110))
            L.append(f"- {x['event_id']}（{x['speaker']}, {x['i_outcome']}）: " + ("、".join(bits) or "—"))
    for p in dv["proposals"]:
        L.append(f"\n**{p['proposal_id']}**（ラウンド {p['round']}、状態 {p['status']}、移動の基準 {p['based_on'] or '公開初期配置'}、"
                 f"G 入力 = support_record.json の role_io[{p['g_input_role_io_index']}]）\n")
        L.append("提案前に記録されていた公開由来の記録: " + ("なし" if not p["records_before"] else ""))
        for r in p["records_before"] or []:
            L.append(f"- `{r['id']}`（{r['owner']}、{r['category']}、出所 {r['origin_event_id']}）: {r['summary']}")
        if p["layout"]:
            L.append("\n| 物体 | x | z | 向き | 初期から（移動/最短回転） | 直前案から |")
            L.append("|---|---|---|---|---|---|")
            for o in p["layout"]:
                L.append(f"| {o['id']} | {o['x']:.2f} | {o['z']:.2f} | {o['yaw_deg']:.0f}° | {_mv(p['moved_from_initial'][o['id']])} | "
                         f"{_mv((p['moved_from_previous'] or {}).get(o['id'])) if p['moved_from_previous'] else '—'} |")
            sat = p["public_record_satisfaction"]
            L.append("\n公開記録の充足（元の帯）: " + ("記録なし" if not sat else "、".join(
                f"`{x['id']}` {'○' if x['satisfied'] else '×'}（{', '.join(f'{q}={v}' for c in x['values'] for q, v in c.items())}）" for x in sat)))
            mg = (p.get("generator") or {}).get("move_guard") or {}
            if mg:
                L.append(f"\n生成器: 移動の項の歯止め={mg.get('chosen')}（失う記録 {mg.get('records_lost_by_move_term')}）、"
                         f"どれか1台の割当={json.dumps({k: v for k, v in (p['generator']['bindings'] or {}).items() if v}, ensure_ascii=False)}")
        L.append("\n明示反応（本人の公開反応欄）: " + "、".join(f"{pp}: {'/'.join(v) or '反応欄なし'}" for pp, v in p["reactions_explicit"].items()))
        pr = p.get("pilot_rule") or {}
        if pr:
            st_txt = ", ".join(pp + "=" + v["status"] for pp, v in (pr.get("per_person") or {}).items())
            L.append(f"（終了判定: {st_txt}）")
        e = p.get("e")
        if e:
            parts = []
            for pp, v in e["per_person"].items():
                verdict = "満たす" if v["conditions"]["verdict"] == "satisfied" else "満たさない"
                vals = ", ".join(c["cond_id"] + "=" + str(c["value"]) for c in v["conditions"]["rows"])
                idd = v.get("ideal_diff") or {}
                parts.append(f"{pp}: 私的条件 {verdict}（{vals}）、理想差 位置 {idd.get('pos_diff_mean_m', '判定不能')} m・向き {idd.get('yaw_diff_mean_deg', '判定不能')}°")
            L.append("\nE（評価側だけ）: " + "、".join(parts)
                     + f"。位置差の合計 {e['ideal_pos_diff_sum_m']} m、人数平均 {e['ideal_pos_diff_person_mean_m']} m（除数 {e['ideal_pos_diff_divisor']}）")
    L.append("\n**本人の明示反応と E の私的条件の判定**（食い違いはそのまま残す。私的条件を満たすことは受容の必要条件で、満たしても受容するかは本人役の判断）\n")
    L.append("| 案 | 人物 | 明示反応 | E: 私的条件 | 受容なのに条件違反 | 条件を満たすが変更要求・保留 |")
    L.append("|---|---|---|---|---|---|")
    for x in dv["reaction_vs_e"]:
        L.append(f"| {x['proposal_id']} | {x['person']} | {'/'.join(x['explicit_reactions']) or '反応欄なし'} | {x['e_private_conditions']} | "
                 f"{'あり' if x['mismatch'] else '—'} | {'あり' if x['satisfied_but_not_accepted'] else '—'} |")
    rem = dv["remaining_public_records_at_last"]
    L.append(f"\n**最後の有効案で残った公開希望**: " + ("なし" if not rem else "、".join(f"`{x['id']}`（{x['owner']}）" for x in rem)))
    ei = dv["e_initial"]
    if ei:
        L.append(f"\n（参考: 公開初期配置の E: " + "、".join(f"{pp} 私的条件 {'満たす' if v['conditions']['verdict'] == 'satisfied' else '満たさない'}・理想差 {(v.get('ideal_diff') or {}).get('pos_diff_mean_m')} m"
                                                    for pp, v in ei["per_person"].items()) + "）")
    return "\n".join(L) + "\n"


def scene_specific(dv, case):
    """場面に固有の確認（自動。原発話の人手確認ではない）。"""
    out = {}
    named_by = {p: sorted({i for u in dv["utterances"] if u["speaker"] == p for i in u["named_public_ids"]}) for p in dv["persons"]}
    rec_objs = {}
    for pp in dv["proposals"]:
        for r in pp["records_before"] or []:
            rec_objs.setdefault(r["owner"], set()).update(r["objects"])
    last = dv["proposals"][-1] if dv["proposals"] else None
    for r in (last or {}).get("records_before") or []:
        rec_objs.setdefault(r["owner"], set()).update(r["objects"])
    out["named_in_text_by_person"] = named_by
    out["record_objects_by_person"] = {k: sorted(v) for k, v in rec_objs.items()}
    out["tmp_ids_in_public_text"] = [(u["event_id"], u["tmp_ids_in_public_text"]) for u in dv["utterances"] if u["tmp_ids_in_public_text"]]
    if case["case_id"].startswith("s4"):
        both_text = all("bench#2" in named_by[p] for p in dv["persons"])
        both_rec = all("bench#2" in out["record_objects_by_person"].get(p, []) for p in dv["persons"])
        out["s4_same_bench"] = {"both_named_bench2_in_text": both_text, "both_have_records_on_bench2": both_rec,
                                "note": "自動判定（発話の文字列にベンチ2/bench#2 があるか、I が作った記録の対象に bench#2 があるか）。発話の人手確認ではない"}
    if case["case_id"].startswith("s3"):
        slot = {p: "slot" in out["record_objects_by_person"].get(p, []) for p in dv["persons"]}
        out["s3_any_bench_as_slot"] = {"slot_record_by_person": slot,
                                       "note": "「どれか1台」を、生成時に割り当てを選べる記録（slot）として保持したか。slot でなければ、名指しの1台として記録された"}
    return out


def _calls_usage(base):
    tot = {"P": {"attempts": 0, "input": 0, "output": 0}, "I": {"attempts": 0, "input": 0, "output": 0}}
    for f in sorted(base.rglob("calls.jsonl")):
        for r in R21._jsonl(f):
            role = r.get("role")
            if role in tot:
                tot[role]["attempts"] += 1
                u = r.get("usage") or {}
                tot[role]["input"] += u.get("input") or 0
                tot[role]["output"] += u.get("output") or 0
    return tot


def frame_aggregate(base, run_id, cases, plan):
    from plaza_backend.config import ledger_path, load_config
    from plaza_backend.llm_client import Ledger
    res_files = sorted(base.glob("results_*.json"))
    res = _load(res_files[-1]) if res_files else {}
    dvs, rows = {}, []
    for cid in plan:
        dd = base / "dialogues" / cid
        if not (dd / "evaluator_only" / "dialogue_summary.json").exists():
            rows.append({"case_id": cid, "status": "not_completed", "exists": dd.exists()})
            continue
        dv = dialogue_view(dd, cases[cid])
        dvs[cid] = dv
        s = dv["summary"]
        valid = [p for p in dv["proposals"] if p["layout"]]
        tech = s["p_turn_status"].get("technical_failure", 0) + sum(1 for u in dv["utterances"] if u["i_outcome"] in ("error", "technical_failure"))
        cat = ("cap_reached" if s.get("stopped") else "no_valid_proposal" if not valid else
               "first_proposal_agreement" if s["end"] == "agreed" and s["end_proposal_id"] == "P001" else
               "agreed_later" if s["end"] == "agreed" else "no_agreement")
        last = valid[-1] if valid else None
        e = (last or {}).get("e") or {}
        rows.append({"case_id": cid, "status": "completed", "category": cat, "technical_failures": tech, "end": s["end"],
                     "end_proposal_id": s["end_proposal_id"], "last_valid_proposal_id": dv["last_valid_proposal_id"], "proposals": len(dv["proposals"]),
                     "rounds": s["rounds"], "runner_end_equals_recomputed": s["runner_end_equals_recomputed"],
                     "old_rule_end_by_round": [p["old_rule_end"] for p in dv["proposals"]],
                     "e_private_conditions_last": {p: v["conditions"]["verdict"] for p, v in (e.get("per_person") or {}).items()},
                     "ideal_pos_diff_by_person_last": {p: (v.get("ideal_diff") or {}).get("pos_diff_mean_m") for p, v in (e.get("per_person") or {}).items()},
                     "ideal_yaw_diff_by_person_last": {p: (v.get("ideal_diff") or {}).get("yaw_diff_mean_deg") for p, v in (e.get("per_person") or {}).items()},
                     "ideal_pos_diff_sum_last": e.get("ideal_pos_diff_sum_m"), "ideal_pos_diff_mean_last": e.get("ideal_pos_diff_person_mean_m"),
                     "ideal_pos_diff_divisor": e.get("ideal_pos_diff_divisor"),
                     "remaining_public_records_at_last": [x["id"] for x in dv["remaining_public_records_at_last"]],
                     "lost_correction_opportunities": len(dv["lost_correction_opportunities"]), "i_outcomes": s["i_outcomes"],
                     "reaction_vs_e": {"accept_with_violated_private": sum(1 for x in dv["reaction_vs_e"] if x["mismatch"]),
                                       "satisfied_but_change_or_hold": sum(1 for x in dv["reaction_vs_e"] if x["satisfied_but_not_accepted"]),
                                       "observations": len(dv["reaction_vs_e"])},
                     "elapsed_sec": dv["elapsed_sec"], "scene_specific": scene_specific(dv, cases[cid])})
    cfg = load_config()
    ledger = Ledger(ledger_path(cfg), cfg["api"])
    lrows = [r for r in ledger.records() if r.get("run_id") == run_id]
    led = {"rows": len(lrows), "cost_usd": round(sum(r.get("cost_usd") or 0 for r in lrows), 6),
           "reserved_usd": round(sum(r.get("cost_reserved_usd") or 0 for r in lrows), 6),
           "prompt_tokens": sum(r.get("prompt_tokens") or 0 for r in lrows), "completion_tokens": sum(r.get("completion_tokens") or 0 for r in lrows),
           "reasoning_tokens": sum(r.get("reasoning_tokens") or 0 for r in lrows), "cached_tokens": sum(r.get("cached_tokens") or 0 for r in lrows),
           "by_role": {role: {"attempts": sum(1 for r in lrows if r.get("role") == role),
                              "cost_usd": round(sum(r.get("cost_usd") or 0 for r in lrows if r.get("role") == role), 6)} for role in ("P", "I")},
           "finish_length": [{k: r.get(k) for k in ("role", "case_id", "turn", "person", "attempt", "completion_tokens", "reasoning_tokens")}
                             for r in lrows if r.get("finish_reason") == "length"],
           "billing_unknown": sum(1 for r in lrows if r.get("billing_unknown")),
           "cost_note": "cost_usd = prompt_tokens x $2 + completion_tokens x $10 per 1M (no cache discount; conservative)",
           "ledger_total_now": round(ledger.totals()["cost_usd"], 6)}
    cats = ["first_proposal_agreement", "agreed_later", "no_agreement", "no_valid_proposal", "cap_reached"]
    counts = {"planned": len(plan), "executed": sum(1 for r in rows if r["status"] == "completed" or r.get("exists")),
              "completed": sum(1 for r in rows if r["status"] == "completed"),
              **{c: sum(1 for r in rows if r.get("category") == c) for c in cats},
              "technical_failure_dialogues": sum(1 for r in rows if r.get("technical_failures")),
              "not_run": len(res.get("not_run") or []) + sum(1 for r in rows if r["status"] != "completed" and not r.get("exists")),
              "interrupted": len(res.get("interrupted") or [])}
    agg = {"run_id": run_id, "counts": counts, "dialogues": rows, "payload_audit": res.get("payload_audit"), "budget": res.get("budget"),
           "attempt_reconciliation": (res.get("attempt_reconciliation") or {}).get("checks"), "ledger_for_run": led,
           "usage_from_call_logs": _calls_usage(base), "elapsed_sec": res.get("elapsed_sec"), "results_file": rel(res_files[-1]) if res_files else None}
    return agg, dvs


def cmd_report(a):
    cases = all_cases()
    REPORT.mkdir(parents=True, exist_ok=True)
    out = {"saved_at": now_iso(), "frames": {}}
    md = []
    for frame, run_id, plan in (("base", a.run_id, BASE_PLAN), ("three", a.run_id3, THREE_PLAN)):
        if not run_id:
            continue
        base = OUT / "pilot_real" / run_id
        if not base.exists():
            out["frames"][frame] = {"run_id": run_id, "status": "not_run"}
            continue
        agg, dvs = frame_aggregate(base, run_id, cases, plan)
        figs = {}
        for cid, dv in dvs.items():
            fp = REPORT / "figures" / f"{cid}.png"
            fig_scene(dv, cases[cid], fp, title_prefix="3人版 " if frame == "three" else "")
            figs[cid] = rel(fp)
            jdump(dv, REPORT / "trace" / f"{cid}.json")
        if frame == "base":
            not_run = [(r["case_id"], r["status"]) for r in agg["dialogues"] if r["status"] != "completed"]
            fig_overview(dvs, plan, REPORT / "figures" / "overview_base.png", not_run=not_run)
            figs["overview"] = rel(REPORT / "figures" / "overview_base.png")
        agg["figures"] = figs
        out["frames"][frame] = agg
        sect = []
        for cid in plan:
            if cid in dvs:
                sect.append(md_scene(dvs[cid], cases[cid], f"figures/{cid}.png", compatibility(cases[cid])))
            else:
                sect.append(f"### 場面{cases[cid]['label']} `{cid}`\n\n未実行・未完了: {next(r for r in agg['dialogues'] if r['case_id'] == cid)['status']}\n")
        md.append((frame, run_id, agg, sect))
    jdump(out, REPORT / "aggregate.json")
    lines = ["# RG 予備対話の教授用表示（v2.6-dev、2026-12-08）\n",
             "開発用の5場面（2人）と任意の3人版1場面。実LLM（gpt-6.2-sol・low）が本人役 P と解釈器 I、配置は RG の数値生成器、採点はローカルの評価者 E。"
             "**実LLMには画像から抽出した本文を提示**（理想図の画像そのものは送っていない）。図の理想図は評価・相談用。"
             "方式間の優劣・人数の効果・人への有効性は、この結果から結論しない。段階Bの確認例ではない。\n",
             "- 全例の一覧図: [figures/overview_base.png](figures/overview_base.png)",
             "- 集計: [aggregate.json](aggregate.json)、案IDごとの追跡: [trace/](trace/)、結果書: [../results_2026-12-08.md](../results_2026-12-08.md)\n",
             "凡例: 理想図の番号 i1… は理想図内の座標順の仮番号（公開ID とは無関係）。公開配置の #k は公開ID（ベンチk）。赤の太枠は発話で名指しされた公開ベンチ、"
             "灰字「E対応 A:i3」は E が理想との差の採点で対応付けた理想図の物体、灰の破線は初期位置。\n"]
    for frame, run_id, agg, sect in md:
        lines.append(f"## {'2人×5場面' if frame == 'base' else '3人版（③＋C、別掲）'}（run `{run_id}`）\n")
        if frame == "base":
            lines.append("![全例の一覧](figures/overview_base.png)\n")
        lines.append(f"件数: {json.dumps(agg['counts'], ensure_ascii=False)}\n")
        lines += sect
    (REPORT / "professor_view.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({f: (v.get("counts") if isinstance(v, dict) else v) for f, v in out["frames"].items()}, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id")
    ap.add_argument("--run-id3")
    cmd_report(ap.parse_args())


if __name__ == "__main__":
    main()
