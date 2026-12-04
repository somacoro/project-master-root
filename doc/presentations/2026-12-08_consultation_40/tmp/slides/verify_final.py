#!/usr/bin/env python3
"""Read-only verification of the reconstructed 73-slide consultation deck.

This script does not create or modify a PowerPoint presentation.  It reads the
final ZIP/XML package with Python's standard library, compares the actual body
notes with their two textual sources, and writes JSON/Markdown evidence into
the new deck's own verification folder.
"""

from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import json
import posixpath
import re
import struct
import sys
import traceback
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
}
EXPECTED_MAIN = 39
EXPECTED_APPENDIX = 34
EXPECTED_SLIDES = EXPECTED_MAIN + EXPECTED_APPENDIX
FONT = "Hiragino Sans W3"
CORRECT_GUARANTEE = "保証付き介入：現観測では、相対改善を保証する候補は見つからなかった"
HERE = Path(__file__).resolve().parent


def lf(value: str) -> str:
    """The ONLY normalization permitted for the three-way notes comparison."""
    return value.replace("\r\n", "\n").replace("\r", "\n")


def read_text_exact(path: Path) -> str:
    # Path.read_text() performs universal-newline conversion implicitly.  Open
    # with newline="" to make the narrowly specified conversion explicit.
    with path.open("r", encoding="utf-8", newline="") as stream:
        return stream.read()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def relative(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def rels_part(part: str) -> str:
    folder, name = posixpath.split(part)
    return posixpath.join(folder, "_rels", name + ".rels")


def relationship_target(part: str, target: str) -> str:
    if target.startswith("/"):
        return posixpath.normpath(target.lstrip("/"))
    return posixpath.normpath(posixpath.join(posixpath.dirname(part), target))


def read_relationships(archive: zipfile.ZipFile, part: str) -> dict[str, dict]:
    relpath = rels_part(part)
    if relpath not in archive.namelist():
        return {}
    root = ET.fromstring(archive.read(relpath))
    return {e.attrib["Id"]: dict(e.attrib) for e in root.findall("pr:Relationship", NS)}


def paragraph_text(paragraph: ET.Element) -> str:
    """Restore one DrawingML paragraph in document order, preserving a:br.

    a:t is included from text runs and fields.  Formatting, paragraph markers,
    endParaRPr, and any text in other note placeholders are not included.
    """
    out = []
    for node in paragraph.iter():
        if node.tag == "{" + NS["a"] + "}t":
            out.append(node.text or "")
        elif node.tag == "{" + NS["a"] + "}br":
            out.append("\n")
    return "".join(out)


def extract_body_notes(notes_root: ET.Element) -> tuple[str, int]:
    """Read only p:sp placeholders explicitly marked p:ph type="body"."""
    bodies = []
    for shape in notes_root.findall(".//p:sp", NS):
        placeholder = shape.find("p:nvSpPr/p:nvPr/p:ph", NS)
        if placeholder is None or placeholder.get("type") != "body":
            continue
        txbody = shape.find("p:txBody", NS)
        if txbody is None:
            bodies.append("")
        else:
            bodies.append("\n".join(paragraph_text(p) for p in txbody.findall("a:p", NS)))
    # A normal notesSlide has exactly one body.  Do not silently concatenate
    # multiple placeholders; the caller records that case as a failure.
    return (bodies[0] if len(bodies) == 1 else ""), len(bodies)


def manuscript_notes(text: str) -> tuple[list[str], list[dict]]:
    """Parse only the text fence immediately beneath the required heading.

    One structural newline precedes a closing fence; it is not note content.
    No strip/rstrip/whitespace or Unicode normalization is performed.
    """
    source = lf(text)
    pattern = re.compile(
        r"^### スピーカーノート全文\n\n```text\n(.*?)\n```(?=\n|$)",
        re.M | re.S,
    )
    values = []
    positions = []
    for match in pattern.finditer(source):
        prefix = source[:match.start()]
        headings = list(re.finditer(r"^## (\d{3}) (\S+) (.*)$", prefix, re.M))
        heading = headings[-1] if headings else None
        values.append(match.group(1))
        positions.append({
            "page": int(heading.group(1)) if heading else None,
            "id": heading.group(2) if heading else None,
            "title": heading.group(3) if heading else None,
            "line": source.count("\n", 0, match.start()) + 1,
        })
    return values, positions


def first_difference(a: str, b: str) -> dict | None:
    if a == b:
        return None
    n = min(len(a), len(b))
    offset = next((i for i in range(n) if a[i] != b[i]), n)
    return {
        "offset": offset,
        "left_length": len(a),
        "right_length": len(b),
        "left_excerpt": a[max(0, offset - 40):offset + 80],
        "right_excerpt": b[max(0, offset - 40):offset + 80],
    }


def visible_data(slide: dict) -> str:
    """Visible prose only; historical notes/source metadata are excluded."""
    fields = (
        "section", "title", "lead", "formula", "flow", "aside", "table",
        "codeCaption", "code", "columns", "caption", "body", "takeaway", "foot",
    )

    def flatten(value):
        if isinstance(value, str):
            return [value]
        if isinstance(value, list):
            return [s for item in value for s in flatten(item)]
        if isinstance(value, dict):
            return [s for key, item in value.items() if key not in {"widths"} for s in flatten(item)]
        return []

    return "\n".join(s for key in fields for s in flatten(slide.get(key)))


def compact(value: str) -> str:
    # This helper is used only for semantic correction/content checks.  It is
    # deliberately NEVER used for any notes equality assertion.
    return re.sub(r"\s+", "", value)


def markdown_table(path: Path) -> list[list[str]]:
    rows = []
    for line in lf(read_text_exact(path)).split("\n"):
        if re.match(r"^\|\d+\|", line):
            rows.append(line[1:-1].split("|"))
    return rows


def png_size(path: Path) -> tuple[int, int]:
    with path.open("rb") as stream:
        header = stream.read(24)
    if len(header) != 24 or header[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Not a PNG: " + str(path))
    return struct.unpack(">II", header[16:24])


def verify(args) -> dict:
    out = args.deck_dir.resolve()
    verify_dir = out / "tmp/slides/verification"
    verify_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "deck": str(out / "output.pptx"),
        "method": "Read-only ZIP/XML and source comparison; no PPTX authoring",
        "notes_normalization": "CRLF/CR to LF only; all other code points and whitespace must match",
        "checks": [],
        "limitations": [
            "PowerPointアプリ上の実表示・修復警告・ノート表示は、このスクリプトでは未確認です。",
            "保存済みPNGの存在・寸法は確認しますが、文字切れ・重なり・数式の読みやすさは別途目視確認が必要です。",
            "出典や研究結果の独立再実験は行っていません。",
        ],
    }

    def check(name, ok, detail=None):
        row = {"name": name, "status": "pass" if ok else "fail"}
        if detail is not None:
            row["detail"] = detail
        report["checks"].append(row)
        return ok

    required = ["output.pptx", "slide_data.json", "manuscript.md", "page_index.md", "old_to_new.md", "source_map.md", "research_index.md"]
    missing = [name for name in required if not (out / name).is_file()]
    if not check("required_files", not missing, {"missing": missing}):
        return report
    data = json.loads(read_text_exact(out / "slide_data.json"))
    old_path = out.parent / "2026-12-08_consultation_review/slide_data.json"
    old = json.loads(read_text_exact(old_path))
    check("slide_data_count", len(data) == EXPECTED_SLIDES, {"actual": len(data), "expected": EXPECTED_SLIDES})
    main = [d for d in data if d.get("part") == "本編"]
    appendix = [d for d in data if d.get("part") == "付録"]
    check("main39_appendix34", len(main) == EXPECTED_MAIN and len(appendix) == EXPECTED_APPENDIX,
          {"main": len(main), "appendix": len(appendix)})
    check("data_page_sequence", [d.get("page") for d in data] == list(range(1, EXPECTED_SLIDES + 1)))
    check("part_sequence", [d.get("part") for d in data] == ["本編"] * EXPECTED_MAIN + ["付録"] * EXPECTED_APPENDIX)
    check("main_id_sequence", [d.get("id") for d in main] == [f"M{i:02d}" for i in range(1, EXPECTED_MAIN + 1)])
    appendix_old = [d for d in old if 83 <= d.get("page", 0) <= 116]
    check("appendix_old83_116_one_to_one", len(appendix_old) == EXPECTED_APPENDIX and
          [d.get("old_pages") for d in appendix] == [[i] for i in range(83, 117)] and
          [d.get("id") for d in appendix] == [d.get("id") for d in appendix_old],
          [{"new_page": d.get("page"), "id": d.get("id"), "old_pages": d.get("old_pages")} for d in appendix])
    covered = {p for d in data for p in d.get("old_pages", [])}
    check("old116_coverage", set(range(1, 117)) <= covered, {"unmapped": sorted(set(range(1, 117)) - covered)})

    # Preserve every appendix's editable content and experiment-index table.
    # The requested corrections and two exact, documented display cleanups
    # are permitted.  None of these allowances affects the notes comparison.
    content_fields = ("section", "kind", "title", "body", "lead", "table", "formula", "code", "codeCaption", "columns", "flow", "aside", "caption", "takeaway")
    preservation_differences = []
    display_cleanups = []
    for previous, final in zip(appendix_old, appendix):
        for field in content_fields:
            if previous.get("page") == 83 and field == "body":
                continue
            if previous.get("page") == 86 and field == "title":
                continue
            if previous.get("page") == 104 and field == "title":
                expected = previous.get(field, "").replace("E28〜E28", "E28")
                if final.get(field) != expected:
                    preservation_differences.append({"old_page": 104, "new_page": final.get("page"), "field": field})
                else:
                    display_cleanups.append({"old_page": 104, "new_page": final.get("page"), "field": field,
                                             "change": "E28〜E28をE28へ表記整理。実験・行・ページは保持。"})
                continue
            if previous.get("page") == 111 and field == "code":
                expected = previous.get(field, "").replace("落ち着きます\n", "落ち着きます")
                if final.get(field) != expected:
                    preservation_differences.append({"old_page": 111, "new_page": final.get("page"), "field": field})
                else:
                    display_cleanups.append({"old_page": 111, "new_page": final.get("page"), "field": field,
                                             "change": "source_text/source_spanの旧表示用手動改行2箇所だけ除去。その他の全字・キーは保持。"})
                continue
            if previous.get(field) != final.get(field):
                preservation_differences.append({"old_page": previous["page"], "new_page": final.get("page"), "field": field})
    check("appendix_content_structure_preserved", not preservation_differences,
          {"differences": preservation_differences, "documented_display_cleanups": display_cleanups})

    ms_notes, ms_positions = manuscript_notes(read_text_exact(out / "manuscript.md"))
    json_notes = [lf(d.get("notes_full", "")) for d in data]
    check("notes_full_73_nonempty", len(json_notes) == EXPECTED_SLIDES and all(json_notes))
    check("manuscript_note_blocks_73", len(ms_notes) == EXPECTED_SLIDES, {"actual": len(ms_notes)})
    check("manuscript_page_ids", [(p["page"], p["id"], p["title"]) for p in ms_positions] ==
          [(d["page"], d["id"], d["title"]) for d in data], ms_positions)
    md_diffs = [{"page": i + 1, **first_difference(a, b)} for i, (a, b) in enumerate(zip(json_notes, ms_notes)) if a != b]
    check("notes_json_equals_manuscript_exact", len(ms_notes) == len(json_notes) and not md_diffs, md_diffs)
    note_shape_errors = []
    note_structure_errors = []
    for d in data:
        n = lf(d.get("notes_full", ""))
        if not n.startswith("① 話す説明\n") or "\n\n② 参照用の出典・実装注記（読み上げ不要）\n" not in n:
            note_structure_errors.append(d.get("page"))
        if f"ページID：{d['id']}／新版{d['page']}ページ" not in n or f"旧ページ：{'・'.join(map(str, d.get('old_pages', [])))}" not in n:
            note_shape_errors.append(d.get("page"))
    check("notes_spoken_reference_separation", not note_structure_errors, {"bad_pages": note_structure_errors})
    check("notes_page_ids_and_mapping", not note_shape_errors, {"bad_pages": note_shape_errors})

    extracted = []
    slide_texts = []
    native = []
    fonts = collections.Counter()
    font_sizes = collections.Counter()
    package_parts = []
    xml_errors = []
    notes_meta = []
    with zipfile.ZipFile(out / "output.pptx") as archive:
        bad_member = archive.testzip()
        check("pptx_zip_crc", bad_member is None, {"bad_member": bad_member})
        for name in archive.namelist():
            if name.endswith((".xml", ".rels")):
                try:
                    ET.fromstring(archive.read(name))
                except ET.ParseError as exc:
                    xml_errors.append({"part": name, "error": str(exc)})
        check("pptx_xml_well_formed", not xml_errors, xml_errors)
        presentation = ET.fromstring(archive.read("ppt/presentation.xml"))
        prs_rels = read_relationships(archive, "ppt/presentation.xml")
        ids = presentation.findall("p:sldIdLst/p:sldId", NS)
        for slide_id in ids:
            rid = slide_id.get("{" + NS["r"] + "}id")
            relation = prs_rels[rid]
            package_parts.append(relationship_target("ppt/presentation.xml", relation["Target"]))
        check("pptx_slide_count73", len(package_parts) == EXPECTED_SLIDES, {"actual": len(package_parts)})
        size = presentation.find("p:sldSz", NS)
        if size is not None:
            cx, cy = int(size.get("cx", 0)), int(size.get("cy", 0))
            check("slide_aspect16_9", cx * 9 == cy * 16, {"cx": cx, "cy": cy})
        else:
            check("slide_aspect16_9", False, {"reason": "p:sldSz missing"})
        for number, slide_part in enumerate(package_parts, 1):
            root = ET.fromstring(archive.read(slide_part))
            slide_texts.append("\n".join(paragraph_text(p) for p in root.findall(".//a:p", NS)))
            shapes = root.findall(".//p:sp", NS)
            text_shapes = sum(1 for shape in shapes if any((t.text or "") for t in shape.findall("p:txBody//a:t", NS)))
            tables = root.findall(".//a:tbl", NS)
            cell_count = sum(len(t.findall("a:tr/a:tc", NS)) for t in tables)
            pictures = len(root.findall(".//p:pic", NS))
            table_fonts = collections.Counter()
            for elem in root.iter():
                if elem.tag in {"{" + NS["a"] + "}" + key for key in ("latin", "ea", "cs")}:
                    value = elem.get("typeface", "")
                    if value:
                        fonts[value] += 1
                if elem.tag in {"{" + NS["a"] + "}" + key for key in ("rPr", "defRPr", "endParaRPr")} and elem.get("sz"):
                    font_sizes[int(elem.get("sz")) / 100] += 1
            for table in tables:
                for elem in table.iter():
                    if elem.tag in {"{" + NS["a"] + "}" + key for key in ("latin", "ea", "cs")} and elem.get("typeface"):
                        table_fonts[elem.get("typeface")] += 1
            native.append({"page": number, "slide_part": slide_part, "native_text_shapes": text_shapes,
                           "native_tables": len(tables), "native_cells": cell_count, "pictures": pictures,
                           "explicit_table_fonts": dict(table_fonts)})
            rels = read_relationships(archive, slide_part)
            note_rels = [r for r in rels.values() if r.get("Type", "").endswith("/notesSlide")]
            if len(note_rels) != 1:
                extracted.append("")
                notes_meta.append({"page": number, "notes_relationship_count": len(note_rels), "body_placeholders": 0})
                continue
            notes_part = relationship_target(slide_part, note_rels[0]["Target"])
            notes_root = ET.fromstring(archive.read(notes_part))
            note, body_count = extract_body_notes(notes_root)
            extracted.append(lf(note))
            notes_meta.append({"page": number, "notes_part": notes_part, "notes_relationship_count": 1,
                               "body_placeholders": body_count, "characters": len(note)})

    check("notes_one_body_placeholder_per_slide", len(notes_meta) == EXPECTED_SLIDES and all(
        n["notes_relationship_count"] == 1 and n["body_placeholders"] == 1 for n in notes_meta), notes_meta)
    pptx_json_diffs = [{"page": i + 1, **first_difference(a, b)} for i, (a, b) in enumerate(zip(json_notes, extracted)) if a != b]
    pptx_md_diffs = [{"page": i + 1, **first_difference(a, b)} for i, (a, b) in enumerate(zip(ms_notes, extracted)) if a != b]
    check("notes_pptx_equals_json_exact", len(extracted) == len(json_notes) and not pptx_json_diffs, pptx_json_diffs)
    check("notes_pptx_equals_manuscript_exact", len(extracted) == len(ms_notes) and not pptx_md_diffs, pptx_md_diffs)
    with (verify_dir / "extracted_final_notes.json").open("w", encoding="utf-8", newline="\n") as stream:
        json.dump([{"page": i + 1, "id": data[i].get("id") if i < len(data) else None,
                    "notes_full": value} for i, value in enumerate(extracted)], stream, ensure_ascii=False, indent=2)
        stream.write("\n")

    check("editable_native_text_all73", len(native) == EXPECTED_SLIDES and all(n["native_text_shapes"] > 0 for n in native), native)
    check("editable_native_tables_present", sum(n["native_tables"] for n in native) > 0,
          {"tables": sum(n["native_tables"] for n in native), "cells": sum(n["native_cells"] for n in native)})
    check("no_slide_bitmap_replacement", sum(n["pictures"] for n in native) == 0,
          {"pictures": sum(n["pictures"] for n in native)})
    unexpected = sorted(f for f in fonts if f != FONT and not f.startswith("+"))
    check("native_text_table_font", fonts[FONT] > 0 and not unexpected,
          {"expected": FONT, "explicit_typefaces": dict(fonts), "unexpected_explicit_fonts": unexpected,
           "note": "未指定runは継承書式を用いるため、各runへの個別フォント指定は要求しない。"})
    report["native_objects"] = native
    report["explicit_font_sizes_pt"] = dict(sorted(font_sizes.items()))

    expected_index = [[str(d["page"]), d["id"], d["part"], d["title"], "・".join(map(str, d.get("old_pages", [])))] for d in data]
    actual_index = markdown_table(out / "page_index.md")
    check("page_index_73_exact", actual_index == expected_index,
          {"rows": len(actual_index), "mismatch_pages": [i + 1 for i, (a, b) in enumerate(zip(actual_index, expected_index)) if a != b]})
    actual_mapping = markdown_table(out / "old_to_new.md")
    expected_mapping = []
    for previous in old:
        targets = [d for d in data if previous["page"] in d.get("old_pages", [])]
        expected_mapping.append([
            str(previous["page"]), previous["id"] + " " + previous["title"],
            "／".join(str(d["page"]) + " " + d["id"] for d in targets) or "未対応",
            "付録を保持" if previous["page"] >= 83 else "要点・条件・結果を統合" if targets else "未対応",
        ])
    check("old_to_new_index116_exact", actual_mapping == expected_mapping,
          {"rows": len(actual_mapping), "mismatch_old_pages": [i + 1 for i, (a, b) in enumerate(zip(actual_mapping, expected_mapping)) if a != b]})
    source_rows = markdown_table(out / "source_map.md")
    check("source_map73_ids", len(source_rows) == EXPECTED_SLIDES and
          [(r[0], r[1], r[2]) for r in source_rows if len(r) >= 3] ==
          [(str(d["page"]), d["id"], d["title"]) for d in data], {"rows": len(source_rows)})
    research_count = collections.Counter(d.get("research") for d in main if d.get("research"))
    check("related_research10_papers13_slides", len(research_count) == 10 and sum(research_count.values()) == 13 and
          sorted(research_count.values()) == [1] * 7 + [2] * 3, dict(research_count))

    def pages_for(old_page):
        return [d for d in data if old_page in d.get("old_pages", [])]

    def screen_for(slides):
        return compact("\n".join(visible_data(d) for d in slides))

    def actual_for(slides):
        return compact("\n".join(slide_texts[d["page"] - 1] for d in slides if 0 < d["page"] <= len(slide_texts)))

    def both_have(slides, predicate):
        return bool(slides) and predicate(screen_for(slides)) and predicate(actual_for(slides))

    p14 = pages_for(14)
    check("correction1_benchpres152_and5", both_have(p14, lambda s: "平均約152属性" in s and "選好5属性" in s),
          {"new_pages": [d["page"] for d in p14], "requirement": "平均約152属性を含むメモリのうち、選好5属性の適用・抑制を評価"})
    p83 = pages_for(83)
    c83 = both_have(p83, lambda s: "局所・未確定" in s and "同じepisode" in s)
    c83 = c83 and all("一般選好にも一律" in d.get("spoken", "") for d in p83)
    check("correction2_episode_limited_to_local_uncertain", c83,
          {"new_pages": [d["page"] for d in p83], "requirement": "同じepisodeの条件は局所・未確定の根拠に限定"})
    p63 = pages_for(63)
    check("correction3_unreached_success0_denominator", both_have(p63, lambda s: "未到達は成功数0として分母に残す" in s),
          {"new_pages": [d["page"] for d in p63]})
    p86 = pages_for(86)
    check("correction4_guarantee_observation_scope", any(d.get("title") == CORRECT_GUARANTEE for d in p86) and
          both_have(p86, lambda s: compact(CORRECT_GUARANTEE) in s), {"new_pages": [d["page"] for d in p86]})
    p69 = pages_for(69)
    check("correction5_long_restrictions0of8_unverified", both_have(p69, lambda s:
          "非空の制限項目" in s and ("全8時点0" in s or "0/8" in s or "8時点中ゼロ" in s) and
          "独立した利益は未確認" in s), {"new_pages": [d["page"] for d in p69]})
    prohibited = ["各5属性を既知の自然言語メモリ", "未到達も失敗0として", "改善できる候補がなかった"]
    all_visible = "\n".join(visible_data(d) for d in data)
    all_spoken = "\n".join(d.get("spoken", "") for d in data)
    occurrences = [phrase for phrase in prohibited if phrase in all_visible or phrase in all_spoken]
    check("superseded_misleading_phrases_absent", not occurrences, {"found": occurrences})

    preview = out / "tmp/slides/preview"
    png_errors = []
    pngs = []
    for page in range(1, EXPECTED_SLIDES + 1):
        image = preview / f"slide-{page:03d}.png"
        if not image.is_file():
            png_errors.append({"page": page, "error": "missing"})
            continue
        try:
            width, height = png_size(image)
            pngs.append({"page": page, "width": width, "height": height})
            if width * 9 != height * 16:
                png_errors.append({"page": page, "error": "aspect ratio", "width": width, "height": height})
        except Exception as exc:
            png_errors.append({"page": page, "error": str(exc)})
    check("rendered_pngs73_present16_9", len(pngs) == EXPECTED_SLIDES and not png_errors,
          {"valid_pngs": len(pngs), "errors": png_errors})
    precheck = verify_dir / "layout_precheck.json"
    if precheck.is_file():
        layout = json.loads(read_text_exact(precheck))
        check("layout_builder_precheck", not layout.get("issues"), {"issues": layout.get("issues", [])})
    else:
        check("layout_builder_precheck", False, {"error": "layout_precheck.json missing"})
    baseline_path = verify_dir / "protected_hashes.json"
    if baseline_path.is_file():
        baseline = json.loads(read_text_exact(baseline_path))
        protection = []
        for path, expected in baseline.items():
            source = out.parent / path
            actual = sha256(source) if source.is_file() else None
            protection.append({"file": path, "matches": actual == expected, "sha256": actual})
        check("protected_originals_unchanged", bool(protection) and all(d["matches"] for d in protection), protection)
    else:
        check("protected_originals_unchanged", False, {"error": "protected_hashes.json missing; no baseline to compare"})
    report["input_sha256"] = {name: sha256(out / name) for name in required}
    return report


def save_report(report: dict, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    failures = [row for row in report["checks"] if row["status"] == "fail"]
    report["passed"] = not failures
    report["summary"] = {"checks": len(report["checks"]), "passed": len(report["checks"]) - len(failures), "failed": len(failures)}
    (folder / "final_verification.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# 最終PPTXの読み取り検証", "", f"実施時刻：{report['generated_at']}", "",
             f"結果：{'合格' if report['passed'] else '要修正'}（{report['summary']['passed']}/{report['summary']['checks']}検証）", "",
             "PPTXの実際のノートbodyだけを抽出し、原稿・共通データとの一致を確認しています。文字列の比較では改行コード以外を変更していません。", "",
             "|検証|結果|", "|---|---|"]
    for row in report["checks"]:
        lines.append(f"|{row['name']}|{'合格' if row['status'] == 'pass' else '要修正'}|")
    if failures:
        lines += ["", "## 要修正の詳細", ""]
        for row in failures:
            lines += ["### " + row["name"], "", "```json", json.dumps(row.get("detail"), ensure_ascii=False, indent=2), "```", ""]
    lines += ["", "## 確認範囲と未確認事項", ""]
    lines += ["- " + value for value in report["limitations"]]
    lines += ["", "主要項目：本編39枚・付録34枚、旧83〜116の1対1保持、ページ索引、旧116枚からの対応、指定5訂正、編集可能なネイティブ文字・表、ヒラギノ角ゴシックW3の明示指定、ノート73件の3者一致。", ""]
    (folder / "final_verification.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deck-dir", type=Path, default=HERE.parents[1], help="Dedicated final deck directory")
    args = parser.parse_args()
    folder = args.deck_dir.resolve() / "tmp/slides/verification"
    try:
        report = verify(args)
    except Exception as exc:
        report = {
            "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "deck": str(args.deck_dir.resolve() / "output.pptx"),
            "checks": [{"name": "verification_script_completion", "status": "fail", "detail": {"error": str(exc), "traceback": traceback.format_exc()}}],
            "limitations": ["検証中にエラーがあり、全検証は完了していません。", "PowerPointアプリ上の実表示は未確認です。"],
        }
    save_report(report, folder)
    print(json.dumps({"passed": report["passed"], "checks": report["summary"]["checks"],
                      "passed_checks": report["summary"]["passed"], "failed_checks": report["summary"]["failed"],
                      "report": str(folder / "final_verification.md")}, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
