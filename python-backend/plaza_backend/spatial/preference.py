"""次段階（言葉→人物別の希望→共有・調整）への接続用の最小スキーマ（person-pref-v0、暫定）。

観測関係（画像から見えた関係）と、本人が希望として確認した関係を別レコードに保つ。
- 理想図からは「希望の候補（未確認）」だけを作る。許容範囲・重要度・譲歩条件は unknown のまま（一枚の図から確定しない）。
- 確認・変更・撤回は revision として追記し、元の観測・旧値を消さない。
- 妥協案の受容（proposal への反応）は希望の変更とは別の記録（acceptance）にする。
ここは12/16までの共有・調整経路で使う予定のインタフェースで、実験で検証した方式ではない。
"""
import copy
import time

from . import PREF_VERSION

STATUSES = ("observed_unconfirmed", "confirmed", "revised", "withdrawn")


def candidates_from_relset(relset, person_id, ideal_image_id):
    """観測関係 → 本人の希望の候補（未確認）。値は観測の metric/coarse をそのまま参照として持つ。"""
    out = []
    for r in relset["relations"]:
        out.append({
            "pref_version": PREF_VERSION,
            "pref_id": f"{person_id}:{r['rid']}",
            "person_id": person_id,
            "status": "observed_unconfirmed",
            "relation": {k: copy.deepcopy(r[k]) for k in ("type", "subject", "reference", "members", "axis", "center", "quantities") if k in r},
            "source": {"kind": "ideal_image_observation", "ideal_image_id": ideal_image_id, "rid": r["rid"],
                       "rel_version": relset["rel_version"], "observation_status": r.get("status")},
            "scope": {"status": "unknown"},
            "tolerance": {"status": "unknown", "note": "observation tolerance is NOT the person's acceptance range"},
            "importance": {"status": "unknown"},
            "concession": {"status": "unknown"},
            "revisions": [],
        })
    return out


def revise(pref, *, action, by, utterance_id=None, new_values=None, note=None, now=None):
    """希望の確認・変更・撤回を追記する（元の値は revisions に残す）。action: confirm / change / withdraw / set_tolerance など。"""
    p = copy.deepcopy(pref)
    rev = {"at": now or time.strftime("%Y-%m-%dT%H:%M:%S%z"), "action": action, "by": by, "utterance_id": utterance_id,
           "old": {k: copy.deepcopy(p[k]) for k in (new_values or {}) if k in p}, "new": copy.deepcopy(new_values or {}), "note": note}
    if by != p["person_id"] and action in ("confirm", "change", "withdraw"):
        raise ValueError("only the owner can confirm/change/withdraw their own preference")
    for k, v in (new_values or {}).items():
        p[k] = v
    if action == "confirm":
        p["status"] = "confirmed"
    elif action == "change":
        p["status"] = "revised"
    elif action == "withdraw":
        p["status"] = "withdrawn"
    p["revisions"].append(rev)
    return p


def acceptance_record(proposal_id, person_id, response, utterance_id=None, unmet_pref_ids=None):
    """共有案への反応（受容・修正要求・保留）。希望そのものの変更ではない。"""
    assert response in ("accept", "request_change", "hold", "no_response")
    return {"pref_version": PREF_VERSION, "kind": "acceptance", "proposal_id": proposal_id, "person_id": person_id,
            "response": response, "utterance_id": utterance_id, "unmet_pref_ids": list(unmet_pref_ids or []),
            "note": "accepting a compromise does not change the person's preference record"}
