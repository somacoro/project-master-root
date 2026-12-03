"""既存の診断CSVから発表用の記述集計図を作る。実験・LLM呼び出しは行わない。"""
from pathlib import Path
from collections import Counter
import csv
import hashlib
import json
import shutil
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, String
from reportlab.graphics.charts.barcharts import HorizontalBarChart
from reportlab.graphics import renderSVG
from reportlab.lib.colors import HexColor

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[3]
REL = Path("doc/research/distance_v1/dist-C2-t0")
CSV_PATH = ROOT / REL / "failure_diag_v1/opportunity_stages.csv"
REPORT_PATH = ROOT / REL / "report_v3/report.json"
ROWS = list(csv.DictReader(CSV_PATH.open(encoding="utf-8-sig")))
SELECTED = [r for r in ROWS if r["persona"] in {"R1", "R2", "R3", "R4"}
            and r["trial"] == "t0" and r["defined"] == "1"]
ORDER = ["no_preference", "distance_S", "history_llm", "context_memory_llm"]
EXPECTED = [2, 2, 16, 11]
COUNTS = {c: {"success": sum(r["success"] == "1" for r in SELECTED if r["condition"] == c),
              "opportunities": sum(r["condition"] == c for r in SELECTED)} for c in ORDER}
assert [COUNTS[c]["success"] for c in ORDER] == EXPECTED
assert all(COUNTS[c]["opportunities"] == 21 for c in ORDER)
REPORT = json.loads(REPORT_PATH.read_text())
assert REPORT["complete"] is False
assert REPORT["attempt_status"]["completed"] == 50

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

METADATA = {
    "generated_from_existing_logs": True,
    "as_of": "2026-12-02",
    "run": "dist-C2-t0",
    "selection": "R1-R4 x 3 layouts, trial t0, defined=1; corresponding blocks, separate dialogues",
    "counts": COUNTS,
    "c2_complete": False,
    "c2_status": REPORT["attempt_status"],
    "c3": "not executed",
    "confirmatory_judgement": False,
    "source": str(CSV_PATH.relative_to(ROOT)),
    "source_sha256": sha(CSV_PATH),
    "report_source": str(REPORT_PATH.relative_to(ROOT)),
    "report_sha256": sha(REPORT_PATH),
    "caution": "Descriptive paired-block subset; not identical histories, not independent human observations.",
}
(OUT / "c2_paired_success_data.json").write_text(json.dumps(METADATA, ensure_ascii=False, indent=2) + "\n")

# ReportLabの標準チャートを使用。独自の棒・目盛による描画は行わない。
d = Drawing(1280, 720)
d.add(String(64, 650, "C2: successful follow-up opportunities", fontName="Helvetica-Bold", fontSize=32, fillColor=HexColor("#14283D")))
d.add(String(64, 610, "Corresponding R1-R4 blocks only | 21 opportunities per condition", fontName="Helvetica", fontSize=23, fillColor=HexColor("#4C6177")))
chart = HorizontalBarChart()
chart.x, chart.y, chart.width, chart.height = 315, 200, 800, 340
chart.data = [(11, 16, 2, 2)]
chart.categoryAxis.categoryNames = ["M (memory LLM)", "H (history LLM)", "S (formula)", "N (no preference)"]
chart.categoryAxis.labels.fontName = "Helvetica"
chart.categoryAxis.labels.fontSize = 21
chart.categoryAxis.labels.dx = -12
chart.categoryAxis.labels.boxAnchor = "e"
chart.valueAxis.valueMin = 0
chart.valueAxis.valueMax = 21
chart.valueAxis.valueStep = 7
chart.valueAxis.labels.fontName = "Helvetica"
chart.valueAxis.labels.fontSize = 18
chart.valueAxis.strokeColor = HexColor("#A6B0BB")
chart.valueAxis.gridStrokeColor = HexColor("#E2E7ED")
chart.valueAxis.visibleGrid = True
chart.barWidth = 42
chart.barLabelFormat = "%d / 21"
chart.barLabels.fontName = "Helvetica-Bold"
chart.barLabels.fontSize = 22
chart.barLabels.boxAnchor = "w"
chart.barLabels.dx = 10
chart.bars.strokeColor = None
for i, color in enumerate(["#7C9DB5", "#227C80", "#315B98", "#A4ADB7"]):
    chart.bars[0, i].fillColor = HexColor(color)
d.add(chart)
d.add(String(315, 148, "Number of successful opportunities", fontName="Helvetica", fontSize=20, fillColor=HexColor("#4C6177")))
d.add(String(64, 92, "C2 stopped at 50/72 dialogues; C3 not run. No confirmatory decision.", fontName="Helvetica-Bold", fontSize=20, fillColor=HexColor("#8B4D27")))
d.add(String(64, 56, "Descriptive subset. S uses a formula; H/M use an LLM. Not a human study.", fontName="Helvetica", fontSize=19, fillColor=HexColor("#4C6177")))
renderSVG.drawToFile(d, str(OUT / "c2_paired_success.svg"))

def txt(x, y, lines, size=23, color="#14283D", weight=400):
    spans = "".join(f'<tspan x="{x}" dy="{0 if i == 0 else size * 1.45}">{escape(line)}</tspan>' for i, line in enumerate(lines))
    return f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color}">{spans}</text>'

def box(x, y, w, h, lines, fill="#EEF3F8"):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}"/>' + txt(x + 24, y + 43, lines)

def arrow(x1, y1, x2, y2):
    return f'<path d="M{x1},{y1} L{x2},{y2}" stroke="#64798E" stroke-width="3" fill="none" marker-end="url(#arrow)"/>'

def save_svg(name, parts):
    content = '<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720">' \
        '<defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto"><path d="M0,0 L0,6 L8,3 z" fill="#64798E"/></marker></defs>' \
        '<rect width="1280" height="720" fill="#FFFFFF"/>' \
        '<g font-family="Arial Unicode MS,Hiragino Sans,sans-serif">' + ''.join(parts) + '</g></svg>'
    (OUT / name).write_text(content, encoding="utf-8")

save_svg("method_flow.svg", [
    txt(64, 74, ["現行方式：距離評価の根拠を追って候補を選ぶ"], 32, weight=700),
    txt(64, 115, ["方式の概念図。実験結果の図ではない。"], 20, "#4C6177"),
    box(64, 165, 340, 126, ["利用者の評価発話", "近すぎる／遠すぎる／よい"]),
    box(470, 165, 340, 126, ["LLMが意味を構造化", "評価・対象・参照・範囲"]),
    box(876, 165, 340, 126, ["根拠台帳へ保持", "提示案ID・実距離・期限"]),
    arrow(406, 228, 466, 228), arrow(812, 228, 872, 228),
    '<path d="M1046,295 L1046,337 L234,337 L234,376" stroke="#64798E" stroke-width="3" fill="none" marker-end="url(#arrow)"/>',
    box(64, 380, 340, 126, ["有効な証拠を選ぶ", "範囲・撤回・失効を反映"]),
    box(470, 380, 340, 126, ["区間仮説と候補評価", "現行Sは数式で選択"]),
    box(876, 380, 340, 126, ["案をプレビュー", "採用／却下／次の評価"]),
    arrow(406, 443, 466, 443), arrow(812, 443, 872, 443),
    txt(64, 575, ["距離は提示した配置からPythonで計算。LLMの推測距離を採用しない。", "明示指示・幾何制約を満たす候補を先に作り、好みはその範囲で使う。"], 23),
    txt(64, 680, ["出典：距離選好仕様、distance_pref.py。H/Mは別のLLM選択方式。"], 18, "#4C6177"),
])
save_svg("scope_example.svg", [
    txt(64, 74, ["同じ距離の評価でも、次に使える範囲は異なる"], 32, weight=700),
    txt(64, 120, ["例示用の対課題。実験ログからの引用ではない。"], 20, "#4C6177"),
    box(64, 174, 550, 160, ["「この距離ならよい。普段は、", "ほかのベンチもこのくらい」", "→ 一般の好みとして保持"], "#E8F3F2"),
    box(666, 174, 550, 160, ["「点検中のこのベンチだけ、", "この距離ならよい」", "→ 対象と期間を限定して保持"], "#F8EEE6"),
    box(260, 386, 760, 93, ["後続の依頼：「もう一つのベンチも、いい感じに」"]),
    arrow(339, 338, 444, 380), arrow(941, 338, 836, 380),
    box(64, 530, 550, 100, ["参照・種類などの条件が合えば", "保持した証拠を候補の評価に使う"], "#E8F3F2"),
    box(666, 530, 550, 100, ["この限定証拠を別ベンチの", "通常時の好みへ持ち越さない"], "#F8EEE6"),
    arrow(444, 483, 339, 524), arrow(836, 483, 941, 524),
    txt(64, 680, ["範囲は明言・確認で確定。単なる採用や移動指示を好みの証拠にしない。"], 20, "#4C6177"),
])
LEGACY = ROOT / "doc/screenshots/oblique_1_preview.png"
shutil.copyfile(LEGACY, OUT / "legacy_scene_preview.png")
(OUT / "legacy_scene_provenance.json").write_text(json.dumps({
    "source": str(LEGACY.relative_to(ROOT)), "source_sha256": sha(LEGACY),
    "description": "既存の旧版場面表示。撮影日時・現行版との一致は確認していない。",
    "use": "場面の参考のみ。現行距離UIの動作確認・人実験の実施証拠に使わない。",
}, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"paired_counts": COUNTS, "written": sorted(p.name for p in OUT.iterdir() if p.is_file())}, ensure_ascii=False))
