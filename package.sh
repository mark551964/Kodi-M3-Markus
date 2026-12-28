#!/usr/bin/env bash
set -euo pipefail
tar -xf bundle/kodi.tar
test "$(head -n1 output/source.txt)" = "$KODI_SHA"
id=org.zakugif.kodi.earc
meta=packaging/appinfo.json
jq -e --arg id "$id" '.id==$id and .title=="Kodi eARC Test"' "$meta"
test -x "packaging/$(jq -r .main "$meta")"
# Bundle upstream webOS Jailer Fix as a disableable system add-on.
rev=4d8c129cb2386a33f97d6a3c4195774c68e699c5
url="https://raw.githubusercontent.com/mariotaku/kodi.addon.webos-jailer-fix/$rev"
addon=addons/service.webos.jailer-fix
mkdir -p "packaging/$addon"
for file in addon.xml script.py autoexec.py; do
  curl -fsSL --retry 3 "$url/kodi.addon.webos-jailer-fix/$file" -o "packaging/$addon/$file"
done
curl -fsSL --retry 3 "$url/LICENSE" -o "packaging/$addon/LICENSE"
echo "mariotaku/kodi.addon.webos-jailer-fix $rev" >> output/source.txt
python3 - <<'PY'
from pathlib import Path
import xml.etree.ElementTree as ET
root = Path("packaging")
name = "service.webos.jailer-fix"
folder = root / "addons" / name
assert ET.parse(folder / "addon.xml").getroot().get("id") == name
for file in ("script.py", "autoexec.py"):
    compile((folder / file).read_bytes(), file, "exec")
manifest = root / "system/addon-manifest.xml"
tree = ET.parse(manifest)
assert name not in [e.text for e in tree.findall("addon")]
ET.SubElement(tree.getroot(), "addon", optional="true").text = name
tree.write(manifest, encoding="utf-8", xml_declaration=True)
PY
# Allow upgrading the same application without removing the existing profile.
jq '.version |= (split(".") | .[2] |= (tonumber + 11 | tostring) | join("."))' "$meta" > output/appinfo.json
jq -e '.version=="22.90.712"' output/appinfo.json
cp output/appinfo.json "$meta"
ares-package --no-minify "$PWD/packaging" -o "$PWD/output"
cd output
shopt -s nullglob
packages=("$id"_*.ipk)
test "${#packages[@]}" -eq 1
pkg=${packages[0]}
test -s "$pkg"
ar t "$pkg" | grep -Fx 'control.tar.gz'
ar p "$pkg" data.tar.gz | tar -tzf - > "$RUNNER_TEMP/ipk-files.txt"
manifest=$(grep -E "(^|/)applications/org[.]zakugif[.]kodi[.]earc/appinfo[.]json$" "$RUNNER_TEMP/ipk-files.txt")
ar p "$pkg" data.tar.gz | tar -xzOf - "$manifest" | jq -e --arg id "$id" '.id==$id and .title=="Kodi eARC Test"'
grep -Fx "$(dirname "$manifest")/$(jq -r .main appinfo.json)" "$RUNNER_TEMP/ipk-files.txt"
for file in addon.xml script.py autoexec.py LICENSE; do
  grep -Fx "$(dirname "$manifest")/$addon/$file" "$RUNNER_TEMP/ipk-files.txt"
done
ar p "$pkg" data.tar.gz | tar -xzOf - "$(dirname "$manifest")/system/addon-manifest.xml" | grep -F 'service.webos.jailer-fix'
sha256sum "$pkg" > SHA256SUMS
sha256sum -c SHA256SUMS
