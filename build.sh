#!/bin/zsh
set -eu
cd "${0:A:h}"
if [[ ! -d build/runtime/cpython-3.12-macos-x86_64-none ]];then
    uv python install -i "$PWD/build/runtime" --no-bin cpython-3.12-macos-aarch64-none cpython-3.12-macos-x86_64-none
fi
app="build/知音楼存图.app"
if [[ -d "$app" ]]; then mv "$app" "build/previous-$(date +%s).app"; fi
r="$app/Contents/Resources"
mkdir -p "$r" "$app/Contents/MacOS"
for cpu in arm64 x86_64; do
  arch=$cpu
  if [[ $cpu == arm64 ]];then arch=aarch64;fi
  rt=build/runtime/cpython-3.12-macos-$arch-none
  mkdir -p "$r/$arch"/{bin,lib}
  cp "$rt/bin/python3.12" "$r/$arch/bin/"
  cp "$rt/lib/libpython3.12.dylib" "$r/$arch/lib/"
  rsync -a --exclude __pycache__ --exclude site-packages --exclude ensurepip --exclude idlelib --exclude tkinter "$rt/lib/python3.12" "$r/$arch/lib/"
  lib="$r/$arch/lib/libpython3.12.dylib"
  install_name_tool -id @rpath/libpython3.12.dylib "$lib"
  codesign --force --sign - "$lib"
  python3 - "$rt" "$r/$arch/lib/python3.12" <<'PYTHON'
import sys,pathlib
for config in pathlib.Path(sys.argv[2]).glob('_sysconfigdata*.py'):
    config.write_text(config.read_text().replace(str(pathlib.Path(sys.argv[1]).resolve()),'/usr/local'))
PYTHON
  if [[ ! -f build/launcher-$cpu || Launcher.swift -nt build/launcher-$cpu ]];then
    swiftc -target "$cpu-apple-macos12.0" Launcher.swift -o build/launcher-$cpu
  fi
done
lipo -create build/launcher-arm64 build/launcher-x86_64 -output "$app/Contents/MacOS/YachPhotos"
site=build/reader/lib/python3.12/site-packages
if [[ ! -d "$site/dfindexeddb" ]];then
 uv venv --python 3.12 build/reader
 uv pip install --python build/reader/bin/python --python-platform aarch64-apple-darwin --only-binary :all: --no-deps dfindexeddb==20260210 cramjam==2.15.0
fi
if [[ ! -d build/intel/cramjam ]];then
 uv pip install --target build/intel --python-version 3.12 --python-platform x86_64-apple-darwin --only-binary :all: cramjam==2.15.0
fi
rsync -a --exclude __pycache__ "$site/dfindexeddb" "$r/"
cp "$site"/dfindexeddb-*.dist-info/licenses/LICENSE "$r/dfindexeddb-LICENSE"
cp "$site"/cramjam-*.dist-info/licenses/LICENSE "$r/cramjam-LICENSE"
mkdir -p "$r/cramjam"
cp "$site/cramjam/__init__.py" "$r/cramjam/"
lipo -create "$site"/cramjam/*.so build/intel/cramjam/*.so -output "$r/cramjam/cramjam.cpython-312-darwin.so"
codesign --force --sign - "$r/cramjam/cramjam.cpython-312-darwin.so"
mkdir -p "$r/src"
cp src/{bridge.py,reader.py,gallery.py,photos.py,gallery.js,gallery.html} "$r/src/"
python3 - <<'PY'
import plistlib,pathlib
p=pathlib.Path('build/知音楼存图.app/Contents/Info.plist')
p.write_bytes(plistlib.dumps(dict(CFBundleName='知音楼存图',CFBundleDisplayName='知音楼存图',CFBundleExecutable='YachPhotos',CFBundleIdentifier='local.yach.photos.mac',CFBundleVersion='1',CFBundleShortVersionString='1.0',CFBundlePackageType='APPL',LSMinimumSystemVersion='12.0',NSHighResolutionCapable=True,NSDownloadsFolderUsageDescription='将选中的原图存入下载目录的知音楼图片文件夹。')))
PY
codesign --force --deep --sign - "$app"
codesign --verify --deep --strict "$app"
mkdir -p dist
ditto -c -k --keepParent --norsrc "$app" dist/YachPhotos.zip
(cd dist && shasum -a 256 YachPhotos.zip > SHA256SUMS)
