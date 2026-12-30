#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Build-time branding on the pinned Kodi/webOS sources.
set -euo pipefail

src="${1:?Usage: brand.sh <Kodi source directory>}"
title='LG M3 23er Markus-Version'
font='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
test -r "$font"
if command -v magick >/dev/null 2>&1; then
  im=(magick)
else
  im=(convert)
fi
media="$src/media"
pack="$src/tools/webOS/packaging"
home="$src/addons/skin.estuary/xml/Home.xml"
for f in "$media/applaunch_screen.png" "$media/splash.jpg" "$media/vendor_logo.png" "$pack/icon.png" "$pack/largeIcon.png" "$home"; do
  test -s "$f"
done

# Native LG launcher: add the subtitle beneath the original Kodi wordmark.
"${im[@]}" "$media/applaunch_screen.png" -font "$font" -pointsize 56 \
  -gravity south -fill '#EAF7FA' -annotate +0+90 "$title" \
  "$media/applaunch_screen.markus.png"
mv "$media/applaunch_screen.markus.png" "$media/applaunch_screen.png"

# Kodi splash: the pinned original artwork contains a Piers-era version badge.
# Replace only that lower badge; retain the logo and credits artwork.
"${im[@]}" "$media/splash.jpg" -fill 'rgba(7,12,24,0.96)' -stroke '#42C6E5' \
  -strokewidth 2 -draw 'roundrectangle 405,718 1515,850 18,18' \
  +stroke -font "$font" -pointsize 51 -fill '#F4FAFF' -gravity center \
  -annotate +0+244 "$title" -quality 94 "$media/splash.markus.jpg"
mv "$media/splash.markus.jpg" "$media/splash.jpg"

# Tiny launcher icons can't fit a 25-character name. Preserve the Kodi symbol,
# add a readable M3 23 label and use the exact title in appinfo.json.
for n in 80 130; do
  if [[ "$n" == 80 ]]; then
    name=icon.png
    point=12
    inset=2
    mark=60
  else
    name=largeIcon.png
    point=19
    inset=5
    mark=98
  fi
  "${im[@]}" -size "${n}x${n}" xc:white \
    \( "$pack/$name" -resize "${mark}x${mark}" \) -gravity north -geometry "+0+${inset}" -composite \
    -font "$font" -pointsize "$point" -gravity south -fill '#09465B' \
    -annotate +0+3 'M3 23' -depth 8 -define png:color-type=2 "$pack/markus-$name"
  mv "$pack/markus-$name" "$pack/$name"
done

# In the bundled Estuary home screen use a widescreen logo with two brand lines.
# Keep the original vendor_logo.png for other skins.
"${im[@]}" -size 960x128 xc:none \
  "$media/vendor_logo.png" -gravity west -geometry +0+0 -composite \
  -font "$font" -pointsize 44 -fill white -gravity northwest \
  -annotate +498+9 'LG M3 23er' -annotate +498+66 'Markus-Version' \
  "$media/vendor_logo_markus.png"

# Exact-anchor edit for the bundled Estuary logo only, no add-on version change.
python3 - "$home" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text()
old = '''<width>192</width>
					<height>56</height>
					<texture>special://xbmc/media/vendor_logo.png</texture>'''
new = '''<width>420</width>
					<height>56</height>
					<texture>special://xbmc/media/vendor_logo_markus.png</texture>'''
if s.count(old) != 1:
    raise SystemExit("Unexpected Estuary vendor logo anchor")
p.write_text(s.replace(old, new))
PY
echo "Markus branding generated: $title"
