"""独立評価の照合（pw-match-v25、開発版・未採用。評価側だけで使う）。match24 の照合（名指し・候補の集合・採点・適用）はそのまま使い、案の ID と配置の扱いだけを分ける。

v24 の問題: 参照候補集合は（基準案の配置＋名指し）が同じなら一度だけ計算して使い回す。その集合に『最初に計算した時の基準案の ID』が付いていたので、変更なしの有効案が続いて基準案の ID だけが変わると、正しい記録でも不一致になった（v24 の P006〜P010）。
v25: 次の 4 つを別々に確かめる。どれか一つの一致を、ほかの一致の根拠にしない。
  集合   参照候補集合が、その試行の基準案の『配置』と『名指し』のために作られたものか（集合の由来の ID は参考として残すだけ）
  ID     試行の記録・その巡の発話・案の記録・採点表が指す基準案の ID が、記録から求め直した最新の有効案の ID と同じか。配置が同じ別の ID は不一致
  提示   次の巡の本人役の本文にある『現在の案』の ID・案の一覧・配置図のハッシュが、この試行の後の最新の有効案のものか
  反応   次の巡の明示反応の対象の ID が、提示された最新の有効案か。古い案への反応は、配置が同じでも別の結果として残す
"""
from ..consensus_w14.keys14 import state_key
from ..consensus_w22 import evaluate22 as EV22
from ..consensus_w24 import match24 as MT
from . import MATCH25_VERSION

OK, NG, UV, NA = MT.OK, MT.NG, MT.UV, MT.NA


def set_key25(base_json, named):
    """参照候補集合の鍵（基準案の配置＋名指し）。ID は入れない。"""
    return f"{state_key(MT._st(base_json))}|{','.join(sorted(named))}"


def presented25(st, i, bodies=None):
    """i 番目の試行の後に、次の巡の本人役へ示された案。bodies: {発話 ID: {"current", "ids", "latest_attempt", "image_sha"}}（送信本文から読んだもの。なければ状態の配達の記録だけで見る）。"""
    a = st["attempt_log"][i]
    want = MT.expected_base24(st, i + 1)                                     # この試行の後の最新の有効案
    k = MT.rn(a["round"]) + 1
    us = [u for u in st["utterances"] if u["round"] == k]
    if not us:
        return {"status": NA, "expected": want, "why": "次の巡の発話がない"}
    props = {p["proposal_id"]: p for p in st["proposals"]}
    ids = [x["proposal_id"] for x in st["attempt_log"][:i + 1]]
    img = (((props.get(want) or {}).get("image")) or {}).get("sha256")
    ck, by = {}, {}
    for u in us:
        uid, dv = u["utterance_id"], (st.get("delivery") or {}).get(u["utterance_id"]) or {}
        c = {"delivery_latest_valid": dv.get("latest_valid") == want, "delivery_latest_attempt": dv.get("latest_attempt") == a["proposal_id"], "delivery_list": dv.get("proposals") == ids, "utterance_about": (u.get("about") or "P000") == want}
        b = (bodies or {}).get(uid)
        if b is not None:
            c.update(body_current=b["current"] == want, body_list=b["ids"] == ids, body_latest_attempt=b["latest_attempt"] == a["proposal_id"], body_figure=(b["image_sha"] == img) if img else None)
        by[uid] = {q: v for q, v in c.items() if v is not None}
        ck[uid] = all(by[uid].values())
    return {"status": OK if all(ck.values()) else NG, "expected": want, "from_sent_body": bodies is not None and all(u["utterance_id"] in bodies for u in us), "checks": by}


def reactions25(st, i):
    """i 番目の試行の後の明示反応の対象。"""
    want, a = MT.expected_base24(st, i + 1), st["attempt_log"][i]
    seen = [x["proposal_id"] for x in st["attempt_log"][:i + 1]]
    us = [u for u in st["utterances"] if u["round"] == MT.rn(a["round"]) + 1 and u.get("reaction_choice")]
    rows = {u["person"]: {"utterance_id": u["utterance_id"], "choice": u["reaction_choice"], "to": u.get("reaction_to"),
                          "target": "latest_valid" if u.get("reaction_to") == want else "older_proposal" if u.get("reaction_to") in seen else "missing" if not u.get("reaction_to") else "unknown_id"} for u in us}
    return {"status": NA if not rows else OK if all(r["target"] == "latest_valid" for r in rows.values()) else NG, "expected": want, "by_person": rows}


def match_attempt25(st, i, ref, table, sc, initial_state, persons, method, bodies=None):
    """ref: 参照候補集合（key・first_base・base_physical・named・n・physical・ids・truncated・values）。集合の first_base は比べない。"""
    a = st["attempt_log"][i]
    props = {p["proposal_id"]: p for p in st["proposals"]}
    eb = MT.expected_base24(st, i)
    base = initial_state if eb == "P000" else props[eb]["state"]
    bj = base if isinstance(base, dict) else base.to_json()
    bp = MT.physical24(base)
    nm = EV22.named_public22(st["utterances"], eb, bj, MT.rn(a["round"]))
    cs = {"layout": MT.short(ref.get("base_physical")) == MT.short(bp), "named": sorted(ref.get("named") or []) == sorted(nm), "key": ref.get("key") in (None, set_key25(bj, nm))}
    good = all(cs.values())
    m = MT.match_attempt24(st, i, dict(ref, base=eb, base_physical=bp if good else ref.get("base_physical")), table, sc, initial_state, persons, method)      # ID は求め直した値を渡し、集合の適合は上の 3 点で別に見る
    ids = {k: v for k, v in m["base"]["checks"].items() if k != "reference"}
    if table is not None:
        ids["scoring_table_next"] = table.get("next_id") == a["proposal_id"]
    out = {"version": MATCH25_VERSION, "attempt": a["proposal_id"], "class": a["class"], "base_id": {"status": OK if all(ids.values()) else NG, "expected": eb, "checks": ids},
           "reference_set": {"status": OK if good else NG, "checks": cs, "first_built_for": ref.get("first_base"), "reused": ref.get("first_base") != eb}, "named": m["named"], "candidates": m["candidates"], "scoring": m["scoring"], "applied": m["applied"],
           "presented": presented25(st, i, bodies), "reaction": reactions25(st, i)}
    keys = ("base_id", "reference_set", "named", "candidates", "scoring", "applied", "presented", "reaction")
    ss = [out[k]["status"] for k in keys]
    out["overall"] = NG if NG in ss else UV if UV in ss else MT.TR if MT.TR in ss else MT.NC if MT.NC in ss else OK
    out["not_matched"] = [k for k in keys if out[k]["status"] == NG]
    return out


# ------------------------------------------------------------------------------------ 採点表の保存先
def table_path25(run_dir, dialogue, method, nid):
    """候補別の採点表の保存先。対話と方式ごとに分ける（v24 は案の ID だけで、同じ実行単位に B の対話が二つあると後の対話が上書きした）。"""
    for x in (dialogue, method, nid):
        if not x or "/" in str(x) or str(x).startswith("."):
            raise ValueError(f"保存先の名前にできない: {x!r}")
    return run_dir / "tables" / dialogue / method / f"{nid}.json.xz"


def table_problems25(table, dialogue, method, nid):
    """読んだ表が、その対話・方式・試行のものか。"""
    return [k for k, v in (("dialogue", dialogue), ("method", method), ("next_id", nid)) if (table or {}).get(k) != v]
