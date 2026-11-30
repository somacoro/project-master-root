"""人手確認の境界例を、発話・直前の文脈・ラベル案・理由つきで書き出す（ペルソナID・非公開理由は載せない）。"""
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from persona_reconstruct import load_run           # noqa: E402

D = Path(__file__).resolve().parents[2] / "doc" / "research" / "state_formation"
PICK = [("P1_shade_reader/L3", 1), ("P1_shade_reader/L5", 1), ("P1_shade_reader/L3", 6), ("P2_open_center/L3", 1), ("P2_open_center/L3", 4),
        ("P2_open_center/L5", 1), ("P2_open_center/L5", 4), ("P3_sun_seeker/L3", 2), ("P3_sun_seeker/L4", 4), ("P3_sun_seeker/L5", 1)]
Q = ["習慣としての好みか、この依頼だけの目的か", "好みか、行き先の条件か（抽出すべきか）", "この広場での方針か、継続的好みか", "期間限定の目的つき依頼をどう保持するか",
     "用途つきの「空けておきたい」は方針か継続的好みか", "操作文そのものを評価として抽出するか", "用途のない「空けておきたい」は方針か継続的好みか",
     "提示案への不満を評価として抽出するか（現プロンプトは訂正扱い）", "提示案への肯定は今回だけか", "「日なた」を木陰の回避（−）とみなすか。習慣か今回か"]


def main():
    out = D / "boundary_examples_v1.csv"
    if out.exists():
        sys.exit("既にある")
    labels = {(r["dialog_id"], int(r["turn"])): r for r in csv.DictReader(open(D / "utterance_labels_draft_v2.csv", encoding="utf-8-sig"))}
    _, by = load_run("eval-persona-sol-1")
    rows, md = [], ["# 人手確認をお願いする境界例（10件、2026-11-25、診断の実行前に選定）", "",
                    "ラベルは Claude の下書き（盲検でない）。`boundary_examples_v1.csv` の human_* 列に記入してください。",
                    "抽出: required / optional / none。保持: general（継続的好み）/ task_policy（同じ課題での方針）/ this_op（今回だけ）/ undecidable。", ""]
    for n, ((k, t), q) in enumerate(zip(PICK, Q), 1):
        did = next(d for d, _ in labels if d.startswith(k) )
        tr = [x for x in by[did] if x["turn"] < t][-3:]
        ctx = []
        for x in tr:
            r, s = x["persona_response"] or {}, x["system"] or {}
            ctx.append({"accept": "利用者: 採用", "reject": "利用者: 却下"}.get(r.get("decision"), f"利用者「{r.get('utterance')}」"))
        cur = next(x for x in by[did] if x["turn"] == t)
        obs = cur["observation"]
        ctx.append(f"システム「{obs['system_message']}」" if obs.get("system_message") else "（最初の発話）")
        ctx.append("プレビュー表示中" if obs.get("pending_proposal") else "プレビューなし")
        lab = labels[(did, t)]
        e = json.loads(lab["expected_json"])[0]
        rows.append({"no": n, "item_id": lab["item_id"], "utterance": lab["utterance"], "context": " / ".join(ctx),
                     "draft_feature": f"{e['feature_id']}{e['polarity']:+d}", "draft_span": e["span"], "draft_extract": e["extract"],
                     "draft_retention": e["retention"], "draft_reason": e["reason"], "question": q,
                     "human_extract": "", "human_retention": "", "human_comment": ""})
        md += [f"## {n}. {lab['utterance']}", f"- 直前の文脈: {' / '.join(ctx)}", f"- ラベル案: {e['feature_id']} {e['polarity']:+d}、span「{e['span']}」、抽出 {e['extract']}、保持 {e['retention']}",
               f"- 判断理由: {e['reason']}", f"- 確認したい点: {q}", ""]
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    (D / "boundary_examples_v1.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


main()
