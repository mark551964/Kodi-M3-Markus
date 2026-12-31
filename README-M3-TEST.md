# Kodi M3 Test 2 – webOS 26 (31.12.2026)

**Experimenteller Kodi-23-Alpha-Build für webOS 26.** Die IPK steht nach erfolgreicher ARM-Kompilierung im GitHub-Actions-Artefakt bereit. Test 1 wurde am M3 mit webOS 26 getestet: Nach längerer normaler Pause trat ein FEL-Clock-Timeout auf. Test 2 behebt die im Code bestätigte Fehlerursache; der erneute Gerätetest steht noch aus. Die webOS-25-Version bleibt unverändert.

Basis und Ziel:
- Zaku-gif/Kodi-WebOS-FEL-eARC, Tag v11-webos25-poc,
  https://github.com/Zaku-gif/Kodi-WebOS-FEL-eARC/tree/v11-webos25-poc
- zugrunde liegender Kodi-Commit: Redgrave961/xbmc
  fcb9eae8e1cbda6327230b70a2942eafcaed74f5.
- Ziel: LG OLED M3, webOS 26 (intern 11.2.0), Firmware 43.22.04, KEF X iO über eARC und Bluetooth.
- Neue App-ID: org.markus.kodi.m3test26, Anzeigename LG M3 23er Markus-Version (webOS 26).
  Geplanter Paketname: org.markus.kodi.m3test26_22.90.715_arm.ipk.
  Die vorhandenen Kodi-Apps werden nicht ersetzt.

## Was geändert wurde

1. Tatsächlich ausgewählter Ausgang: die neue Luna-Abfrage
   com.webos.service.audio/getSoundOutput abonniert die aktuelle Route.
   Nur der auf dem M3 bestätigte Wert external_arc mit aktivem eARC und
   TV-Einstellung Pass Through erlaubt eARC-Bypass. Unbekannte oder andere
   Routen sperren den Bypass. Dadurch bleibt Kodis globaler Passthrough-Schalter
   unverändert. Native Starfish-Ausgabe bzw. FFmpeg-Transcoding stehen weiter
   zur Verfügung.
2. Wechsel während der Wiedergabe: Die bestehende Kodi-Nachricht
   TMSG_MEDIA_RESTART öffnet die Medienpipeline auf der aktuellen Position
   erneut, wenn die Eignung für eARC-Bypass wechselt. Verlust der Eignung
   wird sofort verarbeitet, Wiederkehr nach 500 ms stabiler Eignung.
   Höchstens ein Neustart pro offener Pipeline; nicht im Pausen- oder
   Ladezustand. Ein kurzer Wiedergabeunterbruch ist beabsichtigt.
   Die Wiederherstellung der gewählten Tonspur am Gerät ist noch zu prüfen.
3. Ohne eARC wird beim bereits vorhandenen Software-Transcoding auf Stereo
   heruntergemischt. Der vorhandene AC3-/EAC3-Transport zu Starfish bleibt
   bestehen; webOS übernimmt die Bluetooth-Ausgabe. Das ist keine
   verlustfreie TrueHD-Atmos-Ausgabe über Bluetooth. Nativ unterstützte
   Codecs werden weiterhin über Starfish verarbeitet.
4. Bei FEL-Wiedergabe nach Pause/Play: Decoder-Ein- und Ausgangsprobes werden
   beobachtet. Wenn innerhalb von 4 bis 6 Sekunden die Eingabe um mindestens
   12 Buffer und die Wiedergabeposition um mindestens 2 Sekunden fortschreitet,
   aber der Decoder keinen neuen Ausgangsbuffer meldet, wird genau ein
   normaler synchroner Seek zur möglichst nahen Wiederanlaufposition angefordert.
   Ohne aussagekräftige Decoderaktivität erfolgt kein automatischer Eingriff.
   Diagnose: [M3-RESUME]. Ein Standbild *hinter* dem Decoder oder eine
   blockierte Eingabepipeline kann damit nicht sicher erkannt werden.
5. Test 2: `SendFelUnits` berücksichtigt den normalen Pausenzustand bei
   Clock- und BufferFull-Warteversuchen. Das Wartebudget wird während der
   Pause auf null gesetzt, der ausstehende FEL-Access-Unit bleibt erhalten.
   Beim Fortsetzen gelten wieder die ursprünglichen Fehlergrenzen
   (1201 Clock- bzw. 1200 BufferFull-Versuche). Echte Fehler werden
   weiterhin gemeldet. Die Ursache des separaten eARC-Umschaltgeräuschs
   ist nicht behoben. Der Hosttest prüft lange Pausen und die beiden
   Timeout-Grenzen; eine vollständige Wiedergabeprüfung auf dem M3 folgt.
6. Persönliche Kennzeichnung (brand.sh): originaler Kodi-Schriftzug mit
   dem Zusatz „LG M3 23er Markus-Version“ auf dem LG-App-Startbild, dem
   Kodi-Splash und dem Home-Logo des integrierten Estuary. Die LG-App-Kachel
   trägt den vollständigen Namen mit dem Zusatz „(webOS 26)“; im kleinen Icon steht „M3 23“.
   Die Test-App hat eine eigene ID (org.markus.kodi.m3test26), getrennt von den vorhandenen Kodi-Apps.
   Für Estuary Mod V2 Piers (22.0+piers.5, b-jesch Commit
   c1b26be6a7688541abb361f7812b1c5dd6229a3d) sind die API-Anforderungen
   xbmc.gui 5.18.0 und xbmc.python 3.0.1 bereits mit Kodi 23 kompatibel:
   Kodi 23 bietet GUI 5.19.0 (ABI ab 5.17.0) und Python 3.1.3 (ABI ab
   3.0.0). Keine künstliche Änderung der Skin-Version oder Abhängigkeiten.
   Der neue unabhängige Skin-Job prüft die Original-XML/Python-Dateien
   und die gepinnten Kodi-API-Manifeste, fügt die Home-Logo-Kennzeichnung
   hinzu und erstellt eine separate Estuary-ModV2-M3-23-Test.zip.
   Diese ZIP ist optional und wird nur im Testprofil installiert. Sie
   ersetzt dort gegebenenfalls den bereits installierten gleichnamigen Skin;
   vorab sichern. Nicht in Kodi 22 installieren. Skinshortcuts und andere
   ursprüngliche Abhängigkeiten müssen im Testprofil verfügbar sein.
   Die tatsächliche Laufzeitkompatibilität mit Kodi 23 bleibt zu testen.
7. Original-FEL/SHVC-Konverter, dessen webOS-26-Decoderpfad und TrueHD-Übertragung
   bleiben erhalten. Keine funktionale Änderung an Skin-API, TV-Firmware, Jailer-Fix oder
   vorhandenen Profilen. Der Build übernimmt weiterhin den Jailer-Fix aus
   der ursprünglichen v11-Buildkette; bei seinem Dialog nur nach Anleitung
   des Entwicklers handeln.

Neue Headerdatei und Test: M3PlaybackPolicy.h, m3_policy_test.cpp.
m3_patch.py ist die reproduzierbare Anwendung der Änderungen nach probe.py.
kodi-m3-test1.patch ist dieselbe Änderung als Diff zur v11-gepatchten
Kodi-Basis (nicht nochmals anwenden, wenn m3_patch.py bereits lief).

## Build über GitHub Actions

1. Eigenes GitHub-Repository/Fork auf Basis des Tags v11-webos25-poc anlegen.
   Die Tag-Dateien, einschließlich Original-Lizenzen, müssen vorhanden sein.
2. Die Dateien dieses ZIPs in die Repository-Wurzel kopieren, auch den
   versteckten Ordner .github. Die mitgelieferte webos.yml ersetzt den
   ursprünglichen Workflow: manuell startbar; Push auf die Workflow-Datei im Test-2-Zweig startet ebenfalls einen Build, keine Veröffentlichung
   eines Releases. Die originalen build.sh, package.sh und probe.py bleiben
   unverändert; der Workflow passt Branding und Paketversion beim Build an.
3. Unter Actions "Kodi M3 Test 2 (webOS 26)" > Run workflow wählen.
   Den Zweig markus-webos26-test2 auswählen. Ausschließlich
   GitHub-hosted Ubuntu-24.04-Runner verwenden, nicht am Fernseher oder
   ungeprüft auf dem eigenen PC ausführen. Das ursprüngliche Setup-Skript
   installiert Abhängigkeiten und entfernt nicht benötigte SDKs auf dem Runner.
4. Bei erfolgreichem Compile- und Package-Job das Artefakt
   Kodi-M3-Test2-webOS26 herunterladen und entpacken. Es enthält IPK,
   Quellcode-Hinweise und SHA256SUMS. Hash nachprüfen.
   Parallel entsteht das separate Skin-Artefakt Estuary-ModV2-M3-23-Test.
5. Erst danach die IPK als separate App installieren. Vor Erstinstallation
   Profil/Dateien der bisherigen App nicht verändern. Test mit eigenem
   Material, nicht mit dem wertvollen Produktivprofil; erst nach
   bestätigter Stabilität Benutzerdaten selektiv übernehmen.

## Am LG M3 mit webOS 25 per Root-SSH bestätigt

| Tonausgabe | soundOutput | arcActivation |
|---|---|---|
| KEF X iO | external_arc | eARC |
| Bluetooth-Kopfhörer | bt_soundbar | eARC |

Die ARC-Abfrage meldet auf beiden Wegen weiterhin aktive eARC-Verbindung,
TrueHD und DTS-HD MA. Die alte Prüfung der ARC-Verbindung allein kann
daher den Bluetooth-Ausgang nicht korrekt erkennen. Der neue Code verwendet
den tatsächlich gewählten Ausgang. Der Abfragezugriff aus dem Kodi-App-
Kontext muss beim Test trotzdem bestätigt werden.

## Lokale Verifikation und Einschränkungen

- Originales probe.py und neues m3_patch.py erfolgreich auf den
  benötigten Dateien des gepinnten Kodi-Commits angewendet.
- git diff --check und git apply --check für den zusätzlichen Patch erfolgreich.
- C++20-Policy-Tests auf dem Host mit -Wall -Wextra -Werror -pedantic
  erfolgreich: eARC-Routenmatrix, Wechsel, Pause-/Resume-Watchdog, FEL-Wartebudget bei langer Pause und aktiven Stalls,
  kein Eingriff ohne Eingabe oder Uhrfortschritt, Reset und einmalige Recovery.
- Branding auf den Originalbildern des gepinnten Kodi-Commits gerendert
  und visuell geprüft (1080p-Splash, LG-Startbild, 80/130px Icons,
  Estuary-Logo). Optionaler Mod-V2-Patch gegen Piers-Home.xml geprüft.
- Workflow als YAML geparst, Branding- und Paketprüfungen in den
  ursprünglichen Shell-Skripten nachvollzogen; Shell-Syntax geprüft.
- Vollständige ARM-Kompilierung, Laufzeitzugriff der Kodi-App auf den
  Luna-Dienst und Verhalten bei Bluetooth/eARC-Wechsel sind noch ungetestet.
  Ein Root-SSH-Ergebnis bestätigt nur die API des Fernsehers, nicht deren
  Berechtigungen im Kodi-App-Kontext. Die Werte müssen auf webOS 26 erneut überprüft werden.
- Keine automatische Fallback-Klassifikation für unbekannte Output-Namen:
  wenn der Luna-Dienst nicht zugänglich ist, bleibt eARC-Bypass deaktiviert.
  Das ist absichtlich konservativ und muss am M3 geprüft werden.

## Testplan (M3, webOS 26)

1. KEF eARC: Passthrough in Kodi und Digital Sound Output "Pass Through"
   im LG aktivieren. Mit bekannten FEL-/TrueHD-Testclips prüfen, ob
   Dolby Vision, FEL-Diagnose und TrueHD-Atmos anliegen.
2. Gleicher Clip, gleiche Tonspur, auf Bluetooth wechseln. Passthrough
   bleibt eingeschaltet. Ein kurzer Neustart erlaubt, danach Ton und Bild
   prüfen. Auf KEF zurückwechseln, TrueHD-Ausgabe überprüfen.
3. Pause / Play wiederholt: kurze Pause, lange Pause, zusätzlich Seek,
   wieder mit KEF und Bluetooth. Bild, Ton und Uhr müssen synchron bleiben.
   Falls Standbild auftritt: Zeitpunkt und Diagnose abgleichen.
4. FEL-Testclip erneut; HDR10-, Dolby Vision P8- und SDR-Film testen,
   um Regressionen auszuschließen. Bei Bildfehlern oder Hängern stoppen.
5. Log am TV (nur lesen):
   grep -E '\[(M3-AUDIO|M3-RESUME|FEL-DIAG|EARC-DIAG)\]' /media/developer/apps/usr/palm/applications/org.markus.kodi.m3test26/.kodi/temp/kodi.log | tail -n 100

Lizenz: Kodi-Änderungen unter GPL-2.0-or-later; die ursprünglichen
Dateien und Lizenz-/Copyright-Hinweise des v11-Projekts bleiben bestehen.
Original-FEL von josippapez, eARC von Redgrave961, Integration von Zaku-gif,
Jailer-Fix von mariotaku. Unoffizieller Test, kein offizielles Kodi-Release.
