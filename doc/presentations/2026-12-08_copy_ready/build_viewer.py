"""貼付用Markdownから、ローカルで開くコピー用HTMLを作る。研究API・実験は使わない。"""
from __future__ import annotations

import html
from pathlib import Path
import re
import shutil

BASE = Path(__file__).resolve().parent


def inline(text: str) -> str:
    text = html.escape(text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    return text


def cells(line: str) -> list[str]:
    return re.split(r"(?<!\\)\|", line.strip().strip("|"))


def render(text: str) -> str:
    lines = text.strip().splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        if not s or s == "---":
            i += 1
            continue
        if re.match(r"^#{1,4} ", s):
            level = min(len(s.split(" ", 1)[0]), 3)
            out.append(f"<h{level}>" + inline(s.split(" ", 1)[1]) + f"</h{level}>")
            i += 1
            continue
        if s.startswith("```"):
            i += 1
            code = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            out.append("<pre>" + html.escape("\n".join(code)) + "</pre>")
            i += 1
            continue
        if s.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                row = [x.strip().replace(r"\|", "|") for x in cells(lines[i])]
                if not all(re.fullmatch(r":?-+:?", x) for x in row):
                    rows.append(row)
                i += 1
            out.append('<div class="table-wrap"><table>')
            for j, row in enumerate(rows):
                tag = "th" if j == 0 else "td"
                out.append("<tr>" + "".join(f"<{tag}>{inline(x)}</{tag}>" for x in row) + "</tr>")
            out.append("</table></div>")
            continue
        image = re.search(r"(?:\]\(|`)(figures/[^`)]+\.(?:svg|png))", s)
        if image:
            path = image.group(1)
            png = str(Path(path).with_suffix(".png"))
            if (BASE / png).exists():
                path = png
            out.append(f'<p>{inline(s)}</p><a href="{html.escape(path)}"><img class="figure" src="{html.escape(path)}" alt="挿入する図"></a>')
        else:
            s = re.sub(r"^\s*[-*]\s+", "・", s)
            out.append("<p>" + inline(s) + "</p>")
        i += 1
    return "\n".join(out)


def pages(path: Path):
    text = path.read_text()
    matches = list(re.finditer(r"^## ([MA]\d{2})(?: (.*))?$", text, flags=re.M))
    for i, m in enumerate(matches):
        block = text[m.end(): matches[i + 1].start() if i + 1 < len(matches) else len(text)]
        fields = list(re.finditer(r"^### (.*)$", block, flags=re.M))
        title = m.group(2) or ""
        parts = []
        for j, field in enumerate(fields):
            name = field.group(1)
            content = block[field.end(): fields[j + 1].start() if j + 1 < len(fields) else len(block)].strip()
            if name == "タイトル":
                title = re.sub(r"^```text\s*|\s*```$", "", content).strip()
            else:
                parts.append((name, content))
        yield m.group(1), title, parts


def build():
    all_pages = list(pages(BASE / "manuscript_main.md")) + list(pages(BASE / "manuscript_appendix.md"))
    navigation = []
    articles = []
    for page_id, title, parts in all_pages:
        navigation.append(f'<a href="#{page_id}">{page_id} {html.escape(title)}</a>')
        sections = [("タイトル", "```text\n" + title + "\n```")] + parts
        cards = []
        for n, (name, content) in enumerate(sections):
            section_id = f"{page_id}-{n}"
            table = "表をコピー" if re.search(r"^\s*\|", content, re.M) else "コピー"
            cards.append(f'<section><header><h3>{html.escape(name)}</h3><button type="button" data-copy="{section_id}">{table}</button></header><div class="copy-content" id="{section_id}">{render(content)}</div></section>')
        articles.append(f'<article id="{page_id}"><h2>{page_id}　{html.escape(title)}</h2>{"".join(cards)}</article>')
    methods = render((BASE / "experiment_methods.md").read_text())
    navigation.append('<a href="#methods">各実験で比べた手法の一覧</a>')
    methods_card = '<section id="methods"><header><h3>各実験で何を比較したか</h3><button type="button" data-copy="methods-content">コピー</button></header><div class="copy-content" id="methods-content">' + methods + '</div></section>'
    page = """<!doctype html>
<html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>12/8報告：訂正反映済みコピー用原稿</title>
<style>
:root{font-family:-apple-system,BlinkMacSystemFont,"Hiragino Sans","Yu Gothic",sans-serif;color:#24313f;background:#f4f6f8;font-size:16px}
body{margin:0}nav{position:fixed;inset:0 auto 0 0;overflow:auto;width:245px;padding:18px;background:white;border-right:1px solid #d9e0e6;box-sizing:border-box}
nav a{display:block;padding:7px 0;color:#1d537d;text-decoration:none;font-size:13px;line-height:1.5}main{max-width:1080px;margin-left:270px;padding:24px}
.intro{background:#e8f0f6;padding:18px 22px;border-radius:8px;line-height:1.8}h1{font-size:26px}h2{font-size:23px}h3{font-size:17px;margin:0}
article{scroll-margin-top:15px;margin:30px 0 55px}section{margin:12px 0;background:white;border:1px solid #d9e0e6;border-radius:8px;overflow:hidden}
header{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:12px 16px;background:#f9fafb;border-bottom:1px solid #e4e8ec}
button{font:inherit;font-size:14px;color:#fff;background:#285e85;border:0;border-radius:5px;padding:7px 14px;cursor:pointer}button:focus-visible,a:focus-visible{outline:3px solid #d59624}
.copy-content{padding:15px 18px;line-height:1.75}.copy-content p{margin:0 0 7px}.copy-content pre{font:inherit;line-height:1.8;white-space:pre-wrap;margin:0}
table{border-collapse:collapse;width:100%;font-size:15px}th,td{border:1px solid #bcc8d2;padding:9px;text-align:left;vertical-align:top}th{background:#edf3f7}.table-wrap{overflow:auto}
.figure{max-width:100%;height:auto;border:1px solid #ddd;display:block;margin-top:12px}code{font-size:.9em;background:#f2f4f6;padding:1px 3px}
#status{position:fixed;bottom:18px;right:18px;background:#203446;color:white;padding:10px 16px;border-radius:7px;display:none}
@media(max-width:800px){nav{position:static;width:auto;max-height:220px;border-bottom:1px solid #ddd}main{margin:0;padding:16px}}
@media print{nav,button,.intro,#status{display:none}main{margin:0;padding:0}article{break-before:page}section{break-inside:avoid}}
</style>
<nav><strong>本編12枚・付録30枚</strong>NAVIGATION</nav>
<main><h1>訂正反映済み：PowerPointへコピーする原稿</h1>
<div class="intro">各項目の「コピー」で、その欄の文章をコピーできます。タイトルはタイトル欄、本文は本文欄、条件・出典は下部、発表者ノートはノート欄へ貼ってください。図はクリックして開くか、PNGを挿入してください。方法はM04〜M06で「何を記録し、何をLLMへ渡し、どう選ばせたか」を説明します。表が表として貼れない場合は、PowerPointの表へセルごとに移せます。</div>
ARTICLES</main><div id="status" role="status" aria-live="polite"></div>
<script>
function plain(node){const parts=[];for(const el of node.children){if(el.classList.contains('table-wrap')){parts.push([...el.querySelectorAll('tr')].map(r=>[...r.cells].map(c=>c.innerText.replace(/\\s*\\n\\s*/g,' ')).join('\\t')).join('\\n'))}else if(!el.querySelector('img'))parts.push(el.innerText)}return parts.join('\\n').trim()}
function legacyCopy(node){const copy=document.createElement('div');copy.contentEditable='true';copy.style.cssText='position:fixed;left:-10000px;top:0';copy.innerHTML=node.innerHTML;document.body.appendChild(copy);const sel=window.getSelection(),r=document.createRange();r.selectNodeContents(copy);sel.removeAllRanges();sel.addRange(r);const ok=document.execCommand('copy');sel.removeAllRanges();copy.remove();if(!ok)throw Error('copy denied')}
function status(message){const el=document.getElementById('status');el.textContent=message;el.style.display='block';setTimeout(()=>{el.style.display='none'},2200)}
document.addEventListener('click',async e=>{const button=e.target.closest('button[data-copy]');if(!button)return;const node=document.getElementById(button.dataset.copy);try{if(navigator.clipboard&&window.ClipboardItem){await navigator.clipboard.write([new ClipboardItem({'text/html':new Blob([node.innerHTML],{type:'text/html'}),'text/plain':new Blob([plain(node)],{type:'text/plain'})})])}else legacyCopy(node);status('コピーしました')}catch(error){try{legacyCopy(node);status('コピーしました')}catch(second){status('この欄の文章を選択してコピーしてください')}}});
</script></html>"""
    (BASE / "copy_ready.html").write_text(page.replace("NAVIGATION", "".join(navigation)).replace("ARTICLES", "".join(articles) + methods_card))
    assets = BASE / "assets"
    assets.mkdir(exist_ok=True)
    old = BASE.parent / "2026-12-08/assets"
    for name in ("legacy_scene_preview.png", "legacy_scene_provenance.json"):
        shutil.copy2(old / name, assets / name)
    print(f"copy_ready.html: {len(all_pages)} pages")


if __name__ == "__main__":
    build()
