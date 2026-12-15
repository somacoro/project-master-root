"""pw-dev-v6 R2: 境南 3班・4班を参考にした 2 ペルソナの実LLM対話（等重み A・ベイズ更新 B、各 3 反復）の、準備・無送信確認・事前固定・見積り・承認記録・実行。

  setup    … ペルソナの私的な仕様（説明・私的条件）と模式図、評価側の達成可能性の確認（見本配置は評価側だけ）
  freeze   … 評価条件・入力・指示文・モデル設定・対象コード・予定対話・終了規則・失敗規則・採点分母・照合の基準を固定（design.json）
  checks   … 実送信と同じ経路を偽通信で通す無料確認（送信しない）
  estimate … 実際に組み立てた送信本文からの見積り
  approve  … 承認記録（委任条件・依頼の写し・設計のハッシュ・台帳の起点）。無料確認と見積りが条件に合う時だけ作る
  real     … 実送信（承認記録と実行の許可 PLAZA_STEP2_REAL_API=<run_id> がそろい、PLAZA_API_DISABLED が未設定の時だけ）
送信・予約・精算・台帳・再開は v5 の I′ 診断と同じ部品（consensus_pub/llm_io.py）。本人役の画像つき本文の入力上界は「画像を除いた本文のバイト数＋画像 1 枚あたりの上界」。
情報の境界（U10）: 本人役は自分の私的根拠と公開情報だけ、I′ と支援処理は公開情報だけ。評価側の値・見本配置・採点は本人役・支援側へ戻さない。
"""
import argparse
import copy
import hashlib
import json
import os
import re
import shutil
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
REAL_MODE = sys.argv[1:2] == ["real"] and os.environ.get("PLAZA_STEP2_REAL_API", "").startswith("pw-r2-")
_ORIG_DISABLED = os.environ.get("PLAZA_API_DISABLED")
if not REAL_MODE:
    os.environ.setdefault("PLAZA_API_DISABLED", "1")

import spatial_step2_pw as PW  # noqa: E402
import spatial_step2_pw_v3 as V3  # noqa: E402
import spatial_step2_pw_v4 as V4  # noqa: E402
import spatial_step2_pw_v5 as V5  # noqa: E402
from plaza_backend.consensus_pub import llm_io as IO  # noqa: E402
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w2 import sakaiminami_private as SKP  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w3 import select3 as S3  # noqa: E402
from plaza_backend.consensus_w3.env import EnvScene  # noqa: E402
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w5 import iprime3 as I3  # noqa: E402
from plaza_backend.consensus_w6 import PW6_VERSION  # noqa: E402
from plaza_backend.consensus_w6 import dialogue6 as D6  # noqa: E402
from plaza_backend.consensus_w6 import persona6 as PS  # noqa: E402



def unblock_if_real():
    """real の時だけ: 凍結した旧スクリプトは読み込み時に PLAZA_API_DISABLED の既定値 1 を入れる（遅れて読み込まれるものも含む）。
    起動時にこの変数が未設定だった場合に限り、元（未設定）へ戻す。起動時に設定されていた場合と、real 以外では何もしない。
    送信口は、この変数とは別に、承認記録と実行の許可（PLAZA_STEP2_REAL_API=<run_id>）がそろわないと作れない。"""
    if REAL_MODE and _ORIG_DISABLED is None and os.environ.get("PLAZA_API_DISABLED") is not None:
        os.environ.pop("PLAZA_API_DISABLED", None)
        return True
    return False


unblock_if_real()

OUT = PW.OUT / "v6"
R2 = OUT / "r2"
PROTO, CHECKS, RUNS = R2 / "protocol", R2 / "checks", R2 / "runs"
PRIV = R2 / "persona_and_evaluator_only"       # 私的な仕様・模式図・見本配置（本人役と評価側だけ）
PERSONS = ["G3", "G4"]
MODES = ["A", "B", "E"]
MODEL_P = {"model": "gpt-6.2-sol", "max_completion_tokens": 1000, "reasoning_effort": "low"}
MODEL_I = {"model": "gpt-6.2-sol", "max_completion_tokens": 1200, "reasoning_effort": "low"}
PHASE = "step2_pw_r2"
PRICES = {"gpt-6.2-sol": {"input": 2.50, "output": 10.0}}
IMAGE_TOKEN_BOUND = 3000        # 画像 1 枚の入力トークンの上界（予約用）。公式の近い系列の式（32px パッチ×1.2、detail high は 2,500 パッチまで）の最大値
CAPS_PLAN = {"dialogues": 6, "repetitions": 3, "methods": ["A", "B"], "max_proposals": 10, "checkpoint": 4,
             "logical_calls": {"P": 126, "I": 126}, "attempts_per_logical_call": 2, "max_attempts": 504, "per_call_output_cap": {"P": 1000, "I": 1200},
             "max_output_tokens_total": 554400, "approved_usd": 20.00}
PLAN = [  # 反復・発話の順・方式の実行順。人物の順は対になる A・B で同じ、反復の間で交替する
    {"rep": 1, "order": ["G3", "G4"], "methods": ["A", "B"]},
    {"rep": 2, "order": ["G4", "G3"], "methods": ["B", "A"]},
    {"rep": 3, "order": ["G3", "G4"], "methods": ["A", "B"]},
]
GEN_BUDGET = {"max_candidates": 20000, "max_seconds": 3600.0}      # 件数の上限は v3〜v5 の既定と同じ。時間による打ち切りは実行環境に依存するので、事実上使わない値にする
NOT_SENT_KINDS = ("not_configured", "no_api_key")
RETRY_POLICY = {"retry_on": ["transport_transient（timeout・接続断・5xx・429・408）", "format_invalid（JSON でない・必須の欄がない・打ち切り）"],
                "no_retry_on": ["意味的な結果（発話の内容・抽出の誤り・検証で止まった証拠・正当な保留）", "未合意", "望ましくない配置", "認証・設定の不備（その場で run を止める）"],
                "max_attempts_per_logical_call": 2, "dialogue_rerun": "なし", "after_two_failures": "欠測（技術失敗）として記録し、対話を続ける。受容に数えない"}
PRICING_RULE = dict(V5.PRICING_RULE, version="r2-conservative-cachewrite-v1",
                    image_note="画像の入力トークンは usage の prompt_tokens に含まれ、入力単価で課金される（公式の画像の案内）。gpt-6.2-sol の画像トークンの式は公式に明記がない。"
                               "近い系列（gpt-5.6-sol）は 32px パッチ数×1.2（768×768 px で 692）。予約は 1 枚 3,000 トークンの上界で行い、実 usage が上界を超えたら停止する")
jdump, load, file_sha, rel = V5.jdump, V5.load, V5.file_sha, V5.rel


def sha_text(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


# ==================================================================================== 公開の場面と設定
_ENV = {}


def env():
    if not _ENV:
        envs = V3.env_table()
        spec = envs["sakai_v3"][0]
        norm = EnvScene(envs["sakai_base"][0]).normalization()
        settings = V3.base_settings(PERSONS, norm, modes=list(MODES), gen={"max_edits": 2, "budget": dict(GEN_BUDGET)})
        _ENV.update(spec=spec, norm=norm, settings=settings, scene=EnvScene(spec), scene_base=EnvScene(envs["sakai_base"][0]), spec_base=envs["sakai_base"][0])
    return _ENV


# ==================================================================================== ペルソナの私的な仕様（本人役と評価側が同じ記述を使う）
ITEM_PUBLIC = {"seats": "座席数", "rest_seats": "木の近くの座席数", "event_area": "イベントに使えるまとまった空き（m²）", "lawn_area": "芝生の広さ（最大のまとまり, m²）"}
LEGEND = ("模式図の見方（この研究用の図だけの凡例）: 上が北。薄い緑の面＝芝生、緑の丸＝樹木、濃い灰色の長方形＝ベンチ（短い線の出ている側が正面）、"
          "白抜きに斜線のベンチ＝座れない位置のベンチ、斜線の網目＝敷地の外、青灰色の多角形＝トイレ、橙色の三角＝出入口。図の下の数字は、その配置から数えた数量。")
PERSONA_SPEC = {
    "G3": {
        "group": "group3", "concept_source": "ベンチを増やして「いこいの場」芝生はなくても「にぎわい」空間",
        "description": ("人々が集まり、休憩したり交流したりできる、にぎわいのある広場にしたい。中央にはイベントなどに利用できる広い空間を確保したい。中央の広場は必ずしも芝生である必要はない。"
                        "ベンチを増やし、広場の西側と東側には樹木の近くでベンチに座って休憩できる憩いの場を設けたい。南側にも、人々が集まって座れる場所をつくりたい。"
                        "模式図（画像1）は、この考えを研究用の図にした配置例で、西側と東側の樹木の近くにベンチを 3 台ずつ（東側の 1 台は南東寄り）、南側にベンチを 2 台置いている。芝生は描いていない。"
                        "模式図に描けなかった希望: 南側のベンチと組み合わせるテーブル、北側のステージ（中央の広場と一体的に使う）、西側にもにぎわいが広がる空間。" + LEGEND),
        "conditions_version": "r2-cond-v1",
        "conditions": [
            {"id": "G3-c1", "item": "seats", "scope": None, "op": ">=", "threshold": 12, "unit": "席", "basis": "資料の『ベンチを増やして』に対応する研究者の設定（公開の初期配置は 0 席。ベンチ 4 台分）"},
            {"id": "G3-c2", "item": "rest_seats", "scope": "東", "op": ">=", "threshold": 3, "unit": "席", "basis": "資料の『東側には樹木の近くでベンチに座って休憩できる憩いの場』に対応する研究者の設定（ベンチ 1 台分）"},
            {"id": "G3-c3", "item": "rest_seats", "scope": "西", "op": ">=", "threshold": 3, "unit": "席", "basis": "資料の『西側には樹木の近くで…憩いの場』に対応する研究者の設定（ベンチ 1 台分）"},
            {"id": "G3-c4", "item": "event_area", "scope": None, "op": ">=", "threshold": 1000, "unit": "m²", "basis": "資料の『中央にはイベントなどに利用できる広い空間』に対応する研究者の設定（公開の初期配置は 1,181 m²。芝生もイベントに使える面に数える）"},
        ],
        "not_reproduced": ["南側のテーブル（物体の種類がない）", "北側のステージ（物体の種類と、中央との一体利用の関係がない）", "西側のにぎわいの広がり（用途の質を表せない）", "原図の全ての位置・台数"],
        "researcher_added": ["私的条件の閾値（12 席・東西 3 席ずつ・1,000 m²）は原資料にない研究者の設定", "模式図のベンチの位置は v2 の規則（西・東の木の内側の置き場から 3 つずつ）と手作業（南の 2 台）"],
        "interpretation_note": "『芝生でなくてもよい』は芝生への反対ではない（不要の表明）。芝生についての私的条件は置かない",
    },
    "G4": {
        "group": "group4", "concept_source": "芝生を主役に！",
        "description": ("芝生を主役とした緑豊かな広場にしたい。中央には芝生広場を設けたい。芝生の周囲には樹木や緑があり、ベンチは芝生の縁に置いて、利用状況に応じて動かせるようにしたい。"
                        "模式図（画像1）は、この考えを研究用の図にした配置例で、中央に八角形の芝生を置き、その縁の外側の東西南北にベンチを 1 台ずつ置いている。"
                        "模式図に描けなかった希望: 芝生の流動的な外形（図の八角形は用意された形の一つ）、芝生の周囲を散策できる通路、ベンチが可動式であること、広場の周辺のイベント用テントのスペース、広場の東側と西側の自転車の経路。" + LEGEND),
        "conditions_version": "r2-cond-v1",
        "conditions": [
            {"id": "G4-c1", "item": "lawn_area", "scope": None, "op": ">=", "threshold": 440, "unit": "m²", "basis": "資料の『芝生を主役に』『中央には芝生広場』に対応する研究者の設定（用意された形のうち中くらいの形 441 m² 以上）"},
            {"id": "G4-c2", "item": "seats", "scope": None, "op": ">=", "threshold": 6, "unit": "席", "basis": "資料の図にベンチが描かれていることに対応する研究者の設定（ベンチ 2 台分）"},
        ],
        "not_reproduced": ["芝生の流動的な外形（形の候補は矩形 3 種と八角形）", "散策路（通路の領域を作れない）", "可動式という属性", "イベント用テントのスペース", "自転車の経路", "原図の全ての位置・台数"],
        "researcher_added": ["私的条件の閾値（440 m²・6 席）は原資料にない研究者の設定", "模式図は v2 の実現例（八角形の芝生と、縁の外側に手作業で置いた 4 台）"],
        "interpretation_note": "重み・許容条件は原資料にない。既存の模擬効用（PS_a・PS_b）の飽和点は私的条件に使っていない",
    },
}
for _p, _s in PERSONA_SPEC.items():
    _s["source_note"] = (f"武蔵野市 第3回 境南ふれあい広場公園ワークショップの{_s['group'][-1]}班の計画案（班の案で、個人の理想ではない）を参考に、研究者が作った説明と条件。"
                         "参加者本人の発言ではない。図は原図ではなく研究用の模式図")
    for _c in _s["conditions"]:
        where = "広場全体で" if _c["scope"] is None else f"{_c['scope']}の範囲で"
        _c["text"] = f"{ITEM_PUBLIC[_c['item']].split('（')[0]}が、{where} {_c['threshold']:,} {_c['unit']}以上（{_c['threshold']:,} を含む）"


def own_private(person, spec=None):
    return PS.own_private((spec or PERSONA_SPEC)[person])


def eval_conditions(person, cand, ev, spec=None):
    """評価側: 私的条件の充足（本人役と同じ記述から。公開の配置から数えた値）。"""
    rows = []
    for c in (spec or PERSONA_SPEC)[person]["conditions"]:
        sc = None if c["scope"] is None else {"kind": "geographic", "label": c["scope"]}
        v = ev.value(cand, c["item"], sc)
        rows.append({"id": c["id"], "item": c["item"], "scope": c["scope"] or "site", "op": c["op"], "threshold": c["threshold"], "value": v, "met": None if v is None else v >= c["threshold"] - 1e-9})
    return {"conditions": rows, "all_met": all(r["met"] for r in rows), "n_met": sum(1 for r in rows if r["met"]), "n": len(rows)}


def cand_of(scene, state_json, pid="x"):
    st = SW.State.from_json(state_json)
    f = scene.features(st)
    f.pop("_masks", None)
    return {"cand_id": pid, "state": st.to_json(), "features": f, "physical_key": CA.physical_key(st)}


# ==================================================================================== 図（本人だけの模式図・公開の配置図）と画像の台帳
_PLT = {}


def render(scene, state, path, title):
    """公開の配置か本人だけの模式図。置き場の印・芝生の形の候補の輪郭は描かない（v4 の _render と同じ）。"""
    import spatial_step2_pw_report as RP
    import spatial_step2_pw_v3_report as V3R
    if not _PLT:
        _PLT["plt"] = RP._plt()
    path = Path(path)
    m = V4._render(scene, state, path, title, V3R, _PLT["plt"])
    b = path.read_bytes()
    return {"bytes": len(b), "sha256": PS.sha256_bytes(b), "width_px": m["width_px"], "height_px": m["height_px"], "path": str(path)}


class ImageRegistry:
    """画像の台帳（run・対話・方式・所有者・案ID・配置のハッシュ・画像のハッシュ・保存先）。本文に付ける画像はここから引く。"""

    def __init__(self, base, run_id):
        self.base, self.run_id = Path(base), run_id
        self.rows, self.blobs = {}, {}
        self.path = self.base / "images.jsonl"
        if self.path.exists():
            for l in open(self.path, encoding="utf-8"):
                r = json.loads(l)
                self.rows[(r["dialogue"], r["class"], r["owner"], r["proposal_id"])] = r

    def _add(self, key, row, b):
        if key in self.rows:
            old = self.rows[key]
            if old["sha256"] != row["sha256"] or old["physical_key"] != row["physical_key"]:
                raise RuntimeError(f"画像の台帳: 同じ鍵 {key} に違う画像・配置を登録しようとした")
            return old
        self.rows[key] = row
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(IO.canon(row) + "\n")
        return row

    def add_public(self, dialogue, method, proposal_id, state_json, physical_key):
        key = (dialogue, "public_layout", None, proposal_id)
        if key in self.rows:
            if self.rows[key]["physical_key"] != physical_key:
                raise RuntimeError(f"画像の台帳: {key} の配置のハッシュが登録時と違う")
            return self.rows[key]
        e = env()
        path = self.base / "dialogues" / dialogue / "public_figures" / f"{proposal_id}.png"
        m = render(e["scene"], SW.State.from_json(state_json), path, f"公開の配置 {proposal_id}" if proposal_id != "P000" else "公開の初期配置 P000")
        row = {"run_id": self.run_id, "dialogue": dialogue, "method": method, "class": "public_layout", "owner": None, "proposal_id": proposal_id, "physical_key": physical_key,
               "sha256": m["sha256"], "bytes": m["bytes"], "width_px": m["width_px"], "height_px": m["height_px"], "path": rel(path), "detail": PS.IMAGE_DETAIL}
        return self._add((dialogue, "public_layout", None, proposal_id), row, None)

    def add_ideal(self, person, src_path, physical_key):
        b = Path(src_path).read_bytes()
        row = {"run_id": self.run_id, "dialogue": None, "method": None, "class": "private_ideal_schematic", "owner": person, "proposal_id": None, "physical_key": physical_key,
               "sha256": PS.sha256_bytes(b), "bytes": len(b), "path": rel(src_path), "detail": PS.IMAGE_DETAIL}
        return self._add((None, "private_ideal_schematic", person, None), row, None)

    def get(self, dialogue, cls, owner, proposal_id):
        r = self.rows[(dialogue, cls, owner, proposal_id)]
        return r, (PW.ROOT / r["path"]).read_bytes()


def make_private_assets(spec=None, out=None):
    """本人だけの模式図（v2 の実現例を描く）と、私的な仕様の保存。本人役と評価側の保存先だけに書く。"""
    e = env()
    out = Path(out or PRIV)
    spec = spec or PERSONA_SPEC
    res = {}
    for p in PERSONS:
        real = SKP.realization(e["scene_base"], spec[p]["group"])
        st = SW.State.from_json(real["state"])
        m = render(e["scene_base"], st, out / p / "ideal_schematic.png", "あなただけに見える模式図（研究用の配置例。原図ではない）")
        res[p] = {"image": dict(m, path=rel(m["path"])), "physical_key": CA.physical_key(st), "features": real["features"], "how": real["how"], "hand_placed": real["hand_placed"],
                  "unsupported_in_schematic": real["unsupported"]}
        jdump(out / p / "persona_spec.json", {"person": p, "spec": spec[p], "own_private_as_sent": own_private(p, spec), "schematic": res[p],
                                             "image_source": "研究用の自作模式図（consensus_w2.sakaiminami_private.realization の配置例を、公開の初期配置と同じ描き方で描いた）。班の原図（groupN.png）と全班併記の image.png は使わない"})
    return res


# ==================================================================================== 送信（偽・実で共通の経路）
def input_bound(req):
    """入力トークンの上界: 画像を除いた本文の UTF-8 バイト数＋メッセージごとに 16＋1 送信 64＋画像 1 枚 IMAGE_TOKEN_BOUND。"""
    c = req["messages"][1]["content"]
    if isinstance(c, str):
        return IO.input_token_upper_bound(req)
    n_img = sum(1 for p in c if p.get("type") == "image_url")
    return PS.text_bytes(req) + 16 * len(req["messages"]) + 64 + IMAGE_TOKEN_BOUND * n_img


class R2LedgerTransport:
    """共有台帳へ試行ごとに 1 行（ledger-row-v2 と同じ欄）。費用は保守的な単価（入力は全て $2.50/1M）で書く。"""

    def __init__(self, inner, ledger, run_id):
        self.inner, self.ledger, self.run_id = inner, ledger, run_id
        self.name, self.real = inner.name, inner.real
        self._att = None

    def set_attempt(self, ctx):
        self._att = dict(ctx)

    def send(self, request):
        att, self._att = self._att or {}, None
        cfg = att["model_cfg"]
        pr = PRICES[cfg["model"]]
        cost = lambda pt, ct, p: round(pt * p["input"] / 1e6 + ct * p["output"] / 1e6, 10)  # noqa: E731
        rec = {"ts": IO.now_iso(), "call_id": att["attempt_id"], "attempt_id": att["attempt_id"], "ledger_row_rule": "ledger-row-v2", "run_id": self.run_id, "phase": PHASE,
               "role": {"P": "P_persona_r2", "I": "I_prime3"}[att["role"]], "model": cfg["model"], "est_input_tokens": att["input_bound"], "max_completion_tokens": cfg["max_completion_tokens"],
               "worst_case_usd": att["reserved_usd"], "reasoning_effort": cfg["reasoning_effort"], "request_sha256": att["request_sha256"], "attempt": att["attempt"], "stage": "pw_r2",
               "item_id": att["call_key"], "case_id": att.get("dialogue"), "condition": att.get("method"), "variant": None, "turn": att.get("k"), "person": att.get("person"), "call_no": att["attempt"],
               "pricing_rule": PRICING_RULE["version"], "n_images": att.get("n_images", 0)}
        t0 = time.perf_counter()
        try:
            resp = self.inner.send(request)
        except IO.TransportError as e:
            sent = e.kind not in NOT_SENT_KINDS
            rec.update(status="error", error=f"{e.kind}: {e}"[:300], http_status=e.status, latency_ms=IO.elapsed_ms(t0), prompt_tokens=0, completion_tokens=0, cost_usd=0.0, sent=sent, billing_unknown=sent)
            if sent:
                rec.update(cost_reserved_usd=att["reserved_usd"], output_tokens_reserved=cfg["max_completion_tokens"])
            else:
                rec["not_sent"] = True
            self._append(rec)
            raise
        u = resp.get("usage") or {}
        pt, ct = u.get("prompt_tokens") or 0, u.get("completion_tokens") or 0
        rec.update(status="ok", latency_ms=IO.elapsed_ms(t0), prompt_tokens=pt, completion_tokens=ct, sent=True, reasoning_tokens=(u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                   cached_tokens=(u.get("prompt_tokens_details") or {}).get("cached_tokens"), cost_usd=cost(pt, ct, pr), cost_usd_standard_rate=cost(pt, ct, {"input": 2.0, "output": 10.0}),
                   finish_reason=resp.get("finish_reason"), response_model=resp.get("model"), content_chars=len(resp.get("text") or ""), billing_unknown=not pt)
        if not pt:
            rec.update(cost_reserved_usd=att["reserved_usd"], output_tokens_reserved=cfg["max_completion_tokens"])
        self._append(rec)
        return resp

    def _append(self, rec):
        with self.ledger.locked():
            self.ledger.append(rec)


def _safe(key):
    return re.sub(r"[^0-9A-Za-z_.-]+", "_", key)


INTERNAL_MARKERS = ["apply_mode", "tie-public-change", "hold_renorm", "consensus_w", "pw-select", "pw-records", "等重み", "ベイズ", "posterior", "unknown_persistence", "situational_dedup",
                    "image.png", "group1.png", "group2.png", "group3.png", "group4.png", "0.6333", "0.3667", "evaluator_only", "feasibility", "見本配置"]
RX_CAND_ID = re.compile(r"P\d{3}_\d{5}")


class R2IO:
    """本人役と I′ の呼び出し。1 論理呼び出しにつき最大 2 試行。送信前に監査と予約、応答の後に精算。完了した呼び出しは journal に記録し、再開で送り直さない。"""

    def __init__(self, base, tf, budget, log, ledger, run_id, registry, spec=None, extra_markers=None, crash_after=None):
        self.base, self.tf, self.budget, self.log, self.ledger, self.run_id, self.reg = Path(base), tf, budget, log, ledger, run_id, registry
        self.spec = spec or PERSONA_SPEC
        self.jpath = self.base / "journal.jsonl"
        js = V5.journal_read(self.jpath)
        self.done = {r["call_key"]: r for r in js if r.get("ev") == "call_done"}
        released = {r["attempt_id"] for r in js if r.get("ev") == "attempt_released_not_sent"}
        self.started = {r["call_key"] for r in js if r.get("ev") == "attempt_start" and r.get("attempt_id") not in released}
        self.n_sent, self.crash_after = 0, crash_after
        self.audit = {"P": {"audited": 0, "problems": 0}, "I": {"audited": 0, "problems": 0}, "not_audited": 0}
        self.extra = extra_markers or {}
        self.ctx = {}        # did → {"method", "current": (proposal_id, physical_key)}（画像の照合用。本文には入れない）
        self.own = {p: own_private(p, self.spec) for p in PERSONS}

    # ---- 監査（送信直前の本文）
    def _markers_private_of(self, person):
        s = self.spec[person]
        return [s["description"]] + [c["text"] for c in s["conditions"]] + list(self.extra.get(person, []))

    def audit_persona(self, req, did, person, expected_pub):
        probs = []
        info = PS.inspect_request(req)
        pi = info["json"]
        try:
            R4.validate_persona_input(pi)
        except Exception as e:  # noqa: BLE001
            probs.append(f"persona input invalid: {e}")
        if pi.get("person") != person:
            probs.append("person mismatch")
        if B.fingerprint(pi.get("own_private")) != B.fingerprint(self.own[person]):
            probs.append("own_private is not this person's private basis")
        text = B.canonical(pi) + "\n".join(info["labels"])
        other = [q for q in PERSONS if q != person]
        hit = B.scan_markers(text, [m for q in other for m in self._markers_private_of(q)])
        if hit:
            probs.append(f"other persona's private strings: {len(hit)}")
        internal = INTERNAL_MARKERS + [did, self.run_id] + list(self.extra.get("_evaluator", []))
        hit = B.scan_markers(text, internal)
        if hit:
            probs.append(f"internal markers: {hit[:4]}")
        if RX_CAND_ID.search(text):
            probs.append("candidate id pattern")
        imgs = info["images"]
        if len(imgs) != 2:
            probs.append(f"expected 2 images, got {len(imgs)}")
        else:
            own_row = self.reg.rows[(None, "private_ideal_schematic", person, None)]
            if imgs[0]["sha256"] != own_row["sha256"]:
                probs.append("image 1 is not this person's own schematic")
            if imgs[1]["sha256"] != expected_pub["sha256"]:
                probs.append("image 2 is not the registered public layout of this dialogue and proposal")
            if any(q != person and imgs[0]["sha256"] == self.reg.rows[(None, "private_ideal_schematic", q, None)]["sha256"] for q in PERSONS):
                probs.append("image 1 is another persona's schematic")
            if any(i["detail"] != PS.IMAGE_DETAIL for i in imgs):
                probs.append("image detail differs from the fixed setting")
        if info["system_sha256"] != sha_text(PS.PERSONA_PROMPT):
            probs.append("system prompt differs from the fixed persona prompt")
        return probs, info

    def audit_iprime(self, req):
        probs = []
        if req["messages"][0]["content"] != I3.SYSTEM_PROMPT:
            probs.append("system prompt differs from pw-iprime-v3")
        u = json.loads(req["messages"][1]["content"])
        try:
            I3.check_payload(u)
        except Exception as e:  # noqa: BLE001
            probs.append(str(e))
        text = B.canonical(u)
        hit = B.scan_markers(text, [m for q in PERSONS for m in self._markers_private_of(q)] + INTERNAL_MARKERS + [self.run_id] + list(self.extra.get("_evaluator", [])) + list(self.ctx))
        if hit:
            probs.append(f"private or internal markers: {hit[:4]}")
        if RX_CAND_ID.search(text):
            probs.append("candidate id pattern")
        if any(isinstance(m["content"], list) for m in req["messages"]):
            probs.append("I′ request must not carry images")
        return probs

    # ---- 1 論理呼び出し
    def _n_logical(self, role):
        return sum(1 for k in self.started | set(self.done) if f":{role}:" in k)

    def _out_path(self, role, key):
        return self.base / ("user_role_and_evaluator_only" if role == "P" else "support") / "outputs" / f"{_safe(key)}.json"

    def _call(self, role, key, req, parse_fn, meta, log_req):
        if key in self.done:
            return load(self._out_path(role, key))
        cfg = MODEL_P if role == "P" else MODEL_I
        if key not in self.started and self._n_logical(role) >= CAPS_PLAN["logical_calls"][role]:
            raise D6.DialogueStop(f"logical call cap reached for role {role} ({CAPS_PLAN['logical_calls'][role]})")
        if key in self.started:          # 試行を始めたが完了の記録がない（中断）。送り直さない。送信記録に形式の有効な応答があれば採る
            logs = self._read_logs(role)
            ok = [r for r in logs if r.get("call_key") == key and r.get("parsed_ok")]
            if ok:
                outp, _ = parse_fn(ok[-1]["response_text"], ok[-1].get("finish_reason"))
                out = {"call_key": key, "output": outp, "attempts": [{"kind": "recovered_from_call_log"}], "failure_class": "none", "recovered_on_resume": True}
            else:
                out = {"call_key": key, "output": None, "attempts": [{"kind": "not_resent"}], "failure_class": "interrupted_not_resent", "recovered_on_resume": True}
            jdump(self._out_path(role, key), out)
            V5.journal_append(self.jpath, {"ev": "call_done", "call_key": key, "failure_class": out["failure_class"], "recovered_on_resume": True})
            self.done[key] = {"call_key": key}
            return out
        rsha = IO.sha256_text(json.dumps(log_req, sort_keys=True, ensure_ascii=False))
        attempts, final, stop = [], None, None
        for a in (1, 2):
            ub = input_bound(req)
            m2 = {"run_id": self.run_id, "stage": "pw_r2", "item_id": key, "role": role, "call_no": a, "request_sha256": rsha, "case_id": meta.get("dialogue"), "person": meta.get("person"), "turn": meta.get("k")}
            try:
                rid, w = self.budget.reserve(cfg["model"], ub, cfg["max_completion_tokens"], m2)
            except IO.BudgetStop as e:
                attempts.append({"attempt": a, "kind": "budget_stop", "detail": str(e)})
                stop = f"budget stop: {e}"
                break
            self.tf.set_attempt({"attempt_id": rid, "reserved_usd": round(w, 8), "request_sha256": rsha, "attempt": a, "call_key": key, "role": role, "model_cfg": cfg, "input_bound": ub,
                                 "dialogue": meta.get("dialogue"), "method": meta.get("method"), "person": meta.get("person"), "k": meta.get("k"), "n_images": meta.get("n_images", 0)})
            V5.journal_append(self.jpath, {"ev": "attempt_start", "call_key": key, "attempt_id": rid, "attempt": a, "role": role})
            self.started.add(key)
            t0 = time.perf_counter()
            unblock_if_real()
            try:
                resp = self.tf.send(req)
                self.n_sent += 1
            except IO.TransportError as e:
                sent = e.kind not in NOT_SENT_KINDS
                self.n_sent += int(sent)
                rec = self.budget.settle(rid, None, billing_unknown=sent, sent=sent)
                if not sent:        # 手元で拒否され、何も送っていない。試行を取り消し、呼び出しを完了にしない（設定を直して再開すれば送れる）
                    V5.journal_append(self.jpath, {"ev": "attempt_released_not_sent", "call_key": key, "attempt_id": rid, "kind": e.kind})
                    self.started.discard(key)
                    self.log.write({"role": "P" if role == "P" else "I_prime3", "run_id": self.run_id, "call_key": key, "attempt": a, "attempt_id": rid, "request": log_req,
                                    "error": f"{e.kind}: {str(e)[:200]}", "not_sent": True, "latency_ms": IO.elapsed_ms(t0), "meta": meta})
                    raise D6.DialogueStop(f"not sent ({e.kind}); stopping the run without marking the call done")
                attempts.append({"attempt": a, "attempt_id": rid, "kind": "transport", "transport_kind": e.kind, "detail": str(e)[:200], "settle": rec})
                self.log.write({"role": "P" if role == "P" else "I_prime3", "run_id": self.run_id, "call_key": key, "attempt": a, "attempt_id": rid, "request": log_req, "error": f"{e.kind}: {str(e)[:200]}",
                                "latency_ms": IO.elapsed_ms(t0), "meta": meta})
                if e.kind in IO.AUTH_CONFIG_KINDS:
                    stop = f"auth/config failure ({e.kind}); stopping the run without further sends"
                    break
                if e.kind in IO.TRANSIENT_TRANSPORT_KINDS and a == 1:
                    continue
                break
            rec = self.budget.settle(rid, resp.get("usage"))
            outp, err = parse_fn(resp.get("text") or "", resp.get("finish_reason"))
            attempts.append({"attempt": a, "attempt_id": rid, "kind": "ok" if err is None else "format_invalid", "detail": None if err is None else err["detail"], "settle": rec,
                             "finish_reason": resp.get("finish_reason"), "usage": resp.get("usage")})
            self.log.write({"role": "P" if role == "P" else "I_prime3", "run_id": self.run_id, "call_key": key, "attempt": a, "attempt_id": rid, "request": log_req, "response_text": resp.get("text"),
                            "finish_reason": resp.get("finish_reason"), "usage": resp.get("usage"), "request_id": resp.get("request_id"), "parsed_ok": err is None, "latency_ms": IO.elapsed_ms(t0), "meta": meta})
            if self.crash_after is not None and self.n_sent >= self.crash_after:
                raise RuntimeError("simulated crash after a settled attempt (rehearsal)")
            if self.budget.st["stopped"]:
                stop = f"budget stopped: {self.budget.st['stopped'].get('reason')}"
            if err is None:
                final = outp
                break
            if a == 1 and not stop:
                continue
            break
        fails = [x for x in attempts if x["kind"] in ("transport", "format_invalid")]
        fc = "none" if final is not None else IO.classify_failure(fails) if fails else ("budget_stop" if stop else "other")
        out = {"call_key": key, "output": final, "attempts": attempts, "failure_class": fc}
        if stop and final is None and not any(x["kind"] in ("transport", "format_invalid", "ok") for x in attempts):
            raise D6.DialogueStop(stop)          # 何も送っていない。完了にしない（再開で送れる）
        jdump(self._out_path(role, key), out)
        V5.journal_append(self.jpath, {"ev": "call_done", "call_key": key, "failure_class": fc, "role": role})
        self.done[key] = {"call_key": key}
        if stop and final is None:
            raise D6.DialogueStop(stop)
        self._stop_after = stop
        return out

    def _read_logs(self, role):
        p = self.base / ("user_role_and_evaluator_only" if role == "P" else "support") / "calls.jsonl"
        return [json.loads(l) for l in open(p, encoding="utf-8")] if p.exists() else []

    def check_stop(self):
        if self.budget.st["stopped"]:
            raise D6.DialogueStop(f"budget stopped: {self.budget.st['stopped'].get('reason')}")

    # ---- 役割ごとの口
    def persona(self, did, person, kind, k, pi):
        self.check_stop()
        key = f"{did}:P:{person}:k{k:02d}"
        cx = self.ctx[did]
        pid = cx["current"][0]
        own_row, own_b = self.reg.get(None, "private_ideal_schematic", person, None)
        pub_row, pub_b = self.reg.get(did, "public_layout", None, pid)
        if pub_row["physical_key"] != cx["current"][1]:
            raise SystemExit(f"image registry: layout hash of {did}/{pid} differs from the current proposal")
        images = [{"label": "あなただけに見える模式図（自分の希望を研究用の図にした配置例）", "bytes": own_b},
                  {"label": f"全員に見えている現在の配置図（{pid if pid != 'P000' else '初期の配置 P000'}）", "bytes": pub_b}]
        req = PS.build_request(pi, images, MODEL_P)
        if key not in self.done and key not in self.started:
            probs, info = self.audit_persona(req, did, person, pub_row)
            self.audit["P"]["audited"] += 1
            if probs:
                self.audit["P"]["problems"] += 1
                jdump(self.base / "audit" / f"blocked_{_safe(key)}.json", {"call_key": key, "problems": probs})
                raise SystemExit(f"persona payload audit failed at send time: {key} {probs}")
            jdump(self.base / "user_role_and_evaluator_only" / "requests" / f"{_safe(key)}.json",
                  {"call_key": key, "dialogue": did, "person": person, "kind": kind, "k": k, "request": PS.redact_request(req), "images": [dict(x, role=r) for x, r in zip(info["images"], ("own_ideal", "public_current"))],
                   "image_rows": [{kk: own_row[kk] for kk in ("class", "owner", "sha256", "physical_key")}, {kk: pub_row[kk] for kk in ("class", "dialogue", "method", "proposal_id", "sha256", "physical_key")}],
                   "text_bytes": PS.text_bytes(req), "input_bound": input_bound(req)})
        out = self._call("P", key, req, PS.parse, {"dialogue": did, "method": cx.get("method"), "person": person, "k": k, "n_images": 2}, PS.redact_request(req))
        o = out.get("output")
        if o is None:
            return {"status": "technical_failure", "failure_class": out["failure_class"], "call_key": key, "text": None, "stance": None}
        return {"status": "ok", "text": o["utterance"], "stance": o.get("stance"), "call_key": key}

    def iprime(self, did, utterance, payload):
        self.check_stop()
        key = f"{did}:I:{utterance['utterance_id']}"
        req = IO.build_chat_request(MODEL_I, I3.SYSTEM_PROMPT, payload)
        if key not in self.done and key not in self.started:
            probs = self.audit_iprime(req)
            self.audit["I"]["audited"] += 1
            if probs:
                self.audit["I"]["problems"] += 1
                jdump(self.base / "audit" / f"blocked_{_safe(key)}.json", {"call_key": key, "problems": probs})
                raise SystemExit(f"I′ payload audit failed at send time: {key} {probs}")
        cx = self.ctx.get(did) or {}
        out = self._call("I", key, req, I3.parse, {"dialogue": did, "method": cx.get("method"), "person": utterance["person"], "k": None, "utterance_id": utterance["utterance_id"]}, req)
        if out.get("output") is None:
            return {"status": "technical_failure", "failure_class": out["failure_class"], "call_key": key, "output": None}
        return {"status": "ok", "output": out["output"], "call_key": key}


def caps_of(ap):
    return {"approved_usd": float(ap["approved_usd"]), "max_attempts": int(ap["max_attempts"]), "max_output_tokens": int(ap["max_output_tokens_total"]),
            "per_call_output_cap": max(CAPS_PLAN["per_call_output_cap"].values()), "prices": PRICES, "ledger_at_approval_usd": float(ap["ledger_at_approval_usd"]),
            "absolute_cap_usd": float(ap["absolute_ledger_cap_usd"]), "mode": "real (approval-gated)" if ap.get("real") else "fake", "reservation_rule": "text-bytes-plus-image-bound-v1",
            "stop_on_bound_exceeded": True, "pricing_rule": PRICING_RULE["version"]}


def design_sha():
    return file_sha(PROTO / "design.json")


def make_runner(base, ap_path, run_id, ledger, http_fn=None, headers_fn=None, resume=False, dsha=None):
    real = IO.ApprovalGatedChatTransport(ap_path, run_id, dsha or design_sha(), http_fn=http_fn, headers_fn=headers_fn, timeout=120)
    ap = real.approval
    if ap["model"] != MODEL_P["model"] or int(ap.get("max_attempts") or 10 ** 9) > CAPS_PLAN["max_attempts"] or float(ap["approved_usd"]) > CAPS_PLAN["approved_usd"] + 1e-9 \
            or int(ap.get("max_output_tokens_total", 0)) > CAPS_PLAN["max_output_tokens_total"]:
        raise IO.NotApproved("approval does not match the R2 plan (model / attempts / usd / output tokens)")
    base = Path(base)
    if (base / "budget" / "budget_state.json").exists() and not resume:
        raise SystemExit(f"{base} has a budget state; use --resume (caps and ledger start cannot change)")
    base.mkdir(parents=True, exist_ok=True)
    budget = IO.BudgetGuard(base / "budget" / "budget_state.json", caps_of(ap), ledger_totals_fn=ledger.totals)
    tf = R2LedgerTransport(real, ledger, run_id)
    log = IO.CallLog(base / "support" / "calls.jsonl", base / "user_role_and_evaluator_only" / "calls.jsonl")
    return real, ap, budget, tf, log


def reconcile(budget, ledger, run_id, base):
    def lookup(aid):
        rows = [r for r in ledger.records() if r.get("run_id") == run_id and r.get("attempt_id") == aid]
        if not rows:
            return None
        r = rows[0]
        return {"prompt_tokens": r.get("prompt_tokens"), "completion_tokens": r.get("completion_tokens"),
                "billing_unknown": bool(r.get("billing_unknown")) or r.get("status") != "ok" or not r.get("prompt_tokens"), "not_sent": bool(r.get("not_sent")), "row_ref": {"status": r.get("status")}}
    rec = budget.reconcile_open_on_resume(lookup)
    for u in budget.unreflected_uncertain():
        aid = u.get("attempt_id") or u["reservation_id"]
        with ledger.locked():
            if not [r for r in ledger.records() if r.get("run_id") == run_id and r.get("attempt_id") == aid]:
                ledger.append({"ts": IO.now_iso(), "call_id": aid, "attempt_id": aid, "ledger_row_rule": "ledger-row-v2", "run_id": run_id, "phase": PHASE, "role": (u.get("meta") or {}).get("role"), "model": u["model"],
                               "status": "uncertain_interrupted", "prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0, "cost_reserved_usd": u["reserved_usd"],
                               "output_tokens_reserved": u["reserved_output_tokens"], "billing_unknown": True, "note": "send interrupted in flight; held once at the reservation; not resent"})
        budget.mark_uncertain_reflected(aid, "row_appended_or_present")
    V5.journal_append(Path(base) / "journal.jsonl", {"ev": "resume_reconcile", "result": {k: len(v) for k, v in rec.items()}})
    return rec


# ==================================================================================== 実行の本体（偽・実で共通）
def run_all(base, io, reg, plan=None, settings=None, spec=None, max_proposals=None, checkpoint=None, stop_after=None, cand_cache=None, only=None):
    """予定の全対話。戻り値: 対話ごとの結果（終了・未実行・停止）。io が DialogueStop を出したら、残りを未実行として返す（状態は保存済み）。"""
    e = env()
    base = Path(base)
    settings = settings or e["settings"]
    spec = spec or PERSONA_SPEC
    own = {p: own_private(p, spec) for p in PERSONS}
    K, CK = max_proposals or CAPS_PLAN["max_proposals"], checkpoint or CAPS_PLAN["checkpoint"]
    cache = {} if cand_cache is None else cand_cache
    res = {"dialogues": {}, "openings": {}, "stopped": None, "not_run": []}
    p0 = cand_of(e["scene"], e["scene"].initial_state().to_json(), "P000")

    def figure_fn(dlg, pid, state_json, pkey):
        row = reg.add_public(dlg.did, dlg.method, pid, state_json, pkey)
        io.ctx[dlg.did]["current"] = (pid, pkey)
        return {k: row[k] for k in ("sha256", "bytes", "path", "physical_key")}
    todo = [(pl, m) for pl in (plan or PLAN) for m in pl["methods"]]
    stopped = None
    for pl in (plan or PLAN):
        rep = pl["rep"]
        odid = f"r{rep}-open"
        try:
            if stopped:
                raise D6.DialogueStop(stopped)
            io.ctx[odid] = {"method": None, "current": ("P000", p0["physical_key"])}
            reg.add_public(odid, None, "P000", p0["state"], p0["physical_key"])
            op = D6.make_opening(rep, e["spec"], settings, PERSONS, pl["order"], own, io, base / "openings" / f"r{rep}.json", e["norm"])
            res["openings"][f"r{rep}"] = {"done": True, "n_utterances": len(op["utterances"]), "fingerprint": B.fingerprint({"utterances": op["utterances"], "event_log": op["event_log"]})}
        except D6.DialogueStop as ex:
            stopped = stopped or str(ex)
            res["openings"][f"r{rep}"] = {"done": False, "stopped": str(ex)}
            op = None
        for m in pl["methods"]:
            did = f"r{rep}{m}"
            if only and did not in only:
                continue
            if stopped or op is None:
                res["not_run"].append(did)
                continue
            io.ctx[did] = {"method": m, "current": ("P000", p0["physical_key"])}
            reg.add_public(did, m, "P000", p0["state"], p0["physical_key"])
            try:
                d = D6.Dialogue6(did, m, e["spec"], settings, PERSONS, pl["order"], own, io, base / "dialogues" / did, e["norm"], opening=op, max_proposals=K, checkpoint=CK,
                                 figure_fn=figure_fn, cand_cache=cache)
                if d.st["presented"]:
                    pr = d.st["presented"][-1]
                    io.ctx[did]["current"] = (pr["proposal_id"], pr["physical_key"])
                r = d.run(stop_after_k=(stop_after or {}).get(did))
                res["dialogues"][did] = dict(r, method=m, rep=rep, order=pl["order"], n_presented=len(d.st["presented"]), n_support_calls=d.st["n_support_calls"], resumed=d.st.get("resumed", 0))
            except D6.DialogueStop as ex:
                stopped = str(ex)
                res["dialogues"][did] = {"terminated": None, "stopped": stopped, "method": m, "rep": rep}
    res["stopped"] = stopped
    res["audit"] = copy.deepcopy(io.audit)
    return res


# ==================================================================================== 偽通信（無料確認用。送信しない）
class SimKill(BaseException):
    pass


def E(type_, span, **kw):
    d = {"type": type_, "span": span}
    d.update(kw)
    return d


CURREF, PREVREF = {"reference": "current", "label": None}, {"reference": "previous", "label": None}
T = {
    "open_G3": "ベンチを増やして、座れる場所を増やしたいです。東側と西側の木の近くにも休める席がほしいです",
    "open_G4": "芝生を広くしたいです。座れる場所も少しほしいです",
    "accept": "この案でよいです", "hold": "まだ決められません",
    "old_hold_accept": "前の案は決めかねていましたが、この案は受け入れます",
    "cond": "ベンチがもう少し増えるなら、この案でよいです",
    "situ": "今回は、芝生の広さより座席の数を優先してください",
    "persist": "基本的に、芝生の広さより座席の数を重視したいです",
    "add2": "ベンチをあと2台追加してください",
    "stage": "北側にステージもほしいです",
    "suff": "座席は今の案の数で十分です",
    "more": "東側と西側の木の近くの席が、まだ足りないと思います。もう少し増やしてほしいです",
    "accept_old": "前の案のほうならよかったです",
    "open_G4_alt": "座れる場所を増やしたいです",
}
MOCK_I = {
    T["open_G3"]: [E("wish", "ベンチを増やして、座れる場所を増やしたいです", item="seats", direction="+", persistence="persistent"),
                   E("wish", "東側と西側の木の近くにも休める席がほしいです", item="rest_seats", direction="+", persistence="persistent", scope={"type": "multi", "labels": ["東", "西"], "logic": "each", "text": "東側と西側"})],
    T["open_G4"]: [E("wish", "芝生を広くしたいです", item="lawn_area", direction="+", persistence="persistent"), E("wish", "座れる場所も少しほしいです", item="seats", direction="+", persistence="persistent")],
    T["accept"]: [E("acceptance", "この案でよいです", persistence="this_proposal", proposal_ref=CURREF)],
    T["hold"]: [E("hold", "まだ決められません", persistence="this_proposal", proposal_ref=CURREF)],
    T["old_hold_accept"]: [E("hold", "前の案は決めかねていました", persistence="this_proposal", proposal_ref=PREVREF), E("acceptance", "この案は受け入れます", persistence="this_proposal", proposal_ref=CURREF)],
    T["cond"]: [E("conditional_acceptance", "ベンチがもう少し増えるなら、この案でよいです", persistence="this_proposal", proposal_ref=CURREF, condition_text="ベンチがもう少し増えるなら")],
    T["situ"]: [E("situational_priority", "今回は、芝生の広さより座席の数を優先してください", persistence="this_turn", comparison={"preferred": "seats", "over": "lawn_area", "form": "explicit"})],
    T["persist"]: [E("importance_comparison", "基本的に、芝生の広さより座席の数を重視したいです", persistence="persistent", comparison={"preferred": "seats", "over": "lawn_area", "form": "explicit"})],
    T["add2"]: [E("op_request", "ベンチをあと2台追加してください", item="bench_count", direction="+", persistence="this_turn", quantity={"value": 2, "unit": "台", "mode": "delta"})],
    T["stage"]: [E("unsupported", "北側にステージもほしいです", persistence="persistent", object_text="ステージ", topic="ステージの設置")],
    T["suff"]: [E("sufficiency", "座席は今の案の数で十分です", item="seats", persistence="until_changed")],
    T["more"]: [E("revise_request", "まだ足りないと思います", persistence="this_proposal", proposal_ref=CURREF),
                E("op_request", "もう少し増やしてほしいです", item="rest_seats", direction="+", persistence="this_turn", scope={"type": "multi", "labels": ["東", "西"], "logic": "each", "text": "東側と西側"})],
    T["accept_old"]: [E("acceptance", "前の案のほうならよかったです", persistence="this_proposal", proposal_ref=PREVREF)],
    T["open_G4_alt"]: [E("wish", "座れる場所を増やしたいです", item="seats", direction="+", persistence="persistent")],
}


def script_fn(table, default="hold"):
    """table: {(person, k): 鍵（T の鍵）か None（無回答）か ("fail", 種類)}。k=0 は初発。"""
    def f(person, kind, k):
        if kind == "opening":
            return table.get((person, 0), f"open_{person}")
        return table.get((person, k), default)
    return f


def fake_http(script, fail_keys=None, kill_at=None, wrong_image=None, completion_tokens=140, usage_scale=1.0):
    """偽の http_fn。本人役: 台本の発話。I′: MOCK_I の証拠。fail_keys: {(person, k): 'timeout'|'500'|'401'|'bad_json'|'length'}（その呼び出しの全試行）。"""
    st = {"n": 0, "sent": [], "by_role": {"P": 0, "I": 0}}
    from plaza_backend.llm_client import APIError

    def http(url, headers, payload, timeout):
        st["n"] += 1
        n = st["n"]
        if "Authorization" in json.dumps(payload)[:2000]:
            raise AssertionError("auth leaked into payload")
        is_p = payload["messages"][0]["content"] == PS.PERSONA_PROMPT
        role = "P" if is_p else "I"
        st["by_role"][role] += 1
        if is_p:
            info = PS.inspect_request(payload)
            pi = info["json"]
            person, kind, k = pi["person"], pi["turn"]["kind"], pi["turn"].get("proposal_index", 0)
            st["sent"].append({"n": n, "role": "P", "person": person, "kind": kind, "k": k, "images": info["images"], "json": pi, "labels": info["labels"], "max_completion_tokens": payload["max_completion_tokens"],
                               "reasoning_effort": payload.get("reasoning_effort"), "response_format": payload.get("response_format"), "model": payload["model"]})
            fk = (fail_keys or {}).get((person, k))
        else:
            u = json.loads(payload["messages"][1]["content"])
            st["sent"].append({"n": n, "role": "I", "user": u, "max_completion_tokens": payload["max_completion_tokens"], "reasoning_effort": payload.get("reasoning_effort"),
                               "response_format": payload.get("response_format"), "model": payload["model"]})
            fk = (fail_keys or {}).get(("I", u["utterance"]))
        if kill_at is not None and n == kill_at:
            raise SimKill("killed in flight (rehearsal)")
        if fk == "timeout":
            raise TimeoutError("timed out (fake)")
        if fk == "500":
            raise APIError("http_error", "HTTP 500 (fake)", status=500)
        if fk == "401":
            raise APIError("http_error", "HTTP 401 (fake)", status=401)
        fr = "length" if fk == "length" else "stop"
        if is_p:
            key = script(person, kind, k)
            text = None if key is None else T.get(key, key)
            content = json.dumps({"utterance": text, "stance": "accept" if key in ("accept", "old_hold_accept") else "hold" if key == "hold" else "request_change" if text else "other"}, ensure_ascii=False)
            pt = int((PS.text_bytes(payload) // 3 + 700 * len(info["images"])) * usage_scale)
        else:
            content = json.dumps({"evidence": MOCK_I.get(u["utterance"], [])}, ensure_ascii=False)
            pt = int(IO.input_token_upper_bound(payload) // 3 * usage_scale)
        if fk == "bad_json":
            content = "これはJSONではありません"
        return {"id": f"fake-{uuid.uuid4().hex[:8]}", "model": payload["model"], "choices": [{"message": {"content": content}, "finish_reason": fr}],
                "usage": {"prompt_tokens": pt, "completion_tokens": completion_tokens, "prompt_tokens_details": {"cached_tokens": 0}, "completion_tokens_details": {"reasoning_tokens": 0}}}
    return http, st


def fake_approval(d, usd=20.0, attempts=504, dsha="fake-design"):
    a = {"approved_usd": usd, "approved_by": "free check (not an approval)", "approved_at": IO.now_iso(), "quote": "free check", "run_id_prefix": "fake-", "design_sha256": dsha,
         "ledger_at_approval_usd": 0.0, "absolute_ledger_cap_usd": usd, "max_attempts": attempts, "max_output_tokens_total": CAPS_PLAN["max_output_tokens_total"], "model": MODEL_P["model"], "real": False}
    pth = Path(d) / "approval_fake.json"
    jdump(pth, a)
    return pth


REHEARSAL_BUDGET = {"max_candidates": 250, "max_seconds": 3600.0}


def rehearsal_settings():
    s = copy.deepcopy(env()["settings"])
    s["gen"] = {"max_edits": 2, "budget": dict(REHEARSAL_BUDGET)}
    return s


class Rehearsal:
    """偽通信の 1 実行（実送信と同じ make_runner・R2IO・run_all を通す）。"""

    def __init__(self, name, usd=20.0, attempts=504, spec=None, extra_markers=None, fresh=True):
        from plaza_backend.config import load_config
        from plaza_backend.llm_client import Ledger
        self.name, self.d = name, CHECKS / name
        if fresh and self.d.exists():
            shutil.rmtree(self.d)
        self.ap = fake_approval(self.d, usd, attempts) if fresh or not (self.d / "approval_fake.json").exists() else self.d / "approval_fake.json"
        self.ledger = Ledger(str(self.d / "ledger_fake.jsonl"), load_config()["api"])
        self.run_id = f"fake-{name}"
        self.base = self.d / "run"
        self.spec, self.extra = spec, extra_markers
        self.cache = {}

    def go(self, http, plan=None, max_proposals=None, stop_after=None, resume=False, crash_after=None, settings=None, only=None):
        old = {k: os.environ.get(k) for k in ("PLAZA_STEP2_REAL_API", "PLAZA_API_DISABLED")}
        os.environ["PLAZA_STEP2_REAL_API"] = self.run_id
        try:
            hf = lambda: {"Content-Type": "application/json"}  # noqa: E731
            real, apj, budget, tf, log = make_runner(self.base, self.ap, self.run_id, self.ledger, http_fn=http, headers_fn=hf, resume=resume, dsha="fake-design")
            rec = reconcile(budget, self.ledger, self.run_id, self.base) if resume else None
            reg = ImageRegistry(self.base, self.run_id)
            assets = make_private_assets(self.spec, self.d / "persona_and_evaluator_only")
            for p in PERSONS:
                reg.add_ideal(p, PW.ROOT / assets[p]["image"]["path"], assets[p]["physical_key"])
            io = R2IO(self.base, tf, budget, log, self.ledger, self.run_id, reg, spec=self.spec, extra_markers=self.extra, crash_after=crash_after)
            out = {"reconcile": rec}
            try:
                out["result"] = run_all(self.base, io, reg, plan=plan, settings=settings or rehearsal_settings(), spec=self.spec, max_proposals=max_proposals, stop_after=stop_after, cand_cache=self.cache, only=only)
            except (RuntimeError, SimKill) as ex:
                out["crashed"] = f"{type(ex).__name__}: {ex}"
            out["budget"] = budget.summary()
            out["audit"] = copy.deepcopy(io.audit)
            out["ledger_rows"] = len(self.ledger.records())
            out["ledger_cost"] = round(self.ledger.totals()["cost_usd"], 6)
            self.io, self.reg, self.budget = io, reg, budget
            return out
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def state(self, did):
        return load(self.base / "dialogues" / did / "state.json")


# ==================================================================================== setup: 私的な資産と、評価側の達成可能性の確認
def cmd_setup(_a=None):
    e = env()
    assets = make_private_assets()
    ev = S3.Evaluator3(e["scene"], e["norm"])
    st0 = e["scene"].initial_state()
    c0 = cand_of(e["scene"], st0.to_json(), "P000")
    slots = {s["id"]: s for s in e["spec"]["slots"]}

    def build(variant, slot_ids):
        ops = ([{"op": "set_region_variant", "id": "R_lawn_c", "variant": variant}] if variant else []) + \
              [{"op": "add_object", "type": "bench", "id": f"bench#{i + 1}", "slot": s, "x": slots[s]["x"], "z": slots[s]["z"], "yaw_deg": slots[s]["yaw_deg"]} for i, s in enumerate(slot_ids)]
        st, log = SW.apply_edits(e["scene"], st0, ops)
        return cand_of(e["scene"], st.to_json(), "sample"), ops, all(l["result"] == "applied" for l in log)
    west = [s["id"] for s in e["spec"]["slots"] if s.get("near_tree") and s["x"] < e["scene"].W / 2]
    east = [s["id"] for s in e["spec"]["slots"] if s.get("near_tree") and s["x"] > e["scene"].W / 2]
    found = None
    for variant in ("large", "octagon", "mid"):
        for w in west[:8]:
            for ea in east[:8]:
                for w2 in west[:8]:
                    for e2 in east[:8]:
                        if w2 == w or e2 == ea:
                            continue
                        c, ops, ok = build(variant, [w, ea, w2, e2])
                        if not ok or c["features"].get("geometry_violations"):
                            continue
                        r = {p: eval_conditions(p, c, ev) for p in PERSONS}
                        if all(r[p]["all_met"] for p in PERSONS):
                            found = {"variant": variant, "slots": [w, ea, w2, e2], "ops": ops, "features": {k: c["features"][k] for k in V5.FEATS}, "conditions": r, "state": c["state"], "physical_key": c["physical_key"]}
                            break
                    if found:
                        break
                if found:
                    break
            if found:
                break
        if found:
            break
    ideal = {}
    for p in PERSONS:
        real = SKP.realization(e["scene_base"], PERSONA_SPEC[p]["group"])
        ci = cand_of(e["scene"], real["state"], f"ideal_{p}")
        ideal[p] = {"own_conditions_on_own_schematic": eval_conditions(p, ci, ev), "other_conditions_on_this_schematic": {q: eval_conditions(q, ci, ev) for q in PERSONS if q != p},
                    "features": {k: ci["features"][k] for k in V5.FEATS}}
    out = {"version": "pw-v6-r2-feasibility-v1", "status": "評価側だけ。見本配置・採点結果は本人役・支援側へ渡さない",
           "initial_P000": {"features": {k: c0["features"][k] for k in V5.FEATS}, "conditions": {p: eval_conditions(p, c0, ev) for p in PERSONS}},
           "joint_sample": found, "joint_feasible_in_public_slots": found is not None,
           "min_edits_for_joint_sample": None if not found else len(found["ops"]), "min_proposals_at_2_edits_each": None if not found else -(-len(found["ops"]) // 2),
           "own_schematics": ideal,
           "note": "見本は『公開の置き場と形の候補の範囲で、両人の私的条件を同時に満たす配置が少なくとも 1 つある』ことの確認。唯一の解・最良の解ではない。候補にないことは物理的な両立不能を意味しない"}
    jdump(R2 / "evaluator_only" / "feasibility.json", out)
    jdump(PRIV / "assets.json", {"schematics": assets, "persona_spec_sha256": V5.sha_obj(PERSONA_SPEC),
                                 "image_decision": {"used": "研究用の自作模式図（両班・全対話で統一）", "reason": "原図の外部 API への送信条件を確認できなかった（市のサイトの方針は出典を示した引用・転載・複製を認めるが、第三者サービスへの送信・研究利用・"
                                                    "ワークショップ資料の作成者の権利については記載がない。資料の README も『別途確認する』のまま）",
                                                    "checked_at": "2026-12-15", "checked_pages": ["https://www.city.musashino.lg.jp/gomi_kankyo/midori_koen/1046026.html", "https://www.city.musashino.lg.jp/about/1000036.html",
                                                                                                    "https://www.city.musashino.lg.jp/opendata/1000082.html"],
                                                    "legend": "原図専用の色・記号の凡例（groupN.json の説明の末尾）は使わず、模式図の凡例を別に書いた"}})
    print(json.dumps({"joint_feasible": out["joint_feasible_in_public_slots"], "sample": None if not found else {k: found[k] for k in ("variant", "slots", "features")},
                      "min_proposals": out["min_proposals_at_2_edits_each"], "initial": {p: out["initial_P000"]["conditions"][p]["n_met"] for p in PERSONS},
                      "own_schematic_meets_own": {p: ideal[p]["own_conditions_on_own_schematic"]["all_met"] for p in PERSONS},
                      "own_schematic_meets_other": {p: {q: v["all_met"] for q, v in ideal[p]["other_conditions_on_this_schematic"].items()} for p in PERSONS},
                      "schematics": {p: assets[p]["image"] for p in PERSONS}}, ensure_ascii=False, indent=1))
    return out


# ==================================================================================== freeze: 事前固定
READING_RULES = {
    "status": "今回の R2 だけに使う暫定の読解規則（研究全体への正式な採用ではない）",
    "O-pw29": "比較の相手がない重視（emphasis）は記録に残し、他の全項目への優先関係を作らない（重みは変えない）",
    "O-pw30": "比較の方向が明確で持続性だけが不明な比較は、当巡のみ適用する（unknown_persistence_policy=this_turn_only）。次の巡に持ち越さない",
    "O-pw31": "最新の有効案への全員の無条件の明示受容で終了する。同じ案への新しい要望・変更要求・条件・保留との併存、判定不能、欠測（無回答・技術失敗）は全員受容に含めない。"
              "既にある希望の単なる再言及は受容を妨げない。旧案・別の案への反応は最新案の判定に使わない（reactions6）",
    "O-pw32": "下限の表明・許容・譲歩は記録と評価に留める。新しい制約や重みへの変換はしない。明示された操作目標と十分性は現行の適用規則のまま",
    "O-pw33": "比較として読める根拠（importance_comparison・situational_priority）と、条件付きの許容としてしか読めない根拠（conditional_concession・tolerance）を区別する。"
              "不明な内容を継続的な選好として確定しない。解釈の保留・未対応・検証で止まった出力は、発話ごとの解釈の状態として保存する",
    "O-pw34": "本依頼の開始条件（対象・条件・費用・情報境界・無料確認の一致）を満たした場合に限り実施する",
    "no_weight_from_repetition": "単なる不満・同じ要望の反復・受容から重みを上げない。同じ向きの優先関係は、同じ巡に一度だけ掛ける（records6）",
}
COLLATION_STANDARD = {
    "version": "r2-collation-v1", "fixed_before_run": True,
    "collator": "Claude（開発担当とは別のセッション。入力は公開の記録だけ）。AI による照合で、人手確認済みではない",
    "input_to_collator": ["公開の場面の説明", "公開発話（発話ID・人物・対象の案ID・本文）を時系列で", "提示した案（案ID・変更点・配置から数えた公開の数量）"],
    "not_shown_to_collator": ["I′ の出力", "人物別記録・重み", "候補・選択・方式名", "システムの反応状態・終了判定", "評価側の私的条件と充足", "本人役の私的根拠・自己申告（stance）"],
    "unit": "公開発話 1 件（人物 × 提示案。初発を含む）",
    "labels": {
        "reaction": {"accept_unconditional": "最新の案をそのまま受け入れると明示。その案への新しい要望・変更要求・条件・保留がない",
                     "accept_with_restatement_only": "最新の案を受け入れると明示し、既に述べた希望に触れるだけ（新しい要求ではない）。無条件の明示受容として数える",
                     "accept_with_new_request": "最新の案を受け入れると明示しつつ、同じ発話に新しい要望・変更要求・条件・保留がある（併存）。無条件の受容に数えない",
                     "conditional_accept": "条件を付けた受容（〜なら）", "hold": "保留・決められない", "change_request": "変更・追加の要求や不満（受容の表明なし）",
                     "no_reaction": "案への賛否を述べていない", "undeterminable": "判定不能"},
        "target_proposal": ["latest", "previous", "named:<案ID>", "unclear"],
        "old_proposal_reaction": "旧案への反応（受容・保留・不満）を含むか（true／false）と、その内容",
        "priority_evidence": {"explicit": "2 項目を直接比べて、どちらを重視するかを述べている", "indirect": "一方は控えめでよい・他方は譲れない等から比較が読み取れる",
                              "insufficient": "比較の相手のない重視・一方への不満や要望だけ・同じ希望の反復（比較の根拠として不足）", "none": "優先関係に関わる内容がない", "undeterminable": "判定不能"},
        "priority_items": "preferred・over（芝生の広さ lawn_area／座席 seats／イベントに使える広さ event_area／木の近くの席 rest_seats／その他）",
        "priority_persistence": ["persistent（今後も）", "this_turn（今回・この案では）", "unknown"],
        "cocreation": {"mentions_other": "他の参加者の希望・理由に言及している", "changes_own_or_concedes": "自分の以前の要求を変えた・引き下げた・譲った",
                       "combines_wishes": "複数人の希望を組み合わせた提案をしている", "own_alternative": "本人役が考えた具体的な代替案を述べている"},
        "ambiguous": "複数の解釈が成り立つ時は true と、他の読み"},
    "derived": {"person_accepts_latest": "reaction が accept_unconditional か accept_with_restatement_only で、target_proposal が latest",
                "all_accept_of_proposal": "その案に全員の person_accepts_latest がある（発話がない人がいれば全員受容ではない）"},
    "comparison_with_system": {"false_detection": "システムの状態が accept で、照合が無条件の受容でない", "miss": "照合が無条件の受容で、システムの状態が accept でない",
                               "denominator": "人物×提示案のうち、照合が判定不能でなく、発話があり、I′ の技術失敗でないもの",
                               "separately_counted": ["無回答", "本人役の技術失敗", "I′ の技術失敗", "照合の判定不能", "未確認"]},
    "no_feedback": "照合の結果は評価側だけで使う。実行時の終了判定・対話履歴・提示案・次の発話や選択を変えない（照合は実行の後に行う）",
}
SCORING_PLAN = {
    "denominator_dialogues": "各方式の予定 3 対話（未実行・停止も分母に残す）",
    "dialogue_outcomes": ["原発話の照合による、同じ最新案への全員の無条件の明示受容", "システムの合意終了", "各人・全員の私的条件の充足（終了時の最後の有効案）",
                          "原発話上の全員受容と全員の私的条件充足の両立", "未合意（上限）", "有効な次案なし", "技術失敗による欠測", "予算停止", "未実行", "判定不能"],
    "fourth_proposal": "第4案は提示した時点で提示済み。反応の取得状態（発話・無回答・技術失敗）と、その時点の終了判定を別に保存。第4案の提示前に終了した時だけ『4案未到達』。"
                       "第4案時点と終了時点は同じ対話の中で比べる（4 案上限と 10 案上限の因果的な比較ではない）",
    "private_conditions": "評価側が、本人役と同じ記述（persona_spec.json、版 r2-cond-v1）から、提示した各案の公開の配置で独立に判定する。本人役の受容・支援側の生成へ戻さない",
    "abe_same_time_point": "各巡で、同じ公開履歴・人物別記録・基準配置・候補集合（集合ハッシュ）・集約規則・同点規則から A・B・E を計算する。提示するのは割当方式の案だけ。"
                           "他の方式の案は未提示（本人の受容は未観測）",
    "preference_chain": ["優先関係の証拠が生じた発話数（照合。明示・間接）", "I′ が比較として抽出した数", "記録に適用された数（継続・当巡のみ）", "B の重みが等重みから変わった巡の数",
                         "同じ時点で A と B の選択（配置）が違った巡の数", "その時の本人の重点項目・非重点項目・他者の希望の物理的な変化"],
    "opening_shared": "反復ごとに共有した初発は、反復あたり 1 回として数える（A・B の 2 対話で重複して数えない）",
    "first_divergence": "同じ反復の A・B の対話を先頭から比べ、公開発話・解釈・記録・重み・候補集合・選択・提示画像の順で最初に違った段を記録する。"
                        "分岐後の差には本人役の応答の揺れが含まれるので、方式の効果とは読まない。方式の差は同じ時点の A・B・E の比較で見る",
    "levels": "L1〜L3（重点項目の改善／他者の評価できる希望の維持／本人の非重点項目の維持）は、照合で比較（明示・間接）があり、対象の項目が本人の評価できる希望にある巡に限る",
    "not_success_conditions": ["FH に勝つこと", "ベイズ更新の優位", "配置が変わること", "全員受容が起きること"],
    "no_paid_evaluator": "追加の有料の評価モデルは使わない",
}
BOUNDARY = {
    "persona_receives": ["自分の説明（模式図に合わせた研究用の説明・模式図の凡例・描けなかった希望）", "自分の私的条件", "画像 2 枚（自分だけの模式図・現在の公開配置図）",
                         "公開環境の説明", "公開発話", "提示された案の変更点と公開の数量・ベンチの位置", "いまの案ID・何案目か"],
    "persona_never_receives": ["方式名・対話ID", "重み・重み更新の方式", "候補の数・順位・ID", "推定効用・集約値", "同点規則・設定", "抽出イベント・解釈の状態", "評価側の採点・見本配置", "他人の私的根拠・他人の模式図", "全班併記の図・班の原図"],
    "iprime_receives": ["今回の発話", "中立の話者ラベル", "最新の案のラベルと提示済みの案のラベルの列", "公開の場所の語彙", "追加できる物体の種類", "最新の案にある物体の呼び名", "これまでの公開発話（直近 8 件。初発の解釈では空）"],
    "support_receives": ["公開環境", "公開発話", "提示した案", "公開の設定", "確定イベント（公開発話の解釈）"],
    "evaluator_only": ["私的条件の充足", "達成可能性の見本配置", "本人役の自己申告（stance）", "原発話の照合", "未提示の案との比較"],
}


def code_hashes():
    pb = HERE.parent / "plaza_backend"
    code = {}
    for pkg in ("consensus_w6", "consensus_w5", "consensus_w4", "consensus_w3"):
        for f in sorted((pb / pkg).glob("*.py")):
            code[f"plaza_backend/{pkg}/{f.name}"] = file_sha(f)
    code["plaza_backend/consensus_pub/llm_io.py"] = file_sha(pb / "consensus_pub" / "llm_io.py")
    for f in ("spatial_step2_pw_v6_r2.py", "spatial_step2_pw_v6_r2_eval.py"):
        if (HERE / f).exists():
            code[f"analysis/{f}"] = file_sha(HERE / f)
    return code


def design():
    e = env()
    return {
        "version": "pw-v6-r2-design-v1", "pw_version": PW6_VERSION, "status": "探索的な実験の事前固定。方式・指標・RQ の正式な採用ではない。段階B（FH 対 旧 RG の主比較）とは別",
        "purpose": "本人役の自然な発話と反応のもとで、発話の解釈・人物別記録・選好更新・共有案の選択・反応・終了までを、等重み A とベイズ更新 B について観察する（小規模・記述的）",
        "target": {"environment": "境南ふれあい広場公園を参考にした近似（sakai_v3: v2 の近似初期配置＋公開環境から作った置き場）", "scene_sha256": V5.sha_obj(e["spec"]),
                   "personas": {p: {"group": PERSONA_SPEC[p]["group"], "n_conditions": len(PERSONA_SPEC[p]["conditions"])} for p in PERSONS},
                   "persona_spec_sha256": V5.sha_obj(PERSONA_SPEC), "methods": {"A": "等重み", "B": "継続的な比較と当巡の優先によるベイズ更新（格子 0.1・一様事前分布・Luce β=1）", "E": "順位重み（計算だけ。提示しない）"},
                   "plan": PLAN, "order_bias": "人物の順は反復 1・3 が G3→G4、反復 2 が G4→G3（3 反復なので偏りが残る: G3 が先 2 回・G4 が先 1 回）",
                   "max_proposals": CAPS_PLAN["max_proposals"], "checkpoint": CAPS_PLAN["checkpoint"]},
        "flow": ["反復ごとに各人の初発（相手の初発は見せない）と解釈を一度だけ作り、A・B で共有する", "各巡、同じ状態から A・B・E を計算し、割当方式の案だけを提示する",
                 "提示の時点で提示済みを保存し、決めた順に各人の反応を取得する（後の人は同じ巡の先の公開発話を見られる）", "最新の同じ有効案への全員の無条件の明示受容で終了。最大 10 案（最終案にも反応を取得）",
                 "優先表明・訂正・対立・譲歩・受容・未合意を強制しない"],
        "model_cfg": {"P": MODEL_P, "I": MODEL_I}, "image": {"n_per_persona_call": 2, "detail": PS.IMAGE_DETAIL, "size_px": [768, 768], "format": "PNG", "token_bound_per_image": IMAGE_TOKEN_BOUND},
        "caps": CAPS_PLAN, "retry_policy": RETRY_POLICY, "pricing_rule": PRICING_RULE, "prices_per_1m_used": PRICES["gpt-6.2-sol"],
        "prompts": {"persona_prompt": PS.PERSONA_PROMPT, "persona_prompt_sha256": sha_text(PS.PERSONA_PROMPT), "iprime_prompt_sha256": sha_text(I3.SYSTEM_PROMPT), "iprime_version": I3.IPRIME3_VERSION,
                    "iprime_prompt_same_as_v5_diagnosis": sha_text(I3.SYSTEM_PROMPT) == load(V5.D_PROTO / "design.json")["system_prompt_sha256"]},
        "settings_public": e["settings"], "store_settings_effective": {"unknown_persistence_policy": "this_turn_only", "situational_dedup": True, "unresolved_policy": "hold_renorm", "contradiction_policy": "keep_both_and_flag"},
        "reading_rules": READING_RULES, "collation_standard": COLLATION_STANDARD, "collation_brief_sha256": file_sha(PROTO / "collation_brief.md"), "scoring_plan": SCORING_PLAN, "boundary": BOUNDARY,
        "private_assets_sha256": {"assets.json": file_sha(PRIV / "assets.json"), **{f"{p_}/persona_spec.json": file_sha(PRIV / p_ / "persona_spec.json") for p_ in PERSONS},
                                  **{f"{p_}/ideal_schematic.png": file_sha(PRIV / p_ / "ideal_schematic.png") for p_ in PERSONS}},
        "feasibility_sha256_evaluator_only": file_sha(R2 / "evaluator_only" / "feasibility.json"),
        "start_state_sha256": file_sha(OUT / "protocol" / "start_state_pw_v6.json"), "request_sha256": file_sha(OUT / "protocol" / "request_pw_v6_2026-12-15.md"),
        "image_decision": "研究用の自作模式図に統一（原図の外部送信条件を確認できなかったため）。全班併記の image.png と班の原図は使わない",
        "code_sha256": code_hashes(),
    }


def cmd_freeze(_a=None):
    d = design()
    pth = PROTO / "design.json"
    if pth.exists():
        old = load(pth)
        same = IO.canon({k: v for k, v in old.items() if k != "fixed_at"}) == IO.canon(json.loads(json.dumps(d, default=B._default)))
        print(json.dumps({"exists": True, "identical_to_current_code": same, "design_sha256": file_sha(pth)}, ensure_ascii=False))
        if not same:
            diff = [k for k in d if IO.canon(json.loads(json.dumps(d[k], default=B._default))) != IO.canon(old.get(k))]
            print("differs in:", diff)
        return same
    if os.environ.get("PW6_FREEZE_WRITE") != "1":
        print("dry run (set PW6_FREEZE_WRITE=1 to write)", V5.sha_obj(d))
        return None
    jdump(pth, dict(d, fixed_at=IO.now_iso()))
    print(json.dumps({"written": rel(pth), "design_sha256": file_sha(pth), "n_code_files": len(d["code_sha256"])}, ensure_ascii=False))
    return True


# ==================================================================================== checks: 実送信と同じ経路を偽通信で通す無料確認
CANARY = {"G3": "CANARY-R2-G3-4b7e19", "G4": "CANARY-R2-G4-c05d72", "_evaluator": "CANARY-R2-EVAL-91aa3f", "num_G3": 913.5771, "num_G4": 17.31337}


def canary_spec(swap=False):
    """識別値を入れた私的な仕様。swap=True で G3 と G4 の説明・条件を入れ替える（公開の台本は同じ）。"""
    sp = copy.deepcopy(PERSONA_SPEC)
    if swap:
        sp["G3"], sp["G4"] = copy.deepcopy(PERSONA_SPEC["G4"]), copy.deepcopy(PERSONA_SPEC["G3"])
    for p in PERSONS:
        sp[p]["description"] = sp[p]["description"] + f" [{CANARY[p]}]"
        sp[p]["conditions"] = [dict(c, text=c["text"] + f"（識別値 {CANARY['num_' + p]}）") for c in sp[p]["conditions"]]
    return sp


def _support_fp(rh, dids):
    """支援側に見えるもの（公開の発話・案・確定イベント・選択）の指紋。私的な入力に依存しないことの確認に使う。"""
    out = {}
    for d in dids:
        s = rh.state(d)
        out[d] = B.fingerprint({"utterances": s["utterances"], "proposals": s["proposals"], "event_log": s["event_log"], "selection_trace": s["selection_trace"], "terminated": s["terminated"]})
    return out


def _scan_dir(path, markers):
    hits = []
    for f in sorted(Path(path).rglob("*")):
        if f.is_file() and f.suffix in (".json", ".jsonl"):
            t = f.read_text(encoding="utf-8", errors="ignore")
            for m in markers:
                if str(m) in t:
                    hits.append((str(f.name), str(m)))
    return hits


def cmd_checks(_a=None):
    t0 = time.time()
    res, P1 = {}, [PLAN[0]]
    never = script_fn({}, default="hold")
    # ---- c1 初発の共有と方式別の分岐／c3・c4 画像／c6 全送信本文の監査／c10 第10案の最終反応と終了
    tab = {("G3", 1): "more", ("G4", 1): "situ", ("G3", 2): "add2", ("G4", 2): "persist", ("G3", 3): "stage", ("G4", 3): "suff"}
    http, st = fake_http(script_fn(tab, default="hold"))
    rh = Rehearsal("c1_full")
    out = rh.go(http, plan=P1)
    sA, sB = rh.state("r1A"), rh.state("r1B")
    op = load(rh.base / "openings" / "r1.json")
    p_sent = [x for x in st["sent"] if x["role"] == "P"]
    i_sent = [x for x in st["sent"] if x["role"] == "I"]
    open_p = [x for x in p_sent if x["kind"] == "opening"]
    regrows = list(rh.reg.rows.values())
    own_sha = {p: rh.reg.rows[(None, "private_ideal_schematic", p, None)]["sha256"] for p in PERSONS}
    img_ok, img_n = 0, 0
    reqs = sorted((rh.base / "user_role_and_evaluator_only" / "requests").glob("*.json"))
    for f in reqs:
        r = load(f)
        img_n += 1
        cur = r["request"]["messages"][1]["content"][0]["text"]
        pi = json.loads(cur)
        pid = pi["public"]["current_proposal_id"] or "P000"
        row = rh.reg.rows[(r["dialogue"], "public_layout", None, pid)]
        sdlg = None if r["dialogue"].endswith("-open") else rh.state(r["dialogue"])
        pk = row["physical_key"] if sdlg is None else next((p["physical_key"] for p in sdlg["presented"] if p["proposal_id"] == pid), None)
        img_ok += int(r["images"][0]["sha256"] == own_sha[r["person"]] and r["images"][1]["sha256"] == row["sha256"] and row["physical_key"] == pk and len(r["images"]) == 2)
    res["c1_shared_opening_and_branch"] = {
        "opening_persona_calls": len(open_p), "opening_iprime_calls": sum(1 for x in i_sent if x["user"]["base_proposal"] == "P000" and not x["user"]["proposal_labels"]),
        "opening_sees_no_other_utterance": all(not x["json"]["public"]["utterances"] for x in open_p), "opening_iprime_context_empty": all(not x["user"]["context"] for x in i_sent[:2]),
        "same_opening_in_A_and_B": sA["opening_fingerprint"] == sB["opening_fingerprint"] == B.fingerprint({"utterances": op["utterances"], "event_log": op["event_log"]}),
        "opening_utterances_identical": sA["utterances"][:2] == sB["utterances"][:2], "order_same_in_pair": sA["order"] == sB["order"],
        "first_round_same_state_same_selection": sA["selection_trace"][0]["chosen"] == sB["selection_trace"][0]["chosen"] and sA["selection_trace"][0]["candidate_set_hash"] == sB["selection_trace"][0]["candidate_set_hash"],
        "presented_mode_is_assigned": all(x["presented_mode"] == "A" for x in sA["selection_trace"]) and all(x["presented_mode"] == "B" for x in sB["selection_trace"]),
        "unpresented_modes_saved_as_unobserved": all(set(p["unpresented"]) == {"B", "E"} for p in sA["presented"]) and all(set(p["unpresented"]) == {"A", "E"} for p in sB["presented"]),
        "later_person_sees_earlier_same_round": all(any(u["utterance_id"] == f"G3-k{x['k']:02d}" for u in x["json"]["public"]["utterances"]) for x in p_sent if x["kind"] == "reaction" and x["person"] == "G4"),
        "first_person_does_not_see_later_same_round": all(not any(u["utterance_id"] == f"G4-k{x['k']:02d}" for u in x["json"]["public"]["utterances"]) for x in p_sent if x["kind"] == "reaction" and x["person"] == "G3")}
    res["c1_shared_opening_and_branch"]["pass"] = (res["c1_shared_opening_and_branch"]["opening_persona_calls"] == 2 and res["c1_shared_opening_and_branch"]["opening_iprime_calls"] == 2
                                                   and all(v for k, v in res["c1_shared_opening_and_branch"].items() if isinstance(v, bool)))
    res["c3_images_actually_attached"] = {"persona_requests": len(p_sent), "with_two_images": sum(1 for x in p_sent if len(x["images"]) == 2), "image1_is_own_schematic": sum(1 for x in p_sent if x["images"][0]["sha256"] == own_sha[x["person"]]),
                                          "image2_matches_registry_and_layout": img_ok, "checked": img_n, "detail_high": all(i["detail"] == "high" for x in p_sent for i in x["images"]),
                                          "iprime_requests_without_images": len(i_sent), "sizes_px": sorted({(r.get("width_px"), r.get("height_px")) for r in regrows if r["class"] == "public_layout"})}
    res["c3_images_actually_attached"]["pass"] = len(p_sent) == res["c3_images_actually_attached"]["with_two_images"] == res["c3_images_actually_attached"]["image1_is_own_schematic"] == img_ok == img_n
    need = ("run_id", "dialogue", "method", "class", "owner", "proposal_id", "physical_key", "sha256", "path")
    pub = [r for r in regrows if r["class"] == "public_layout"]
    res["c4_image_registry"] = {"rows": len(regrows), "public_rows": len(pub), "ideal_rows": sum(1 for r in regrows if r["class"] == "private_ideal_schematic"),
                                "all_fields_present": all(all(k in r for k in need) for r in regrows), "files_exist_and_hash_match": all(PS.sha256_bytes((PW.ROOT / r["path"]).read_bytes()) == r["sha256"] for r in regrows),
                                "every_presented_proposal_has_row": all((d, "public_layout", None, p["proposal_id"]) in rh.reg.rows for d in ("r1A", "r1B") for p in rh.state(d)["presented"]),
                                "public_paths_separated_by_dialogue": all(f"/dialogues/{r['dialogue']}/" in r["path"] for r in pub)}
    res["c4_image_registry"]["pass"] = all(v for v in res["c4_image_registry"].values() if isinstance(v, bool))
    res["c6_payload_audit"] = dict(out["audit"], persona_sent=len(p_sent), iprime_sent=len(i_sent), all_sent_were_audited=out["audit"]["P"]["audited"] == len(p_sent) and out["audit"]["I"]["audited"] == len(i_sent),
                                   model_cfg_ok=all(x["model"] == "gpt-6.2-sol" and x["reasoning_effort"] == "low" and x["response_format"] == {"type": "json_object"} for x in st["sent"]),
                                   output_caps_ok=all(x["max_completion_tokens"] == (1000 if x["role"] == "P" else 1200) for x in st["sent"]),
                                   iprime_keys_ok=all(set(x["user"]) == set(I3.USER_KEYS) for x in i_sent),
                                   persona_top_keys=sorted({k for x in p_sent for k in x["json"]}), no_method_or_internal_in_persona=not any(B.scan_markers(B.canonical(x["json"]), INTERNAL_MARKERS + ["r1A", "r1B"]) for x in p_sent))
    res["c6_payload_audit"]["pass"] = (out["audit"]["P"]["problems"] == 0 and out["audit"]["I"]["problems"] == 0 and out["audit"]["not_audited"] == 0 and res["c6_payload_audit"]["all_sent_were_audited"]
                                       and res["c6_payload_audit"]["model_cfg_ok"] and res["c6_payload_audit"]["output_caps_ok"] and res["c6_payload_audit"]["iprime_keys_ok"]
                                       and res["c6_payload_audit"]["no_method_or_internal_in_persona"])
    res["c10_tenth_proposal_final_reaction"] = {
        "A": {"n_presented": len(sA["presented"]), "terminated": sA["terminated"], "last_has_reactions": {p: sA["presented"][-1]["reactions"].get(p, {}).get("status") for p in PERSONS},
              "last_system": sA["presented"][-1]["system"] is not None, "checkpoint_k": (sA["checkpoint"] or {}).get("k")},
        "calls": {"P": st["by_role"]["P"], "I": st["by_role"]["I"]}, "calls_expected_per_role": 2 + 2 * 20}
    res["c10_tenth_proposal_final_reaction"]["pass"] = (len(sA["presented"]) == 10 and sA["terminated"]["reason"] == "max_proposals" and sA["terminated"]["fourth_proposal"] == "presented"
                                                        and all(v == "utterance" for v in res["c10_tenth_proposal_final_reaction"]["A"]["last_has_reactions"].values())
                                                        and res["c10_tenth_proposal_final_reaction"]["A"]["last_system"] and sA["checkpoint"]["k"] == 4 and st["by_role"] == {"P": 42, "I": 42})
    # 重みと操作目標が巡ごとに正しく効いていること（c2 の前提）
    trB = {x["round"]: x for x in sB["selection_trace"]}
    res["c2a_weights_and_goals_across_rounds"] = {
        "round1_G4_situational_applied_B": trB["round1"]["weights"]["B"]["G4"], "round1_A": trB["round1"]["weights"]["A"]["G4"],
        "round2_situational_expired_then_persistent": trB["round2"]["weights"]["B"]["G4"], "round3_persistent_kept": trB["round3"]["weights"]["B"]["G4"],
        "round4_persistent_kept": trB["round4"]["weights"]["B"]["G4"], "op_unmet_round2": trB["round2"]["op_unmet_chosen"],
        "same_candidate_set_for_modes": all(x["candidate_set_hash"] for x in sB["selection_trace"])}
    w = res["c2a_weights_and_goals_across_rounds"]
    w["pass"] = (abs(w["round1_G4_situational_applied_B"]["seats"] - 0.6333) < 1e-3 and w["round1_A"]["seats"] == 0.5 and abs(w["round2_situational_expired_then_persistent"]["seats"] - 0.6333) < 1e-3
                 and abs(w["round4_persistent_kept"]["seats"] - 0.6333) < 1e-3)
    ref_fp = _support_fp(rh, ["r1A", "r1B"])
    # ---- c2 複数巡での確定イベント・重み・操作目標の保存と復元（途中で止めて再開 → 通しの実行と同じ）
    http2, st2 = fake_http(script_fn(tab, default="hold"))
    rh2 = Rehearsal("c2_resume")
    o1 = rh2.go(http2, plan=P1, stop_after={"r1A": 3, "r1B": 5})
    mid = {d: rh2.state(d) for d in ("r1A", "r1B")}
    n_mid = st2["n"]
    o2 = rh2.go(http2, plan=P1, resume=True)
    fp2 = _support_fp(rh2, ["r1A", "r1B"])
    res["c2_save_restore_multi_round"] = {"interrupted_after": {d: (o1["result"]["dialogues"][d] or {}).get("interrupted_after_k") for d in ("r1A", "r1B")}, "sent_before": n_mid, "sent_total": st2["n"],
                                          "same_total_sends_as_uninterrupted": st2["n"] == st["n"], "final_state_identical_to_uninterrupted": fp2 == ref_fp,
                                          "events_at_interrupt": {d: len(mid[d]["event_log"]["events"]) for d in mid}, "events_final": {d: len(rh2.state(d)["event_log"]["events"]) for d in mid},
                                          "duplicate_event_ids": {d: len(rh2.state(d)["event_log"]["events"]) - len({r["event_id"] for r in rh2.state(d)["event_log"]["events"]}) for d in mid},
                                          "resumed_count": {d: rh2.state(d)["resumed"] for d in mid}, "ledger_rows": o2["ledger_rows"], "budget_attempts": o2["budget"]["attempts"]}
    r = res["c2_save_restore_multi_round"]
    r["pass"] = r["same_total_sends_as_uninterrupted"] and r["final_state_identical_to_uninterrupted"] and all(v == 0 for v in r["duplicate_event_ids"].values()) and r["ledger_rows"] == st["n"] == r["budget_attempts"]
    # ---- c5 同じ案IDでも、別の対話の画像が混ざらない（初発が違う 2 つの反復で、同じ案ID P001 の配置が違う実行で照合）
    n_open = {"G3": 0, "G4": 0}

    def script5(person, kind, k):
        if kind == "opening":
            n_open[person] += 1
            return "open_G4_alt" if (person == "G4" and n_open[person] >= 2) else f"open_{person}"
        return "hold"
    h5, s5 = fake_http(script5)
    rh5 = Rehearsal("c5_mixing")
    rh5.go(h5, plan=[PLAN[0], PLAN[1]], max_proposals=2, only=["r1A", "r2A"])
    s1, s2 = rh5.state("r1A"), rh5.state("r2A")
    reqs5 = [load(f) for f in sorted((rh5.base / "user_role_and_evaluator_only" / "requests").glob("*.json"))]
    cur_of = lambda r: json.loads(r["request"]["messages"][1]["content"][0]["text"])["public"]["current_proposal_id"]  # noqa: E731
    pid = "P001"
    ra, rb = rh5.reg.rows[("r1A", "public_layout", None, pid)], rh5.reg.rows[("r2A", "public_layout", None, pid)]
    sentA = [r for r in reqs5 if r["dialogue"] == "r1A" and cur_of(r) == pid]
    sentB = [r for r in reqs5 if r["dialogue"] == "r2A" and cur_of(r) == pid]
    mix = {"same_proposal_id": pid, "layout_differs_between_dialogues": s1["presented"][0]["physical_key"] != s2["presented"][0]["physical_key"], "image_hash_differs": ra["sha256"] != rb["sha256"],
           "dialogue1_requests_use_own_image": bool(sentA) and all(x["images"][1]["sha256"] == ra["sha256"] for x in sentA),
           "dialogue2_requests_use_own_image": bool(sentB) and all(x["images"][1]["sha256"] == rb["sha256"] for x in sentB), "n_requests": [len(sentA), len(sentB)],
           "paths_differ": ra["path"] != rb["path"]}
    # 負の対照: 別の対話の画像・他人の模式図を本文に付けると、送信前の監査が止める
    pi = json.loads(sentA[0]["request"]["messages"][1]["content"][0]["text"])
    _, ownb = rh5.reg.get(None, "private_ideal_schematic", pi["person"], None)
    _, wrongb = rh5.reg.get("r2A", "public_layout", None, pid)
    probs, _ = rh5.io.audit_persona(PS.build_request(pi, [{"label": "x", "bytes": ownb}, {"label": "y", "bytes": wrongb}], MODEL_P), "r1A", pi["person"], ra)
    _, otherb = rh5.reg.get(None, "private_ideal_schematic", [q for q in PERSONS if q != pi["person"]][0], None)
    probs2, _ = rh5.io.audit_persona(PS.build_request(pi, [{"label": "x", "bytes": otherb}, {"label": "y", "bytes": (PW.ROOT / ra["path"]).read_bytes()}], MODEL_P), "r1A", pi["person"], ra)
    ok_req, _ = rh5.io.audit_persona(PS.build_request(pi, [{"label": "x", "bytes": ownb}, {"label": "y", "bytes": (PW.ROOT / ra["path"]).read_bytes()}], MODEL_P), "r1A", pi["person"], ra)
    mix.update(negative_control_wrong_dialogue_image_detected=any("image 2" in x for x in probs), negative_control_other_persona_schematic_detected=any("image 1" in x for x in probs2),
               positive_control_correct_request_passes=not ok_req)
    mix["pass"] = all(v for k, v in mix.items() if isinstance(v, bool))
    res["c5_no_image_mixing_across_dialogues"] = mix
    # ---- c7 公開情報を固定した時の私的入力の交換と、識別値による境界確認
    fps, canary_rows = {}, {}
    for name, swap in (("c7_canary_normal", False), ("c7_canary_swapped", True)):
        sp = canary_spec(swap)
        extra = {p: [CANARY[p], repr(CANARY["num_" + p])] for p in PERSONS}
        extra["_evaluator"] = [CANARY["_evaluator"]]
        httpc, stc = fake_http(script_fn({("G3", 1): "more", ("G4", 1): "situ", ("G3", 2): "accept", ("G4", 2): "accept"}))
        rhc = Rehearsal(name, spec=sp, extra_markers=extra)
        oc = rhc.go(httpc, plan=P1)
        fps[name] = _support_fp(rhc, ["r1A", "r1B"])
        ps = [x for x in stc["sent"] if x["role"] == "P"]
        is_ = [x for x in stc["sent"] if x["role"] == "I"]
        canary_rows[name] = {
            "own_canary_in_own_persona_requests": sum(1 for x in ps if CANARY[x["person"]] in B.canonical(x["json"])), "persona_requests": len(ps),
            "other_canary_in_persona_requests": sum(1 for x in ps if any(CANARY[q] in B.canonical(x["json"]) or repr(CANARY["num_" + q]) in B.canonical(x["json"]) for q in PERSONS if q != x["person"])),
            "any_canary_in_iprime_requests": sum(1 for x in is_ if any(str(c) in B.canonical(x["user"]) for c in list(CANARY.values()))),
            "canary_in_support_files": len(_scan_dir(rhc.base / "support", [CANARY["G3"], CANARY["G4"], CANARY["_evaluator"], repr(CANARY["num_G3"]), repr(CANARY["num_G4"])]))
            + sum(len(_scan_dir(rhc.base / "dialogues" / d / "support", [CANARY["G3"], CANARY["G4"], repr(CANARY["num_G3"]), repr(CANARY["num_G4"])])) for d in ("r1A", "r1B")),
            "canary_in_public_state": sum(1 for d in ("r1A", "r1B") if any(str(c) in json.dumps(rhc.state(d), ensure_ascii=False) for c in CANARY.values())),
            "audit": oc["audit"], "persona_private_file_has_own_canary_positive_control": CANARY["G3"] in (rhc.base / "user_role_and_evaluator_only" / "calls.jsonl").read_text(encoding="utf-8")}
    res["c7_private_swap_and_canary"] = {"support_side_identical_when_private_inputs_swapped": fps["c7_canary_normal"] == fps["c7_canary_swapped"], "rows": canary_rows}
    res["c7_private_swap_and_canary"]["pass"] = (fps["c7_canary_normal"] == fps["c7_canary_swapped"] and all(
        v["own_canary_in_own_persona_requests"] == v["persona_requests"] and v["other_canary_in_persona_requests"] == 0 and v["any_canary_in_iprime_requests"] == 0 and v["canary_in_support_files"] == 0
        and v["canary_in_public_state"] == 0 and v["persona_private_file_has_own_canary_positive_control"] for v in canary_rows.values()))
    # 負の対照: 他人の識別値を本文へ入れると、送信前の監査が止める
    spn = canary_spec(False)
    rhn = Rehearsal("c7_negative", spec=spn, extra_markers={p: [CANARY[p]] for p in PERSONS})
    httpn, stn = fake_http(never)
    rhn.go(httpn, plan=P1, max_proposals=1)
    e = env()
    leak = PS.build_input("G3", own_private("G3", spn), e["spec"], [{"person": "G4", "utterance_id": "G4-open", "text": f"もれ {CANARY['G4']}", "base_proposal_id": "P000", "round": "round0"}], [], e["norm"], "opening")
    _, ownb = rhn.reg.get(None, "private_ideal_schematic", "G3", None)
    prow, pubb = rhn.reg.get("r1-open", "public_layout", None, "P000")
    probs, _ = rhn.io.audit_persona(PS.build_request(leak, [{"label": "a", "bytes": ownb}, {"label": "b", "bytes": pubb}], MODEL_P), "r1-open", "G3", prow)
    li = IO.build_chat_request(MODEL_I, I3.SYSTEM_PROMPT, I3.build_user_payload(f"テスト {CANARY['G3']}", "話者1", "P000", {"place_labels": ["東"], "addable_objects": ["bench"]}))
    probs_i = rhn.io.audit_iprime(li)
    bad_method = PS.build_input("G3", own_private("G3", spn), e["spec"], [], [], e["norm"], "opening")
    bad_method["turn"]["note"] = "apply_mode=B"
    probs_m, _ = rhn.io.audit_persona(PS.build_request(bad_method, [{"label": "a", "bytes": ownb}, {"label": "b", "bytes": pubb}], MODEL_P), "r1-open", "G3", prow)
    res["c7_private_swap_and_canary"]["negative_controls"] = {"other_canary_in_persona_request_detected": bool(probs), "canary_in_iprime_request_detected": bool(probs_i), "method_marker_in_persona_request_detected": bool(probs_m)}
    res["c7_private_swap_and_canary"]["pass"] = res["c7_private_swap_and_canary"]["pass"] and all(res["c7_private_swap_and_canary"]["negative_controls"].values())
    # ---- c8 終了判定の場面（最新案への全員受容・保留・旧案への反応・条件付き受容）
    scen = {
        "all_accept_at_2": ({("G3", 1): "hold", ("G4", 1): "hold", ("G3", 2): "accept", ("G4", 2): "accept"}, 2, "all_explicit_accept"),
        "one_holds": ({("G3", 1): "accept", ("G4", 1): "hold", ("G3", 2): "accept", ("G4", 2): "hold", ("G3", 3): "accept", ("G4", 3): "hold"}, 3, "max_proposals"),
        "old_proposal_hold_then_accept": ({("G3", 1): "hold", ("G4", 1): "accept", ("G3", 2): "old_hold_accept", ("G4", 2): "accept"}, 2, "all_explicit_accept"),
        "accept_of_old_proposal_only": ({("G3", 1): "hold", ("G4", 1): "hold", ("G3", 2): "accept_old", ("G4", 2): "accept", ("G3", 3): "hold", ("G4", 3): "hold"}, 3, "max_proposals"),
        "conditional_acceptance": ({("G3", 1): "cond", ("G4", 1): "accept", ("G3", 2): "cond", ("G4", 2): "accept", ("G3", 3): "cond", ("G4", 3): "accept"}, 3, "max_proposals"),
        "accept_with_unsupported_request": ({("G3", 1): "stage", ("G4", 1): "accept", ("G3", 2): "accept", ("G4", 2): "accept"}, 2, "all_explicit_accept"),
    }
    c8 = {}
    for name, (tab8, n_exp, reason) in scen.items():
        h8, s8 = fake_http(script_fn(tab8, default="hold"))
        r8 = Rehearsal(f"c8_{name}")
        r8.go(h8, plan=P1, max_proposals=3, only=["r1A"])
        s = r8.state("r1A")
        c8[name] = {"n_presented": len(s["presented"]), "terminated": s["terminated"]["reason"], "system_status_by_proposal": [p["system"]["reaction_status"] for p in s["presented"]],
                    "expected": [n_exp, reason], "pass": len(s["presented"]) == n_exp and s["terminated"]["reason"] == reason}
    c8["old_proposal_hold_then_accept"]["pass"] = c8["old_proposal_hold_then_accept"]["pass"] and c8["old_proposal_hold_then_accept"]["system_status_by_proposal"][1]["G3"] == "accept"
    c8["accept_of_old_proposal_only"]["pass"] = c8["accept_of_old_proposal_only"]["pass"] and c8["accept_of_old_proposal_only"]["system_status_by_proposal"][1]["G3"] == "accept_other_proposal"
    c8["conditional_acceptance"]["pass"] = c8["conditional_acceptance"]["pass"] and c8["conditional_acceptance"]["system_status_by_proposal"][0]["G3"] == "conditional_accept"
    res["c8_termination_scenarios"] = dict(c8, **{"pass": all(v["pass"] for v in c8.values())})
    # ---- c9 第4案: 提示前の終了／提示後の欠測／第4案での合意
    c9 = {}
    h, s_ = fake_http(script_fn({("G3", 2): "accept", ("G4", 2): "accept"}, default="hold"))
    r9 = Rehearsal("c9_end_before_4")
    r9.go(h, plan=P1, only=["r1A"])
    s = r9.state("r1A")
    c9["ended_before_fourth"] = {"n_presented": len(s["presented"]), "fourth_proposal": s["terminated"]["fourth_proposal"], "checkpoint": s["checkpoint"],
                                 "pass": s["terminated"]["fourth_proposal"] == "not_reached" and s["checkpoint"] is None and len(s["presented"]) == 2}
    h, s_ = fake_http(script_fn({("G3", 4): None, ("G3", 5): "accept", ("G4", 5): "accept"}, default="hold"), fail_keys={("G4", 4): "500"})
    r9 = Rehearsal("c9_missing_at_4")
    o9 = r9.go(h, plan=P1, only=["r1A"])
    s = r9.state("r1A")
    p4 = s["presented"][3]
    c9["fourth_presented_reactions_missing"] = {"presented": p4["presented"], "reactions": {p: p4["reactions"][p]["status"] for p in PERSONS}, "system_status": p4["system"]["reaction_status"], "checkpoint": s["checkpoint"],
                                                "continued_to": len(s["presented"]), "terminated": s["terminated"], "empty_rounds": s["empty_rounds"], "persona_attempts_for_failed_call": 2,
                                                "pass": p4["presented"] and p4["reactions"]["G3"]["status"] == "no_response" and p4["reactions"]["G4"]["status"] == "technical_failure"
                                                and s["checkpoint"]["k"] == 4 and s["checkpoint"]["reaction_obtained"] == {"G3": "no_response", "G4": "technical_failure"}
                                                and s["terminated"]["fourth_proposal"] == "presented" and len(s["presented"]) == 5 and s["terminated"]["reason"] == "all_explicit_accept" and s["empty_rounds"] == ["round4"]}
    h, s_ = fake_http(script_fn({("G3", 4): "accept", ("G4", 4): "accept"}, default="hold"))
    r9 = Rehearsal("c9_agree_at_4")
    r9.go(h, plan=P1, only=["r1A"])
    s = r9.state("r1A")
    c9["agreement_at_fourth"] = {"n_presented": len(s["presented"]), "terminated": s["terminated"], "checkpoint_system": (s["checkpoint"] or {}).get("system"),
                                 "pass": len(s["presented"]) == 4 and s["terminated"]["reason"] == "all_explicit_accept" and s["terminated"]["fourth_proposal"] == "presented" and s["checkpoint"]["system"]["all_explicit_accept"] is True}
    res["c9_fourth_proposal"] = dict(c9, **{"pass": all(v["pass"] for v in c9.values())})
    # ---- c11 予算: 予約・実績精算・留保・停止・再開・台帳の照合
    c11 = {}
    h, s_ = fake_http(never)
    rb = Rehearsal("c11_budget_stop", usd=0.60)
    ob = rb.go(h, plan=P1)
    c11["usd_cap_stop"] = {"stopped": ob["result"]["stopped"], "committed_usd": ob["budget"]["committed_usd"], "cap": 0.60, "not_run": ob["result"]["not_run"], "dialogues": {d: (v.get("stopped") or (v.get("terminated") or {}).get("reason")) for d, v in ob["result"]["dialogues"].items()},
                           "ledger_cost": ob["ledger_cost"], "pass": bool(ob["result"]["stopped"]) and ob["budget"]["committed_usd"] <= 0.60 + 1e-9 and abs(ob["ledger_cost"] - ob["budget"]["spent_usd"] - ob["budget"]["held_usd"]) < 1e-6}
    h2_, s2_ = fake_http(never)
    ob2 = rb.go(h2_, plan=P1, resume=True)
    c11["resume_does_not_raise_cap"] = {"sent_after_resume": s2_["n"], "stopped": ob2["result"]["stopped"], "pass": s2_["n"] == 0 and bool(ob2["result"]["stopped"])}
    h, s_ = fake_http(never)
    ra_ = Rehearsal("c11_attempt_cap", attempts=9)
    oa = ra_.go(h, plan=P1)
    c11["attempt_cap_stop"] = {"attempts": oa["budget"]["attempts"], "stopped": oa["result"]["stopped"], "pass": oa["budget"]["attempts"] == 9 and "attempt_cap" in (oa["result"]["stopped"] or "")}
    h, s_ = fake_http(script_fn({("G3", 1): "more"}, default="hold"), fail_keys={("G3", 1): "timeout", ("I", T["hold"]): "bad_json"})
    rt = Rehearsal("c11_failures_held")
    ot = rt.go(h, plan=P1, max_proposals=2, only=["r1A"])
    s = rt.state("r1A")
    led = rt.ledger.records()
    c11["transient_failures_held_and_recorded"] = {
        "persona_timeout_status": s["presented"][0]["reactions"]["G3"]["status"], "iprime_bad_json_status": s["presented"][0]["reactions"]["G4"].get("iprime", {}).get("how"),
        "held_usd": ot["budget"]["held_usd"], "ledger_error_rows": sum(1 for r in led if r.get("status") == "error"), "ledger_reserved": round(sum(r.get("cost_reserved_usd") or 0 for r in led), 6),
        "attempts_for_timeout_call": sum(1 for r in led if r.get("item_id") == "r1A:P:G3:k01"), "attempts_for_bad_json_call": sum(1 for r in led if r.get("item_id") == "r1A:I:G4-k01"),
        "ledger_equals_budget": abs(ot["ledger_cost"] - ot["budget"]["spent_usd"] - ot["budget"]["held_usd"]) < 1e-6, "dialogue_continued": len(s["presented"]) == 2,
        "system_status_k1": s["presented"][0]["system"]["reaction_status"]}
    x = c11["transient_failures_held_and_recorded"]
    x["pass"] = (x["persona_timeout_status"] == "technical_failure" and x["iprime_bad_json_status"] == "technical_failure" and x["held_usd"] > 0 and x["attempts_for_timeout_call"] == 2 and x["attempts_for_bad_json_call"] == 2
                 and x["ledger_equals_budget"] and x["dialogue_continued"] and x["system_status_k1"] == {"G3": "no_response", "G4": "technical_failure"})
    # 送信の途中でプロセスが止まる（留保して送り直さない）→ 再開
    h, s_ = fake_http(never, kill_at=9)
    rk = Rehearsal("c11_kill_in_flight")
    ok1 = rk.go(h, plan=P1, max_proposals=3, only=["r1A"])
    h2_, s2_ = fake_http(never)
    ok2 = rk.go(h2_, plan=P1, max_proposals=3, resume=True, only=["r1A"])
    s = rk.state("r1A")
    c11["kill_in_flight_then_resume"] = {"first": ok1.get("crashed"), "reconcile": ok2["reconcile"] and {k: len(v) for k, v in ok2["reconcile"].items()}, "held_usd_after": ok2["budget"]["held_usd"],
                                         "interrupted_call_not_resent": any(r.get("status") == "uncertain_interrupted" for r in rk.ledger.records()), "terminated": s["terminated"]["reason"], "n_presented": len(s["presented"]),
                                         "ledger_equals_budget": abs(ok2["ledger_cost"] - ok2["budget"]["spent_usd"] - ok2["budget"]["held_usd"]) < 1e-6,
                                         "statuses_with_interruption": sorted({p["reactions"][q]["status"] for p in s["presented"] for q in PERSONS} | {p["reactions"][q].get("iprime", {}).get("how") or "-" for p in s["presented"] for q in PERSONS})}
    x = c11["kill_in_flight_then_resume"]
    x["pass"] = bool(x["first"]) and x["held_usd_after"] > 0 and x["interrupted_call_not_resent"] and x["terminated"] == "max_proposals" and x["n_presented"] == 3 and x["ledger_equals_budget"]
    h, s_ = fake_http(never, fail_keys={("G3", 0): "401"})
    rau = Rehearsal("c11_auth_abort")
    oau = rau.go(h, plan=P1)
    c11["auth_failure_aborts_run"] = {"sent": s_["n"], "stopped": oau["result"]["stopped"], "pass": s_["n"] == 1 and "auth/config" in (oau["result"]["stopped"] or "")}
    # 実 usage が予約の上界を超えたら止まる
    h, s_ = fake_http(never, usage_scale=40.0)
    rbx = Rehearsal("c11_bound_exceeded")
    obx = rbx.go(h, plan=P1)
    c11["bound_exceeded_stops"] = {"sent": s_["n"], "stopped": obx["result"]["stopped"], "budget_stopped": (obx["budget"].get("stopped") or {}).get("reason"), "pass": (obx["budget"].get("stopped") or {}).get("reason") == "bound_exceeded" and s_["n"] <= 2}
    # 手元で送信が拒否された（未設定）: 何も送らず、呼び出しを完了にせず、再開で同じ呼び出しを送れる
    from plaza_backend.llm_client import APIError

    def refuse(url, headers, payload, timeout):
        raise APIError("not_configured", "refused locally (fake)")
    rns = Rehearsal("c11_not_sent_then_resume")
    on1 = rns.go(refuse, plan=P1, max_proposals=1, only=["r1A"])
    j1 = V5.journal_read(rns.base / "journal.jsonl")
    h, s_ = fake_http(never)
    on2 = rns.go(h, plan=P1, max_proposals=1, resume=True, only=["r1A"])
    s = rns.state("r1A")
    op_ = load(rns.base / "openings" / "r1.json")
    c11["not_sent_is_not_marked_done_and_resume_sends"] = {
        "first_stopped": on1["result"]["stopped"], "attempts_counted_first": on1["budget"]["attempts"], "call_done_in_first": sum(1 for r in j1 if r.get("ev") == "call_done"),
        "released": sum(1 for r in j1 if r.get("ev") == "attempt_released_not_sent"), "ledger_cost_first": on1["ledger_cost"], "opening_utterances_after_resume": len(op_["utterances"]),
        "terminated_after_resume": (s["terminated"] or {}).get("reason"), "sent_after_resume": s_["n"]}
    x = c11["not_sent_is_not_marked_done_and_resume_sends"]
    x["pass"] = (bool(x["first_stopped"]) and x["attempts_counted_first"] == 0 and x["call_done_in_first"] == 0 and x["released"] == 1 and x["ledger_cost_first"] == 0.0
                 and x["opening_utterances_after_resume"] == 2 and x["terminated_after_resume"] == "max_proposals" and x["sent_after_resume"] == 8)
    res["c11_budget_ledger_resume"] = dict(c11, **{"pass": all(v["pass"] for v in c11.values())})
    # 送信禁止の既定値を戻す処理は、real の時・起動時に未設定だった時だけ働く
    keep = os.environ.get("PLAZA_API_DISABLED")
    g_ = globals()
    saved = (g_["REAL_MODE"], g_["_ORIG_DISABLED"])
    try:
        os.environ["PLAZA_API_DISABLED"] = "1"
        g_["REAL_MODE"], g_["_ORIG_DISABLED"] = False, None
        r_a = (unblock_if_real(), os.environ.get("PLAZA_API_DISABLED"))
        g_["REAL_MODE"], g_["_ORIG_DISABLED"] = True, "1"
        r_b = (unblock_if_real(), os.environ.get("PLAZA_API_DISABLED"))
        g_["REAL_MODE"], g_["_ORIG_DISABLED"] = True, None
        r_c = (unblock_if_real(), os.environ.get("PLAZA_API_DISABLED"))
    finally:
        g_["REAL_MODE"], g_["_ORIG_DISABLED"] = saved
        if keep is None:
            os.environ.pop("PLAZA_API_DISABLED", None)
        else:
            os.environ["PLAZA_API_DISABLED"] = keep
    res["c15_disable_default_guard"] = {"not_real_keeps_disabled": r_a == (False, "1"), "real_but_user_set_keeps_disabled": r_b == (False, "1"), "real_and_unset_at_start_restores_unset": r_c == (True, None),
                                        "restored_after_check": os.environ.get("PLAZA_API_DISABLED") == keep}
    res["c15_disable_default_guard"]["pass"] = all(res["c15_disable_default_guard"].values())
    # ---- c12 候補 0 件・評価できる希望のない人物・未対応の発話
    c12 = {}
    st_drop = rehearsal_settings()
    st_drop["_test_drop_all_candidates"] = True
    h, s_ = fake_http(never)
    r0 = Rehearsal("c12_no_candidates")
    o0 = r0.go(h, plan=P1, settings=st_drop, only=["r1A"])
    s = r0.state("r1A")
    c12["no_candidates"] = {"terminated": s["terminated"], "n_presented": len(s["presented"]), "pass": s["terminated"]["reason"] == "no_valid_proposal" and len(s["presented"]) == 0 and s["terminated"]["last_proposal_id"] is None}
    h, s_ = fake_http(script_fn({("G3", 0): "stage", ("G4", 0): "hold", ("G3", 1): "accept", ("G4", 1): "accept"}, default="hold"))
    r1_ = Rehearsal("c12_no_evaluable_wish")
    o1_ = r1_.go(h, plan=P1, max_proposals=2, only=["r1A"])
    s = r1_.state("r1A")
    c12["nobody_has_evaluable_wish"] = {"persons_without_evaluable_wishes_round0": s["selection_trace"][0]["persons_without_evaluable_wishes"], "first_proposal_ops": s["presented"][0]["ops_text"],
                                        "opening_interpretation": {u: v for u, v in zip(("G3", "G4"), [x["iprime"]["status"]["status"] for x in load(r1_.base / "openings" / "r1.json")["calls"].values()])},
                                        "terminated": s["terminated"]["reason"], "pass": s["selection_trace"][0]["persons_without_evaluable_wishes"] == ["G3", "G4"] and s["presented"][0]["ops_text"] in ("変更なし", "編集なし", "")
                                        and s["terminated"]["reason"] == "all_explicit_accept"}
    sA_stage = [p for p in sA["presented"] if p["k"] == 3][0]
    c12["unsupported_utterance_recorded"] = {"interpretation_k3": sA_stage["system"]["interpretation"], "pass": sA_stage["system"]["interpretation"].get("G3-k03") == "unsupported"}
    res["c12_edge_cases"] = dict(c12, **{"pass": all(v["pass"] for v in c12.values())})
    # ---- c13 送信の許可（承認記録・実行の許可・無効化の設定）
    from plaza_backend.config import load_config
    from plaza_backend.llm_client import Ledger
    g = {}
    dgate = CHECKS / "c13_gate"
    if dgate.exists():
        shutil.rmtree(dgate)
    led = Ledger(str(dgate / "ledger_fake.jsonl"), load_config()["api"])
    old = {k: os.environ.get(k) for k in ("PLAZA_STEP2_REAL_API", "PLAZA_API_DISABLED")}
    try:
        os.environ.pop("PLAZA_STEP2_REAL_API", None)
        g["no_approval_file"] = V5._raises(lambda: make_runner(dgate / "run", dgate / "missing.json", "fake-x", led, dsha="fake-design"), IO.NotApproved)
        ap = fake_approval(dgate)
        g["no_run_permission_env"] = V5._raises(lambda: make_runner(dgate / "run", ap, "fake-c13_gate", led, dsha="fake-design"), IO.NotApproved)
        os.environ["PLAZA_STEP2_REAL_API"] = "fake-c13_gate"
        os.environ["PLAZA_API_DISABLED"] = "1"
        g["api_disabled_blocks_real_transport"] = V5._raises(lambda: make_runner(dgate / "run", ap, "fake-c13_gate", led, dsha="fake-design"), IO.NotApproved)
        g["design_hash_mismatch"] = V5._raises(lambda: make_runner(dgate / "run", ap, "fake-c13_gate", led, http_fn=lambda *a: None, dsha="other-design"), IO.NotApproved)
        big = dict(load(ap), approved_usd=20.01)
        jdump(dgate / "approval_big.json", big)
        g["approval_over_plan_cap_refused"] = V5._raises(lambda: make_runner(dgate / "run", dgate / "approval_big.json", "fake-c13_gate", led, http_fn=lambda *a: None, dsha="fake-design"), IO.NotApproved)
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    res["c13_gate"] = dict(g, **{"pass": all(g.values())})
    # ---- c14 論理呼び出しの上限
    old_caps = copy.deepcopy(CAPS_PLAN["logical_calls"])
    try:
        CAPS_PLAN["logical_calls"]["P"] = 5
        h, s_ = fake_http(never)
        rl = Rehearsal("c14_logical_cap")
        ol = rl.go(h, plan=P1)
        res["c14_logical_call_cap"] = {"persona_sent": s_["by_role"]["P"], "stopped": ol["result"]["stopped"], "pass": s_["by_role"]["P"] == 5 and "logical call cap" in (ol["result"]["stopped"] or "")}
    finally:
        CAPS_PLAN["logical_calls"].update(old_caps)
    summary = {"version": "pw-v6-r2-checks-v1", "transport": "偽通信（http_fn を差し替え。実送信なし・課金なし）。実送信と同じ make_runner・R2IO・run_all・Dialogue6・pipeline6 を通す",
               "rehearsal_generation_budget": dict(REHEARSAL_BUDGET, note="無料確認では候補の件数を小さくした（経路の確認が目的。ここでの選択の内容は比較・主張に使わない）"),
               "checks": res, "all_pass": all(v["pass"] for v in res.values()), "n_checks": len(res), "failed": [k for k, v in res.items() if not v["pass"]], "elapsed_sec": round(time.time() - t0, 1)}
    jdump(CHECKS / "checks_summary.json", summary)
    print(json.dumps({"all_pass": summary["all_pass"], "failed": summary["failed"], "n": len(res), "elapsed": summary["elapsed_sec"], "by_check": {k: v["pass"] for k, v in res.items()}}, ensure_ascii=False, indent=1))
    return summary


# ==================================================================================== estimate: 実際に組み立てた送信本文からの見積り
LONG = {"open_G3": "ベンチを増やして、みんなが座って休んだり話したりできる場所にしたいです。特に西側と東側の木の近くに、木陰で休めるベンチがほしいです。中央は催しにも使える広い空間のままがよいです。",
        "open_G4": "この広場は芝生を主役にしたいです。中央に大きな芝生の広場があって、そのまわりに木や緑があるのが理想です。ベンチは芝生の縁あたりに少しあれば十分だと思います。",
        "react": "ありがとうございます。前の案より良くなったと思いますが、まだ自分の思い描く形とは少し違うところがあります。もう少し木の近くの席や芝生の広さについて考えてもらえるとうれしいです。今の時点では決めきれません。"}


def cmd_estimate(_a=None):
    """10 案まで続いた場合の送信本文を偽通信で実際に組み立て、本文のバイト数と上界から見積もる（発話は長めの定型文。実測ではない）。"""
    def script(person, kind, k):
        return LONG[f"open_{person}"] if kind == "opening" else LONG["react"]
    MOCK_I[LONG["open_G3"]] = MOCK_I[T["open_G3"]] and [E("wish", "ベンチを増やして", item="seats", direction="+", persistence="persistent")]
    MOCK_I[LONG["open_G4"]] = [E("wish", "芝生を主役にしたいです", item="lawn_area", direction="+", persistence="persistent"), E("wish", "ベンチは芝生の縁あたりに少しあれば十分", item="seats", direction="+", persistence="persistent")]
    MOCK_I[LONG["react"]] = [E("hold", "今の時点では決めきれません", persistence="this_proposal", proposal_ref=CURREF)]
    http, st = fake_http(script)
    rh = Rehearsal("estimate_k10")
    out = rh.go(http, plan=[PLAN[0]], only=["r1A"])
    reqs = [load(f) for f in sorted((rh.base / "user_role_and_evaluator_only" / "requests").glob("*.json"))]
    p_rows = sorted([{"k": r["k"], "person": r["person"], "kind": r["kind"], "text_bytes": r["text_bytes"], "input_bound": r["input_bound"]} for r in reqs], key=lambda x: (x["k"], x["person"]))
    i_rows = []
    for l in open(rh.base / "support" / "calls.jsonl", encoding="utf-8"):
        r = json.loads(l)
        i_rows.append({"call_key": r["call_key"], "bytes": len(json.dumps(r["request"]["messages"], ensure_ascii=False).encode("utf-8")), "input_bound": IO.input_token_upper_bound(r["request"])})
    pr = PRICES["gpt-6.2-sol"]
    ratio = 0.30                 # 日本語の JSON 本文での prompt_tokens／バイト数（段階B・R1・I′ 診断の実績の上側）
    img = {"closest_family_patch32_x1.2": 692, "tile512_high": 765, "assumed_typical": 765, "reservation_bound": IMAGE_TOKEN_BOUND}
    by_k = {k: [r for r in p_rows if r["k"] == k] for k in range(0, 11)}
    i_by = {"open": [r for r in i_rows if "-open" in r["call_key"]], "react": [r for r in i_rows if "-open" not in r["call_key"]]}
    i_react_by_k = {}
    for r in i_by["react"]:
        k = int(r["call_key"].rsplit("-k", 1)[1])
        i_react_by_k.setdefault(k, []).append(r)
    reps, dialogs = 3, 6

    def total(K, mode="typical"):
        """K 案まで全対話が続いた場合。typical: 1 試行・想定の入力と出力。realistic_worst: 2 試行・想定の入力（画像は 1 枚 1,500 トークンの悲観値）・出力上限。
        strict: 2 試行・予約の上界の入力（本文のバイト数＋画像 1 枚 3,000）・出力上限。"""
        typical = mode == "typical"
        if mode == "strict":
            tin_p, tin_i = (lambda r: r["input_bound"]), (lambda r: r["input_bound"])
        else:
            per_img = img["assumed_typical"] if typical else 1500
            tin_p, tin_i = (lambda r: r["text_bytes"] * ratio + 2 * per_img), (lambda r: r["bytes"] * ratio)
        out_p, out_i = (150, 250) if typical else (1000, 1200)
        usd = 0.0
        n_p = n_i = 0
        for r in by_k[0]:
            usd += reps * (tin_p(r) * pr["input"] + out_p * pr["output"]) / 1e6
            n_p += reps
        for r in i_by["open"]:
            usd += reps * (tin_i(r) * pr["input"] + out_i * pr["output"]) / 1e6
            n_i += reps
        for k in range(1, K + 1):
            for r in by_k[k]:
                usd += dialogs * (tin_p(r) * pr["input"] + out_p * pr["output"]) / 1e6
                n_p += dialogs
            for r in i_react_by_k[k]:
                usd += dialogs * (tin_i(r) * pr["input"] + out_i * pr["output"]) / 1e6
                n_i += dialogs
        mult = 1 if typical else 2
        return {"logical_calls": {"P": n_p, "I": n_i}, "attempts": (n_p + n_i) * mult, "usd": round(usd * mult, 4)}
    est = {"version": "pw-v6-r2-estimate-v1", "basis": "10 案まで続いた 1 対話の送信本文を偽通信で実際に組み立てた（発話は長めの定型文。本人役の実際の発話長・画像の実トークンは未測定）",
           "prices_per_1m_used": pr, "pricing_rule": PRICING_RULE["version"], "official_prices": PRICING_RULE["official"]["standard_short_context_per_1m"],
           "image": {"size_px": [768, 768], "detail": PS.IMAGE_DETAIL, "n_per_persona_call": 2, "tokens_per_image": img, "billing": PRICING_RULE["image_note"]},
           "persona_text_bytes_by_k": {k: max(r["text_bytes"] for r in v) for k, v in by_k.items() if v}, "persona_input_bound_by_k": {k: max(r["input_bound"] for r in v) for k, v in by_k.items() if v},
           "iprime_bytes": {"opening": max(r["bytes"] for r in i_by["open"]), "reaction_max": max(r["bytes"] for r in i_by["react"]), "reaction_by_k": {k: max(r["bytes"] for r in v) for k, v in i_react_by_k.items()}},
           "assumed": {"tokens_per_byte": ratio, "persona_output_tokens_typical": 150, "iprime_output_tokens_typical": 250},
           "reservation_per_attempt_usd": {"P_max": round(max(r["input_bound"] for r in p_rows) * pr["input"] / 1e6 + 1000 * pr["output"] / 1e6, 6),
                                           "I_max": round(max(r["input_bound"] for r in i_rows) * pr["input"] / 1e6 + 1200 * pr["output"] / 1e6, 6)},
           "typical_usd": {"all_dialogues_end_at_4": total(4), "all_dialogues_reach_10": total(10)},
           "realistic_worst_all_attempts_usd": {"all_dialogues_reach_10": total(10, "realistic_worst")},
           "strict_bound_all_attempts_usd": {"all_dialogues_reach_10": total(10, "strict")},
           "stop_cap_usd": CAPS_PLAN["approved_usd"],
           "reading": "見込み（typical）、全試行・出力上限の現実的な最悪（realistic_worst）、全試行・予約の上界の入力・出力上限（strict）、実際の停止枠（$20.00）は別。停止枠は送信前の予約（本文のバイト上界＋画像 1 枚 3,000 トークン＋出力上限）で守る。"
                      "一度の実施で 30 米ドル以上にならない",
           "request_reference_usd": {"typical_low": 3.36, "typical_high": 3.79, "plan_low": 11.15, "plan_high": 12.01, "note": "依頼に書かれた、入力長を確定する前の試算"}}
    est["within_stop_cap"] = (est["typical_usd"]["all_dialogues_reach_10"]["usd"] <= CAPS_PLAN["approved_usd"]
                              and est["realistic_worst_all_attempts_usd"]["all_dialogues_reach_10"]["usd"] <= CAPS_PLAN["approved_usd"])
    est["expected_under_30_usd"] = est["typical_usd"]["all_dialogues_reach_10"]["usd"] < 30.0 and CAPS_PLAN["approved_usd"] < 30.0
    est["strict_bound_vs_cap"] = ("全試行・上界の計画値は停止枠以下" if est["strict_bound_all_attempts_usd"]["all_dialogues_reach_10"]["usd"] <= CAPS_PLAN["approved_usd"]
                                  else "全試行・上界の計画値は停止枠を超えるが、予約で停止枠を守るので実費は枠を超えない（その場合は途中で停止する）")
    jdump(PROTO / "estimate.json", est)
    print(json.dumps({k: est[k] for k in ("persona_text_bytes_by_k", "iprime_bytes", "reservation_per_attempt_usd", "typical_usd", "realistic_worst_all_attempts_usd", "strict_bound_all_attempts_usd", "within_stop_cap",
                                           "expected_under_30_usd", "strict_bound_vs_cap")}, ensure_ascii=False, indent=1))
    return est


# ==================================================================================== approve / real
def cmd_approve(a):
    from plaza_backend.config import ledger_path, load_config
    from plaza_backend.llm_client import Ledger
    cfg = load_config()
    led = Ledger(ledger_path(cfg), cfg["api"])
    t = led.totals()
    quote = OUT / "protocol" / "request_pw_v6_2026-12-15.md"
    est, chk, d = load(PROTO / "estimate.json"), load(CHECKS / "checks_summary.json"), load(PROTO / "design.json")
    if not chk.get("all_pass"):
        raise SystemExit("free checks did not all pass; not writing an approval record")
    if not cmd_freeze():
        raise SystemExit("design.json does not match the current code; not writing an approval record")
    if not est["within_stop_cap"] or not est["expected_under_30_usd"]:
        raise SystemExit("estimate does not fit the stop cap / the 30 USD delegation limit; not writing an approval record")
    if d["model_cfg"] != {"P": MODEL_P, "I": MODEL_I} or d["caps"] != CAPS_PLAN or d["target"]["plan"] != PLAN:
        raise SystemExit("design does not match the authorized target; not writing an approval record")
    ap = {"approved_usd": CAPS_PLAN["approved_usd"],
          "approved_by": "user (delegation: runs under 30 USD; R2 conditionally authorized in the request of 2026-12-15 pasted into Claude Code, section 7)",
          "approved_at": IO.now_iso(), "quote": rel(quote), "quote_sha256": file_sha(quote), "delegation_ref": "doc/research/spatial_consensus/decisions_and_open_questions.md#pw-api-delegation",
          "delegation_terms": "一度の実施で30米ドル以上が見込まれる場合は本人に事前確認。未満は委任範囲で必要性を判断し、対象・上限・再試行・台帳起点を実行単位で記録する。分割による回避や旧残額の流用はしない。"
                              "今回の依頼（【7】）は、対象・条件・費用・情報境界・無料確認がすべて一致する R2 だけを、追加の再確認なしで実行可能とする",
          "authorized_target": {"dialogues": "境南 3班・4班を参考にした 2 ペルソナ、A・B 各 3 反復、計 6 対話", "model": "gpt-6.2-sol（標準）", "reasoning_effort": "low",
                                "persona": "画像 2 枚と本文、JSON 出力、出力上限 1,000、最大 126 論理呼び出し", "iprime": "公開本文と履歴、JSON 出力、出力上限 1,200、最大 126 論理呼び出し",
                                "max_attempts_per_call": 2, "max_attempts": 504, "max_output_tokens_total": 554400, "stop_cap_usd": 20.00, "retry": "技術的失敗だけ。意味的な結果・未合意・望ましくない配置では再試行しない。対話全体の再実行なし"},
          "run_id_prefix": "pw-r2-", "run_id": a.run_id, "design_sha256": design_sha(), "persona_spec_sha256": d["target"]["persona_spec_sha256"], "persona_prompt_sha256": d["prompts"]["persona_prompt_sha256"],
          "iprime_prompt_sha256": d["prompts"]["iprime_prompt_sha256"], "code_sha256": d["code_sha256"], "version": PW6_VERSION,
          "ledger_at_approval_usd": round(t["cost_usd"], 6), "ledger_rows_at_approval": len(led.records()), "absolute_ledger_cap_usd": round(t["cost_usd"] + CAPS_PLAN["approved_usd"], 6),
          "max_attempts": CAPS_PLAN["max_attempts"], "max_output_tokens_total": CAPS_PLAN["max_output_tokens_total"], "logical_calls": CAPS_PLAN["logical_calls"], "attempts_per_logical_call": 2,
          "model": MODEL_P["model"], "model_cfg": {"P": MODEL_P, "I": MODEL_I}, "prices_per_1m_used": PRICES["gpt-6.2-sol"], "pricing_rule": PRICING_RULE, "real": True,
          "old_budget_not_reused": True, "resume_does_not_raise_caps": True, "ledger_cumulative_cap_in_config_not_changed": True, "retry_policy": RETRY_POLICY,
          "estimate_ref": rel(PROTO / "estimate.json"), "estimate": {"typical_usd": est["typical_usd"], "realistic_worst_all_attempts_usd": est["realistic_worst_all_attempts_usd"], "strict_bound_all_attempts_usd": est["strict_bound_all_attempts_usd"],
                                                                       "strict_bound_vs_cap": est["strict_bound_vs_cap"]},
          "estimate_vs_cap": "試算は見込みで、実際の停止上限は approved_usd（$20.00）・max_attempts（504）・max_output_tokens_total（554,400）",
          "checks_ref": rel(CHECKS / "checks_summary.json"), "checks_all_pass": True, "n_checks": chk["n_checks"], "boundary": d["boundary"],
          "not_included": ["新版対 FH", "3 人版", "合成案（5〜7班）を含む対話", "画像 LLM ジャッジ・追加の有料評価モデル", "確認質問 UI", "一人の発話ごとの即時編集", "人の実験", "20 米ドルを超える実行", "対象・反復の追加", "対話全体の再実行"]}
    pth = PROTO / f"approval_r2_{a.run_id}.json"
    if pth.exists():
        raise SystemExit(f"{pth} exists; not overwriting")
    jdump(pth, ap)
    print(json.dumps({k: ap[k] for k in ("run_id", "design_sha256", "ledger_at_approval_usd", "ledger_rows_at_approval", "absolute_ledger_cap_usd", "approved_usd")}, ensure_ascii=False))


def cmd_real(a):
    from plaza_backend.config import ledger_path, load_config
    from plaza_backend.llm_client import Ledger
    import spatial_step2_pw_report  # noqa: F401  （図の部品。遅れて読み込むと送信禁止の既定値を入れ直すので、先に読み込む）
    import spatial_step2_pw_v3_report  # noqa: F401
    unblock_if_real()
    cfg = load_config()
    ledger = Ledger(ledger_path(cfg), cfg["api"])
    base = RUNS / a.run_id
    ap_path = PROTO / f"approval_r2_{a.run_id}.json"
    d = load(PROTO / "design.json")
    if d["prompts"]["persona_prompt"] != PS.PERSONA_PROMPT or d["prompts"]["iprime_prompt_sha256"] != sha_text(I3.SYSTEM_PROMPT) or d["model_cfg"] != {"P": MODEL_P, "I": MODEL_I} \
            or d["code_sha256"] != code_hashes() or d["target"]["persona_spec_sha256"] != V5.sha_obj(PERSONA_SPEC):
        raise SystemExit("design does not match the code (prompt / model / code / persona spec); not sending")
    try:
        real, ap, budget, tf, log = make_runner(base, ap_path, a.run_id, ledger, resume=a.resume)
    except IO.NotApproved as e:
        raise SystemExit(f"not approved: {e}")
    env_rec = {"command": " ".join(sys.argv), "run_id": a.run_id, "approval_file": str(ap_path.name), "approval_sha256": file_sha(ap_path), "design_sha256": design_sha(),
               "ledger_at_start_of_process": round(ledger.totals()["cost_usd"], 6), "ledger_rows_at_start_of_process": len(ledger.records()), "resume": a.resume, "at": IO.now_iso(),
               "transport": real.name, "endpoint": real.endpoint, "PLAZA_API_DISABLED": os.environ.get("PLAZA_API_DISABLED"), "PLAZA_API_DISABLED_at_process_start": _ORIG_DISABLED}
    jdump(base / f"env{'_resume_' + time.strftime('%H%M%S') if a.resume else ''}.json", env_rec)
    if a.resume:
        jdump(base / f"resume_{time.strftime('%H%M%S')}.json", {"reconcile": reconcile(budget, ledger, a.run_id, base)})
    reg = ImageRegistry(base, a.run_id)
    assets = load(PRIV / "assets.json")["schematics"]
    for p in PERSONS:
        reg.add_ideal(p, PW.ROOT / assets[p]["image"]["path"], assets[p]["physical_key"])
    io = R2IO(base, tf, budget, log, ledger, a.run_id, reg)
    t0 = time.time()
    res = run_all(base, io, reg)
    res.update(run_id=a.run_id, elapsed_sec=round(time.time() - t0, 1), budget=budget.summary(), ledger_rows_for_run=sum(1 for r in ledger.records() if r.get("run_id") == a.run_id),
               ledger_cost_for_run=round(sum((r.get("cost_usd") or 0) + (r.get("cost_reserved_usd") or 0) for r in ledger.records() if r.get("run_id") == a.run_id), 6),
               ledger_total_after=round(ledger.totals()["cost_usd"], 6))
    jdump(base / f"run_result{'_resume_' + time.strftime('%H%M%S') if a.resume else ''}.json", res)
    print(json.dumps({"stopped": res["stopped"], "not_run": res["not_run"], "elapsed_sec": res["elapsed_sec"], "ledger_rows_for_run": res["ledger_rows_for_run"], "ledger_cost_for_run": res["ledger_cost_for_run"],
                      "ledger_total_after": res["ledger_total_after"], "audit": res["audit"],
                      "dialogues": {d_: {"reason": (v.get("terminated") or {}).get("reason"), "n": v.get("n_presented"), "stopped": v.get("stopped")} for d_, v in res["dialogues"].items()}}, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["setup", "freeze", "checks", "estimate", "approve", "real"])
    ap.add_argument("--run-id", default="pw-r2-20261215a")
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args()
    {"setup": cmd_setup, "freeze": cmd_freeze, "checks": cmd_checks, "estimate": cmd_estimate, "approve": cmd_approve, "real": cmd_real}[a.cmd](a)


if __name__ == "__main__":
    main()
