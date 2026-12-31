# LG M3 23er Markus-Version – webOS 26 / Firmware 43.22.04 (Test 2)

**Target device and software:** LG OLED77M39LA (M3), webOS 26 (11.2.0), LG firmware **43.22.04 (2026-12-03)**. The TV displays this as the latest installed software on 31 December 2026.

Experimental Kodi 23 alpha build prepared for this configuration. It preserves the newer FEL decoder path and the M3 audio-routing and pause/resume changes. Test 2 fixes a reproduced long-pause timeout in the FEL feed path. It retains pending video during pause and preserves the original active-playback stall limits. The fix is covered by host policy tests; on-device validation is still required.

- Branch: `markus-webos26-test2`
- App ID: `org.markus.kodi.m3test26`
- Package: `org.markus.kodi.m3test26_22.90.715_arm.ipk`
- [webOS 26 build and downloads](https://github.com/mark551964/Kodi-M3-Markus/actions/workflows/webos.yml?query=branch%3Amarkus-webos26-test2): use **Kodi-M3-Test2-webOS26** after a successful run.
- [webOS 25 version (unchanged)](https://github.com/mark551964/Kodi-M3-Markus/tree/markus-webos25-test) remains separate.

See [README-M3-TEST.md](README-M3-TEST.md) for all changes, installation instructions and limitations. The source is based on the exact upstream `v11-webos25-poc` tag, which retains the webOS 26 decoder path. The earlier G4 webOS 26 observations are from upstream v10, not this M3 build. Use the SHA256SUMS from the newly built artifact, not the historical repository snapshot.

---

Original upstream v10 documentation follows for historical context and credits.

# Kodi webOS — Dolby Vision FEL + TrueHD Atmos over eARC

> **Unofficial proof of concept (POC). Not for daily use. Not an official Kodi release. No technical support or active maintenance.** Tested on one LG OLED G4; use at your own risk.

## Why this experiment?

Over the Christmas holidays, I spent some of my free time experimenting with Kodi on my LG OLED G4. I wanted to find out whether an unrooted LG television could, in principle, faithfully reproduce a clear UHD Blu-ray backup in MKV, including both the Dolby Vision Profile 7 Full Enhancement Layer (FEL) and the original lossless Dolby TrueHD Atmos soundtrack, without an external media player.

The tests are encouraging. They demonstrate that both processing paths can operate together on this TV, but they do **not** establish universally faithful or frame-perfect playback. In particular, the current proof of concept can temporarily omit the enhancement layer when the converter cannot safely use it.

**I did not write the code myself.** ChatGPT performed the experimental integration, modifications and debugging. My contribution was installing and testing builds on real hardware, reporting visual and audio results, collecting logs and providing test material. This is AI-generated integration work and has not been independently reviewed or audited.

## Credits — previous work made this experiment possible

- [Redgrave961](https://github.com/Redgrave961): original lossless eARC audio passthrough implementation, [Kodi PR #30556](https://github.com/xbmc/xbmc/pull/30556). The build uses the exact base commit [fcb9eae8e1cbda6327230b70a2942eafcaed74f5](https://github.com/Redgrave961/xbmc/commit/fcb9eae8e1cbda6327230b70a2942eafcaed74f5).
- [josippapez](https://github.com/josippapez): original Dolby Vision FEL/SHVC converter (`felshvc.c`, `felshvc.h`) in [dts_restore_plus](https://github.com/josippapez/dts_restore_plus/tree/HEAD/webos25/restore/src). The project adapts that converter and its GStreamer integration for the Kodi webOS path. See [FEL-SOURCES.md](FEL-SOURCES.md) for precise provenance, original source blob and changes.
- [mariotaku](https://github.com/mariotaku): [webOS Dev Manager](https://github.com/mariotaku/dev-manager-desktop) and [Kodi webOS Jailer Fix](https://github.com/mariotaku/kodi.addon.webos-jailer-fix), whose pinned add-on is included in the experimental package.
- The Kodi team, the openlgtv SDK contributors and the authors of [community Dolby Vision FEL test samples](https://kodi.wiki/view/Samples).

The original innovations are theirs. This POC is an attempt to combine and adapt existing community solutions.

## Testing environment

| Item | Tested configuration |
| --- | --- |
| Television | LG OLED G4 |
| OS | webOS 26 (internal version reported by Kodi: webOS TV 11.2.0) |
| Kernel | Linux ARM64 6.12.44-352 |
| App | Kodi FEL Test v10, package 22.90.711 (ARM 32-bit) |
| Base Kodi | 23.0-ALPHA1, source commit above |
| Audio | eARC-connected Atmos-capable soundbar |
| TV modifications | No root; LG Developer Mode |

The commercial TV firmware version was not recorded separately in the log. This is the only TV on which the combined POC was tested. The FEL route explicitly checks for internal webOS major version 11, a clear 3840 × 2160 HEVC Profile 7 stream with EL and compatible hvcC information. Other models, webOS versions and input layouts are unverified.

## Observed results

- Dolby Vision Profile 7 FEL from compatible single-track MKV: visual test evidence positive.
- All Layers FEL test: the woman appears at approximately 80 seconds.
- Power Rangers credits test: text appears white rather than faded grey.
- TrueHD 7.1 Atmos passthrough over eARC: soundbar indicated Atmos; Kodi log confirmed the TrueHD bitstream path.
- Dolby Vision FEL and TrueHD Atmos worked together on the G4.
- HDR10 playback also worked in testing.
- The v10 video fix resolved an initial freeze in one tested movie (Master and Commander). The log shows a missing EL reference at 3.837 s, FEL resumed at 4.171 s, and decoded video progressed past the former failure point.

These are observations from specific tests, not certification or proof of bit-exact video, audio output, every frame, every disc or entire-film stability.

## Installation and essential settings

1. Download the experimental v10 IPK from [Releases](https://github.com/Zaku-gif/Kodi-WebOS-FEL-eARC/releases) once the package is published. Verify it against [SHA256SUMS](SHA256SUMS).
2. Enable the official LG Developer Mode app on the TV and connect using webOS Dev Manager or the webOS CLI. Install the IPK. No root is required. Developer Mode must remain active.
3. Launch **Kodi FEL Test**. The app ID is `org.zakugif.kodi.felprobe`, separate from the official Kodi app, with its own profile. The package is based on alpha Kodi code.

### LG television

- Connect a Dolby TrueHD/Atmos-capable receiver or soundbar to the TV's HDMI port marked eARC/ARC.
- In Settings → Sound → Sound Out, select the HDMI (ARC) device.
- In Settings → Sound → Advanced Settings, enable **eARC Support**.
- Set **Digital Sound Output** to **Pass Through**, not PCM or Auto.
- Menu wording can vary with language and software version. These are the required audio-routing conditions; no service-menu tweaks or root are necessary.

### Kodi

- Set the settings level to Advanced or Expert if necessary.
- In Settings → System → Audio, enable **Allow passthrough**. Enable **TrueHD capable receiver** if exposed, with a compatible eARC device.
- In Settings → Player → Videos, make sure **Dolby Vision** is included in the allowed HDR formats. Keep the webOS **Starfish** decoder enabled.
- No separate FEL switch is required. The experimental path is selected automatically for supported P7 + EL streams. The internal pipeline signals Profile 8 while the SHVC stream carries the enhancement-layer processing; this is not ordinary P7-to-P8 EL removal. The normal P8 compatibility option is not a dedicated FEL switch.
- Start a compatible clear single-track UHD Blu-ray MKV from the beginning with its original TrueHD Atmos audio track selected. Confirm the TV's Dolby Vision mode and the soundbar/receiver's Atmos indication. These indications alone do not prove full FEL reconstruction; compare using the visual test samples.

Use only media you are entitled to play. No commercial movie files or test-video files are hosted here.

## Known limitations — please read

- The v10 converter can temporarily output the base layer with converted Dolby Vision metadata if an enhancement reference is missing, resuming FEL when possible.
- A brief automatic audio resynchronization can occur when TrueHD starts.
- Seeking, chapter navigation, audio track changes and long playback sessions are not exhaustively tested.
- Dual-track M2TS/BDMV/ISO playback is outside this FEL proof of concept. It is not a full Blu-ray player.
- Some files or unsupported devices may exhibit glitches, artifacts, freezes or fallback to another mode. Stop playback on corruption or hangs.
- The package contains an upstream webOS Jailer Fix add-on for USB access; its behavior on other models is unverified.
- This is not a production-ready fork, an official Kodi build, or a recommendation to replace normal Kodi.

## Source and build

The repository publishes the exact v10 integration source, patches, scripts and original GitHub Actions workflow used to produce the experimental package:

- [FEL-SOURCES.md](FEL-SOURCES.md) — provenance/history and technical notes.
- [BUILD.md](BUILD.md) — pinned source, original build workflow and reproduction notes.
- [licenses/](licenses/) — original license texts for Kodi, felshvc and the bundled Jailer Fix add-on.

No private test logs, movie files, network addresses or account credentials are included.

## A note on support

I am sharing this as a spare-time holiday experiment in the hope that experienced developers find the approach useful. I am not planning to maintain a Kodi fork, provide an ongoing support service or investigate individual configurations.

Please do not send me private support messages, logs or requests for fixes. I appreciate your understanding, and I hope that the work can contribute to the wider Kodi and webOS community.

Thank you to everyone who made this experiment possible!

