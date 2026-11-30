"""手動確認手順（doc/unity_manual_check_2026-11-26.md）の発話を、規則解釈のサーバへ同じ順に送って期待どおりか確かめる（API不要）。
画面の見やすさ・操作感は確かめられない（人手の確認の代わりではない）。
"""
import copy
import json
import sys
import tempfile
import threading
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plaza_backend.config import load_config            # noqa: E402
from plaza_backend.server import serve                   # noqa: E402
from plaza_backend.session import SessionService         # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
S, C = "shade_proximity", "central_openness"


def main():
    res = []

    def check(name, ok, note=""):
        res.append(ok)
        print("OK " if ok else "NG ", name, note)
    scene = json.loads((ROOT / "doc/examples/scene.example.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        httpd = serve(SessionService(copy.deepcopy(load_config()), tmp), "127.0.0.1", 0)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{httpd.server_address[1]}"

        def call(path, body=None):
            rq = urllib.request.Request(base + path, json.dumps(body).encode() if body is not None else None, {"Content-Type": "application/json"})
            return json.loads(urllib.request.urlopen(rq).read())
        for learner in ("explicit_direct_state", "explicit_retained_delta"):
            sid = call("/sessions", {"scene": scene, "learner_id": learner, "selection_condition": "explicit_state"})["session_id"]
            say = lambda t, sel=(): call(f"/sessions/{sid}/proposals", {"base_scene_revision": call(f"/sessions/{sid}/state")["scene"]["scene_revision"],
                                                                       "utterance": t, "selected_ids": list(sel)})
            fb = lambda r, d: call(f"/sessions/{sid}/feedback", {"proposal_id": r["proposal"]["proposal_id"], "decision": d})
            v = lambda k, f: next(x["value"] for x in call(f"/sessions/{sid}/state")["research"][k] if x["feature_id"] == f)
            direct = learner == "explicit_direct_state"
            print("--", learner)
            check("1 好みの発話は配置を変えない", say("木陰が好き")["status"] == "knowledge_recorded" and call(f"/sessions/{sid}/state")["scene"]["scene_revision"] == 0)
            check("1 直接だけ発言で好み+0.3、差分は0", abs(v("general_weights", S) - (0.3 if direct else 0)) < 1e-9)
            fb(say("このベンチを木へ近づけて", ["bench-001"]), "accept")
            g = v("general_weights", S)
            check("2 関連編集の採用後の好み", g > 0, f"{g:+.3f}")
            r = say("イベント用に中央は空けておきたい")
            check("3 課題方針として記録", r["evidence_recorded"][0]["scope"] == "task_policy" and v("general_weights", C) == 0.0)
            check("3 直接は方針+0.3、差分は関連編集まで0", abs(v("task_weights", C) - (0.3 if direct else 0)) < 1e-9)
            r = say("このベンチで中央を空けて", ["bench-001"])
            if r["status"] == "proposed":
                fb(r, "accept")
            check("3 方針の重み", v("task_weights", C) > 0, f"{v('task_weights', C):+.3f}")
            r = say("このベンチをいい感じに配置して", ["bench-002"])
            check("4 任せる依頼に案が出る", r["status"] == "proposed", r["proposal"]["description_neutral"])
            r2 = say("もう少し木へ近づけて", ["bench-002"])
            check("4 プレビュー中の訂正", r2["status"] == "proposed", (r2.get("proposal") or {}).get("description_neutral", ""))
            check("4 取り消し", say("やっぱりやめて")["status"] == "withdrawn")
            g0 = v("general_weights", S)
            r = say("今日は一時的に少し木から離して", ["bench-001"])
            if r["status"] == "proposed":
                fb(r, "accept")
            check("5 例外を採用しても好みは変わらない", r["status"] == "proposed" and v("general_weights", S) == g0, (r.get("proposal") or {}).get("description_neutral", r["status"]))
            t0 = call(f"/sessions/{sid}/task/reset", {"request_id": "m1"})
            check("6 課題終了: 方針だけ失効、好みは残る", t0["task_id"] == "t002" and v("task_weights", C) == 0.0 and v("general_weights", S) == g0)
            say("イベント用に中央は空けておきたい")
            say("もう中央は空けなくていい")
            check("7 撤回で方針が消える", v("task_weights", C) == 0.0 and call(f"/sessions/{sid}/state")["research"]["task_policies"] == [])
            r = say("この配置は中央が狭い")
            check("8 評価の発言だけでは何も変わらない（直接方式も）", r["evidence_recorded"][0]["scope"] == "current_edit"
                  and v("general_weights", C) == 0.0 and v("evaluation_weights", C) == 0.0 and v("active_weights", C) == 0.0)
            r = say("このベンチで中央を空けて", ["bench-001"])
            if r["status"] == "failed":         # 既に中央の外なら、もう一つのベンチ・露店で確かめる
                for o in ("bench-002", "stall-001"):
                    r = say("このベンチで中央を空けて" if o != "stall-001" else "この露店で中央を空けて", [o])
                    if r["status"] == "proposed":
                        break
            if r["status"] == "proposed":
                df = fb(r, "accept")["learning_audit"]["raw_delta_f"][C]
                check("9 関連編集の採用で、この課題の評価だけが変わる（Δf>0 のとき）", (v("evaluation_weights", C) > 0) == (df > 1e-12)
                      and v("general_weights", C) == 0.0, f"Δf={df:+.3f} 評価 {v('evaluation_weights', C):+.3f}")
            else:
                check("9 関連編集が実行できた", False, str(r.get("error")))
            call(f"/sessions/{sid}/task/reset", {"request_id": "m2"})
            check("10 課題終了で評価が消え、好みは残る", v("evaluation_weights", C) == 0.0 and v("general_weights", S) == g0)
            r = say("このベンチをtree-001へ少し近づけて", ["bench-002"])
            check("11 ID 指定はその木までで判定・説明", r["status"] == "proposed" and "tree-001まで" in r["proposal"]["description_neutral"], (r.get("proposal") or {}).get("description_neutral", str(r.get("error"))))
            if r["status"] == "proposed":
                check("11 「少し」の移動量は1.5m以内", r["proposal"]["selected"]["moved_m"] <= 1.5 + 1e-3, str(r["proposal"]["selected"]["moved_m"]))
                say("やっぱりやめて")
            sid2 = call("/sessions", {"scene": scene, "learner_id": learner, "selection_condition": "explicit_state"})["research"]
            check("12 新規セッションは何も引き継がない", sid2["task_id"] == "t001" and not sid2["evidence"] and all(x["value"] == 0 for x in sid2["general_weights"]))
        httpd.shutdown()
        httpd.server_close()
    print(f"{sum(res)}/{len(res)}")
    sys.exit(0 if all(res) else 1)


main()
