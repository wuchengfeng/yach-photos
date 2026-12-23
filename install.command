#!/bin/zsh
set -eu
cd "${0:A:h}"
(cd dist && /usr/bin/shasum -a 256 -c SHA256SUMS)
mkdir -p "$HOME/Applications"
target="$HOME/Applications/知音楼存图.app"
if pgrep -x YachPhotos >/dev/null; then
  echo '请先退出知音楼存图，再运行安装。'
  exit 1
fi
if [[ -e "$target" || -L "$target" ]];then
  [[ ! -L "$target" && "$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$target/Contents/Info.plist")" == local.yach.photos.mac ]] || { echo '同名应用无法确认，已取消安装';exit 1; }
fi
stage=$(mktemp -d "$HOME/Applications/.yachphotos.XXXXXX")
ditto -x -k dist/YachPhotos.zip "$stage"
codesign --verify --deep --strict "$stage/知音楼存图.app"
if [[ -d "$target" ]];then mv "$target" "$stage/previous.app";fi
if ! mv "$stage/知音楼存图.app" "$target";then
  if [[ -d "$stage/previous.app" ]];then mv "$stage/previous.app" "$target";fi
  exit 1
fi
rm -rf "$stage"
echo "已安装 $target"
if [[ ${1:-} != --no-open ]];then open "$target";fi
