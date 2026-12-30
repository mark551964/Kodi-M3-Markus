#!/usr/bin/env python3
"""Verify the pinned Piers skin against the Kodi 23 ABI and create an optional add-on ZIP."""
# SPDX-License-Identifier: GPL-2.0-or-later
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

if len(sys.argv) != 5:
    raise SystemExit("Usage: package-modv2.py SKIN_DIR XBMC_GUI_XML XBMC_PYTHON_XML OUTPUT_ZIP")

skin, gui_xml, python_xml, output = map(Path, sys.argv[1:])
manifest = ET.parse(skin / "addon.xml").getroot()
addon_id = "skin.estuary.modv2"
assert manifest.get("id") == addon_id
assert manifest.get("version") == "22.0+piers.5", "Unexpected skin revision"
assert (skin / "LICENSE.txt").is_file(), "Preserve the original license"

def version(v):
    assert re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", v), v
    return tuple(map(int, v.split(".")))

deps = {i.get("addon"): i.get("version") for i in manifest.findall("./requires/import")}
for name, path in (("xbmc.gui", gui_xml), ("xbmc.python", python_xml)):
    api = ET.parse(path).getroot()
    assert api.get("id") == name
    low = api.find("./backwards-compatibility").get("abi")
    high = api.get("version")
    need = deps[name]
    assert version(low) <= version(need) <= version(high), f"{name}: incompatible"
    print(f"{name}: required {need}; supported {low} through {high}")

# No fabricated API requirements, version changes or layout conversions.
for path in sorted((skin / "xml").rglob("*.xml")):
    ET.parse(path)
for path in sorted(skin.rglob("*.py")):
    compile(path.read_bytes(), str(path), "exec")

subprocess.run([sys.executable, str(Path(__file__).with_name("brand-modv2.py")), str(skin)], check=True)
assert ET.parse(skin / "addon.xml").getroot().attrib == manifest.attrib

output.parent.mkdir(parents=True, exist_ok=True)
with ZipFile(output, "w", ZIP_DEFLATED) as z:
    for path in sorted(skin.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(skin)
        if ".git" in rel.parts or "__pycache__" in rel.parts or path.suffix in (".pre-markus", ".pyc"):
            continue
        z.write(path, f"{addon_id}/{rel.as_posix()}")
with ZipFile(output) as z:
    assert z.testzip() is None
    assert z.read(f"{addon_id}/addon.xml") == (skin / "addon.xml").read_bytes()
    assert z.read(f"{addon_id}/xml/Home.xml").count(b"Markus-Version") == 2
print(f"Verified package: {output}; runtime compatibility must still be tested on TV.")
