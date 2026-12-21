"""最終送信予定本文（pw-send-v22、開発版・未採用）。本人役・解釈器の本文は v21 と同じ作り方。FH は指示文を CONTRACT22 にし、検査に由来の照合（boundary22）を足す。"""
import copy
import hashlib
import json

from ..consensus_w19 import runner19 as RN19
from ..consensus_w21 import send21 as SD21
from . import SEND22_VERSION
from . import boundary22 as BD
from . import fh22 as FH22


def build_request22(role, body, figure_bytes=None, model_cfg=None, prompts=None):
    """prompts: {"P": 指示文 or None, "I": 〃, "FH": 〃}（既定は PERSONA_PROMPT21・SYSTEM_PROMPT16・CONTRACT22）。"""
    prompts = prompts or {}
    if role == "P":
        return SD21.build_request21("P", body, figure_bytes=figure_bytes, model_cfg=model_cfg, prompt=prompts.get("P"))
    fr = SD21.build_request21(role, body, model_cfg=model_cfg)
    sysmsg = prompts.get(role) if prompts.get(role) is not None else (FH22.CONTRACT22 if role == "FH" else None)
    if sysmsg is None:
        return fr
    req = copy.deepcopy(fr["request"])
    req["messages"][0]["content"] = sysmsg
    tb = len(json.dumps(req["messages"], ensure_ascii=False).encode("utf-8"))
    sha = RN19.sha19(req)
    return dict(fr, request=req, text_bytes=tb, input_tokens_bound=tb + 16 * len(req["messages"]) + 64, final_sha=sha, log_sha=sha, system_sha=hashlib.sha256(sysmsg.encode("utf-8")).hexdigest()[:16],
                request_bytes=len(json.dumps(req, ensure_ascii=False).encode("utf-8")))


def user_json22(fr):
    c = fr["request"]["messages"][1]["content"]
    t = c if isinstance(c, str) else next(p["text"] for p in c if p.get("type") == "text")
    return json.loads(t)


def scan_final22(fr, markers_by_owner, persons, role, self_person, log, cur_round, own_figure_sha=None, research_figure_shas=(), original_figure_shas=(), eval_markers=()):
    """v21 と同じ検査（本文の全体・同じ目印・評価側の識別値・方式の語・開発用の語・画像の持ち主）を行い、人物の私的資料の目印の一致だけ、由来を照合する。
    戻り値は scan_final21 の形に、provenance（説明できた一致の由来と、できなかった一致）を足したもの。marker_hits は説明できなかった一致だけ。"""
    flat = [m for q, ms in markers_by_owner.items() for m in ms if not (role == "P" and q == self_person)]
    sc = SD21.scan_final21(fr, flat, role, own_figure_sha, research_figure_shas, original_figure_shas, eval_markers)
    raw = SD21._text_parts(fr, "all")
    pv = BD.split_hits22(markers_by_owner, persons, role, self_person, user_json22(fr), raw, log, cur_round) if sc["marker_hits"] else {"version": BD.BOUNDARY22_VERSION, "explained": [], "unexplained": []}
    un = [x["marker"] for x in pv["unexplained"]]
    ok = not un and not sc["eval_marker_hits"] and not sc["method_words"] and not sc["dev_words"] and not sc["images"]["problems"]
    return dict(sc, version=SEND22_VERSION, ok=ok, marker_hits=un, n_marker_hits_raw=len(sc["marker_hits"]), provenance=pv)
