#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
DEPS="${DEPS:-$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies}"
export SKILL_DIR="${SKILL_DIR:-$HOME/.codex/plugins/cache/openai-primary-runtime/presentations/26.1130.10127/skills/presentations}"
export PATH="$DEPS/bin/override:$DEPS/node/bin:$DEPS/python/bin:$DEPS/native/poppler/poppler/bin:$PATH"
export RUNTIME_PYTHON="$DEPS/python/bin/python3" RUNTIME_NODE_MODULES="$DEPS/node/node_modules"
mkdir -p work/fcache
ref="../seminar_2026-12-28_09-r8-reorganized-fix3/広場の配置設計支援_20261228_09-r8_関連研究改訂版"
cp "$ref.pptx" work/reference.pptx
cp "$ref.pdf" work/reference.pdf
if [[ ! -e work/node_modules ]];then ln -s "$RUNTIME_NODE_MODULES" work/node_modules;fi
cat >work/fonts.conf <<EOF
<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">
<fontconfig><dir>/System/Library/Fonts</dir><cachedir>$PWD/work/fcache</cachedir></fontconfig>
EOF
export FONTCONFIG_PATH="$PWD/work" FONTCONFIG_FILE="$PWD/work/fonts.conf" XDG_CACHE_HOME="$PWD/work/fcache"
export PYTHONDONTWRITEBYTECODE=1
mkdir -p checks
"$RUNTIME_PYTHON" -B src/examples.py
export PATH="/Library/TeX/texbin:$PATH"
"$RUNTIME_PYTHON" -B src/equations.py
"$DEPS/node/bin/node" src/preview.mjs
"$DEPS/node/bin/node" src/inspect.mjs work/reference.pptx before
"$DEPS/node/bin/node" src/deck.mjs
"$DEPS/node/bin/node" src/inspect.mjs work/checked.pptx after
soffice -env:UserInstallation="file://$PWD/work/lo" --headless --convert-to pdf --outdir work work/checked.pptx
pdftoppm -scale-to 1280 -png work/checked.pdf work/final
"$RUNTIME_PYTHON" -B src/verify.py
"$RUNTIME_PYTHON" -B src/records.py
bash src/show-detail.sh
"$RUNTIME_PYTHON" -B "$SKILL_DIR/container_tools/create_montage.py" --input_files work/final-*.png --output_file work/overview.jpg --num_col 6 --cell_width 212 --cell_height 120 --label_mode none --gap 6
cp work/checked.pptx '広場の配置設計支援_20261228_09-r8_提案手法改訂版.pptx'
cp work/checked.pdf '広場の配置設計支援_20261228_09-r8_提案手法改訂版.pdf'
mkdir -p checks/detail
cp work/detail/*.png checks/detail/
cp work/overview.jpg checks/overview.jpg
