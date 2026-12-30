#!/usr/bin/env python3
"""Optional cosmetic-only patch for b-jesch Estuary Mod v2 Piers Home.xml.
Apply only to a copy of the add-on used by the M3 test app, never globally.
"""
# SPDX-License-Identifier: GPL-2.0-or-later
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

if len(sys.argv) != 2:
    raise SystemExit("Usage: python3 brand-modv2.py path/to/skin.estuary.modv2")
root = Path(sys.argv[1])
p = root / "xml" / "Home.xml"
source = p.read_text(encoding="utf-8")
if "LG M3 23er" in source:
    raise SystemExit("Branding already present; no changes made")
anchors = [
    "<texture>icons/logo-text.png</texture>",
    "<texture>$VAR[LogoTextVar]</texture>",
]
# Insert inside each logo's existing group; inherit its theme and visibility.
def labels():
    out = []
    for top, line in ((1, "LG M3 23er"), (28, "Markus-Version")):
        out.append(f"""
				<control type="label">
					<left>265</left>
					<top>{top}</top>
					<width>240</width>
					<height>27</height>
					<font>font10</font>
					<align>left</align>
					<aligny>center</aligny>
					<textcolor>white</textcolor>
					<shadowcolor>$VAR[ShadowColorVar]</shadowcolor>
					<label>{line}</label>
					<visible>!Skin.HasSetting(MinimizeMainMenu)</visible>
				</control>""")
    return "".join(out)
for key in anchors:
    anchor = key + "\n\t\t\t\t\t<visible>!Skin.HasSetting(MinimizeMainMenu)</visible>\n\t\t\t\t</control>"
    if source.count(anchor) != 1:
        raise SystemExit(f"Unexpected skin version: {key}; no changes written")
    source = source.replace(anchor, anchor + labels(), 1)
ET.fromstring(source)
backup = p.with_name("Home.xml.pre-markus")
if backup.exists():
    raise SystemExit("Backup already exists; no changes written")
backup.write_bytes(p.read_bytes())
p.write_text(source, encoding="utf-8")
print("Markus branding added to both Piers home logo groups. Backup: " + str(backup))
