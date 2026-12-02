#!/usr/bin/env bash
# בניית קובץ ההתקנה של "תמלול ישיבות" ל-Windows (רץ ב-GitHub Actions על Linux, מתוך שורש המאגר)
set -euo pipefail
ROOT="$(pwd)/transcribe"
VER="$(sed -n 1p "$ROOT/VERSION")"; DATE="$(sed -n 2p "$ROOT/VERSION")"
command -v makensis >/dev/null || { sudo apt-get update -qq && sudo apt-get install -y -qq nsis >/dev/null; }
python -m pip install -q pillow
cd "$ROOT"
curl -sL -o mm https://github.com/mamba-org/micromamba-releases/releases/latest/download/micromamba-linux-64
chmod +x mm
export MAMBA_ROOT_PREFIX="$ROOT/mroot"
./mm create -y -q -p "$ROOT/winpy" --platform win-64 -c conda-forge python=3.12 vc14_runtime
# כל הרכיבים עם גרסאות נעולות (requirements-win.txt), בלי פתרון תלויות – כדי שהבנייה תהיה זהה בכל פעם
python -m pip install -q --no-deps --only-binary=:all: --platform win_amd64 --python-version 3.12 \
  --target "$ROOT/winpy/Lib/site-packages" -r "$ROOT/build/requirements-win.txt"
python build/trim.py "$ROOT/winpy"
curl -sL -o logo.png https://raw.githubusercontent.com/tiktiny/tiktin-tools/main/tiktin-logo.png
mkdir -p "$ROOT/winpy/app" "$ROOT/out"
python build/make_assets.py logo.png "$VER" "$DATE" "$ROOT/winpy/app/version.py" "$ROOT/out/tiktin_transcribe.ico"
cp src/*.py "$ROOT/winpy/app/"
cp -r ../src/fonts "$ROOT/winpy/app/"
python -m compileall -q "$ROOT/winpy/app"
cd build
makensis -V2 -DROOT="$ROOT" -DVERSION="$VER" launcher.nsi
makensis -V2 -DROOT="$ROOT" -DVERSION="$VER" installer.nsi
ls -la "$ROOT/out"
