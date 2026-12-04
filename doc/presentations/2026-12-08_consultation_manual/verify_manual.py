"""貼付原稿の構造・主要値・実送信例を、保存結果に照合する。研究APIは使わない。"""
from __future__ import annotations

import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import zipfile

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[2]
LONG = ROOT / "doc/research/nextver_v15/compress_long_v1/stage2"


class Inspector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.buttons, self.anchors = [], [], []
        self.remote_script = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.append(a["id"])
        if tag == "button" and "data-copy" in a:
            self.buttons.append(a["data-copy"])
        if tag == "a" and a.get("href", "").startswith("#"):
            self.anchors.append(a["href"][1:])
        if tag == "script" and a.get("src"):
            self.remote_script = True


def main():
    checks = []

    def check(label, ok, detail=""):
        checks.append({"check": label, "ok": bool(ok), "detail": detail})

    texts = {}
    all_ids = []
    for name, prefix, expected in (("manuscript_main.md", "M", 25), ("related_work.md", "R", 17), ("manuscript_appendix.md", "A", 30)):
        s = (BASE / name).read_text()
        texts[name] = s
        ids = re.findall(r"^## ([A-Z]+\d{2})\b", s, re.M)
        all_ids.extend(ids)
        check(f"{name}:ページ数・連番", ids == [f"{prefix}{i:02d}" for i in range(1, expected + 1)], str(len(ids)))
        check(f"{name}:コード欄の閉じ忘れ", s.count("```") % 2 == 0)
        check(f"{name}:必須貼付欄", all(s.count(f"### {f}\n") == expected for f in ("タイトル", "本文", "条件・出典", "発表者ノート")))
        check(f"{name}:未確定プレースホルダ", not re.search(r"TODO|TBD|ここに貼|要挿入|INSERT_", s))
    check("全ページIDの一意性", len(all_ids) == len(set(all_ids)))
    html_text = (BASE / "copy_ready.html").read_text()
    inspector = Inspector()
    inspector.feed(html_text)
    check("HTMLのID一意性", len(inspector.ids) == len(set(inspector.ids)))
    check("コピー対象と目次リンク", all(i in inspector.ids for i in inspector.buttons + inspector.anchors), f"コピー欄{len(inspector.buttons)}・目次{len(inspector.anchors)}")
    check("外部スクリプトなし", not inspector.remote_script)
    check("全ページがHTMLに存在", set(all_ids).issubset(inspector.ids))
    js = re.search(r"<script>(.*?)</script>", html_text, re.S).group(1)
    (BASE / "viewer_check.js").write_text(js, encoding="utf-8")

    long = json.loads((LONG / "nv15-cmplong-sel-1/report.json").read_text())
    short = json.loads((LONG / "nv15-cmplong-short-1/report_short_v2.json").read_text())
    main_text = texts["manuscript_main.md"]
    for label, data, target in (("短系列", short["main_C_v2_with_reused_F_R"], {"F": 28, "R": 2, "C": 26}),
                                ("長系列", long["main"], {"F": 12, "R": 4, "C": 10})):
        for cond, n in target.items():
            actual, denom = data[cond]["in_interval"], data[cond]["defined_cells"]
            check(f"{label}:{cond}区間内", actual == n and f"{actual}/{denom}" in main_text, f"{actual}/{denom}")
    calls = [json.loads(x) for x in (LONG / "nv15-cmplong-sel-1/selections.jsonl").read_text().splitlines()]
    sums = {c: sum(x["prompt_tokens"] for x in calls if x["cond"] == c) for c in "FRC"}
    check("全8時点の入力合計", sums == {"F": 93698, "R": 60758, "C": 66564}, str(sums))
    reduction = 100 * (1 - sums["C"] / sums["F"])
    check("入力削減29.0%", round(reduction, 1) == 29.0 and "29.0%" in main_text, str(reduction))
    cost_reduction = 100 * (1 - long["main"]["C"]["selection_cost_usd"] / long["main"]["F"]["selection_cost_usd"])
    check("選択費用削減27.9%", round(cost_reduction, 1) == 27.9 and "27.9%" in main_text, str(cost_reduction))
    api = [json.loads(x) for x in (LONG / "nv15-cmplong-sel-1/api_calls.jsonl").read_text().splitlines()]
    call = next(x for x in api if x["ledger"].get("cell") == "L1|E1|C|r0")
    sent = json.loads(call["transport"]["request"]["messages"][-1]["content"])["preference_state"]
    examples = json.loads((BASE / "examples.json").read_text())
    check("メモリ例が実送信本文と一致", examples["memory_sent"] == sent and "range_m" in sent["preferences"][0])
    check("メモリ例に仮説範囲を混入しない", "L_range" not in json.dumps(sent) and "U_range" not in json.dumps(sent))
    check("実送信と監査カウントを区別", isinstance(sent["preferences"], list))

    for f in ("fig03_fit_short_long.png", "fig04_l3e3_distance.png", "fig05_input_reduction.png", "fig06_cost_measured_vs_model.png"):
        a, b = BASE / "figures" / f, ROOT / "doc/presentations/2026-12-08_copy_ready/figures" / f
        check(f"図:{f}の非変更コピー", hashlib.sha256(a.read_bytes()).digest() == hashlib.sha256(b.read_bytes()).digest())
    forbidden = []
    for p in BASE.rglob("*"):
        if p.suffix in (".md", ".html", ".py", ".json"):
            s = p.read_text()
            if re.search(r"sk-(?:proj-)?[A-Za-z0-9_-]{35,}", s):
                forbidden.append(str(p.relative_to(BASE)))
    check("キー値パターンなし", not forbidden, str(forbidden))

    report = {"date": "2026-12-04", "checks": checks, "passed": sum(x["ok"] for x in checks),
              "failed": sum(not x["ok"] for x in checks), "research_api_calls": 0,
              "not_verified": ["PowerPointアプリでの表示", "ローカルブラウザでのクリップボードの実操作", "全書誌の正式出版PDFとプレプリントの全差分"]}
    (BASE / "verification.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# 手動原稿の確認記録", "", "2026-12-04。資料の検査であり、研究実験の追加ではない。", "",
             f"自動照合：{report['passed']}件一致、{report['failed']}件不一致。", "", "| 項目 | 結果 | 詳細 |", "|---|---|---|"]
    for c in checks:
        lines.append(f"| {c['check']} | {'一致' if c['ok'] else '不一致'} | {str(c['detail']).replace('|', '/')} |")
    lines += ["", "未確認：", ""] + [f"- {s}" for s in report["not_verified"]]
    lines += ["", "数式の意味・旧版の優先選択・D1/D2条件は凍結コードと結果を読み取り照合した。関連研究は各原稿に一次資料と読んだ版を示した。上の自動照合件数を、全文章の正確さや人への有効性の証明には使わない。"]
    (BASE / "verification.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"passed": report["passed"], "failed": report["failed"]}))
    if report["failed"]:
        raise SystemExit(1)
    archive = BASE.with_suffix(".zip")
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(BASE.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                z.write(path, Path(BASE.name) / path.relative_to(BASE))
    print(f"ZIP: {archive.name} ({archive.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
