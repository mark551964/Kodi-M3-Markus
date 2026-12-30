#!/usr/bin/env python3
"""Apply M3 improvements AFTER the original v11 probe.py (pinned Kodi base)."""
from pathlib import Path
import shutil
import sys

repo = Path(sys.argv[1] if len(sys.argv) > 1 else "kodi")
video = repo / "xbmc/cores/VideoPlayer"
platform = repo / "xbmc/platform/linux"
cpp = video / "MediaPipelineWebOS.cpp"
h = video / "MediaPipelineWebOS.h"
fel = video / "FelProbe.inc"
pc = platform / "WebOSTVPlatformConfig.cpp"
ph = platform / "WebOSTVPlatformConfig.h"
# Stage edits in memory; no partially applied modifications on anchor failure.
edits = {}
def patch(path, anchor, replacement):
    src = edits.get(path, path.read_text())
    if src.count(anchor) != 1:
        raise RuntimeError(f"Unexpected source in {path}: {anchor[:100]!r}")
    edits[path] = src.replace(anchor, replacement)
def require(path, marker):
    if marker not in path.read_text():
        raise RuntimeError(f"Missing v11 anchor in {path}: {marker}")
require(cpp, "[FEL-DIAG] v11")
require(cpp, "[EARC-DIAG] v9")
require(fel, 'struct FelLive')

patch(ph, '#include <atomic>', '#include "cores/VideoPlayer/M3PlaybackPolicy.h"\n\n#include <atomic>')
patch(ph, '  static inline std::atomic<bool> m_eAC3Supported{false};', '''  static inline std::unique_ptr<HContext, HContextDeleter> m_requestContextLiveOutput{
      new HContext{}};
  static inline std::atomic<M3Playback::Route> m_liveRoute{M3Playback::Route::Unknown};
  static inline std::atomic<bool> m_liveRouteReported{false};
  static inline std::atomic<bool> m_eAC3Supported{false};''')
patch(ph, '  static bool SupportsEARCPassthrough();', '''  static bool SupportsEARCPassthrough();
  static bool IsNonEarcOutput() { return m_liveRoute.load() != M3Playback::Route::Earc; }''')
patch(pc, '  m_requestContextSoundOutput->pub = true;', '''  // ARC activation/EDID do not prove that eARC is the selected output.
  m_requestContextLiveOutput->pub = true;
  m_requestContextLiveOutput->multiple = true;
  m_requestContextLiveOutput->callback = [](LSHandle*, LSMessage* msg, void*) -> bool
  {
    CVariant parsed;
    const bool valid = CJSONVariantParser::Parse(HLunaServiceMessage(msg), parsed);
    if (valid && !parsed.isMember("soundOutput") &&
        !(parsed.isMember("returnValue") && !parsed["returnValue"].asBoolean()))
      return true; // Subscription acknowledgement or partial event.
    const auto route = valid && parsed.isMember("soundOutput") &&
                       (!parsed.isMember("returnValue") || parsed["returnValue"].asBoolean())
                           ? M3Playback::ParseRoute(parsed["soundOutput"].asString())
                           : M3Playback::Route::Unknown;
    const auto previous = m_liveRoute.exchange(route);
    if (!m_liveRouteReported.exchange(true) || previous != route)
      CLog::Log(LOGINFO, "[M3-AUDIO] output={} route={}",
                valid ? parsed["soundOutput"].asString() : std::string{},
                static_cast<int>(route));
    return true;
  };
  if (HLunaServiceCall("luna://com.webos.service.audio/getSoundOutput",
                       R"({"subscribe":true})", m_requestContextLiveOutput.get()))
    CLog::Log(LOGWARNING, "[M3-AUDIO] Output subscription failed; eARC bypass disabled");

  m_requestContextSoundOutput->pub = true;''')
patch(pc, '  return m_eARCActive && m_digitalPassThrough;', '''  return M3Playback::AllowEarc(m_liveRoute.load(), m_eARCActive.load(),
                               m_digitalPassThrough.load());''')

patch(h, '#include "DVDMessageQueue.h"', '#include "DVDMessageQueue.h"\n#include "M3PlaybackPolicy.h"')
patch(h, '  bool m_audioBypassable{true};', '''  M3Playback::RouteRestart m_routeRestart;
  std::atomic<bool> m_resumeRequested{false};
  M3Playback::ResumeWatch m_resumeWatch; // video worker (or gated reset) only''')
patch(h, '  void PollPlaybackPosition();', '  void PollPlaybackPosition();\n  void CheckFelResume();')

# Route changes use the existing player restart path, not an eARC sink configured
# for a different output. Same stream is normally reopened by Kodi.
patch(cpp, '  m_bypassActive.store(m_audioBypass != nullptr);', '''  m_routeRestart.Reset();
  m_bypassActive.store(m_audioBypass != nullptr);''')
patch(cpp, '''  if (!m_audioBypass)
  {
    if (!m_paused && !std::exchange(m_audioBypassable, UsesAudioBypass(m_audioHint)) &&
        m_audioBypassable)
      CServiceBroker::GetAppMessenger()->PostMsg(TMSG_MEDIA_RESTART);
    return;
  }''', '''  const bool ready = m_loaded && !m_audioClosed && !m_paused && !m_feedingPaused;
  const auto nowMs = std::chrono::duration_cast<std::chrono::milliseconds>(
      std::chrono::steady_clock::now().time_since_epoch()).count();
  const bool eligible = UsesAudioBypass(m_audioHint);
  if (m_routeRestart.Sample(bool(m_audioBypass), eligible, ready, nowMs))
  {
    CLog::Log(LOGINFO, "[M3-AUDIO] Restart at playback position: bypass={} eligible={}",
              bool(m_audioBypass), eligible);
    CServiceBroker::GetAppMessenger()->PostMsg(TMSG_MEDIA_RESTART);
  }
  if (!m_audioBypass || m_routeRestart.Pending())
    return;''')
patch(cpp, '    const bool passthrough = CAudioBypassWebOS::GetPassthroughType(m_audioHint).has_value();',
      '''    const bool passthrough = CAudioBypassWebOS::GetPassthroughType(m_audioHint).has_value() &&
        CServiceBroker::GetSettingsComponent()->GetSettings()->GetBool(
            CSettings::SETTING_AUDIOOUTPUT_PASSTHROUGH);''')

# For codecs unsupported by Starfish (e.g. TrueHD), Kodi already transcodes;
# downmix this software-decoded path to stereo on alternate/unknown routes.
# This is the existing AC3/EAC3 carrier into Starfish, NOT lossless BT audio.
patch(cpp, '                dstFormat.m_sampleRate = SelectTranscodingSampleRate(dstFormat.m_sampleRate);',
      '''                if (WebOSTVPlatformConfig::IsNonEarcOutput())
                  dstFormat.m_channelLayout = AE_CH_LAYOUT_2_0;
                dstFormat.m_sampleRate = SelectTranscodingSampleRate(dstFormat.m_sampleRate);''')
# Keep Starfish EAC3 metadata consistent with the transcoded stereo carrier.
patch(cpp, '      setAC3PlusInfo(audioHint, optInfo);',
      """      setAC3PlusInfo(audioHint, optInfo);
      if (WebOSTVPlatformConfig::IsNonEarcOutput())
      {
        optInfo["ac3PlusInfo"]["channels"] = 2;
        optInfo["ac3PlusInfo"]["frequency"] = SelectTranscodingSampleRate(audioHint.samplerate) / 1000.0;
      }""")
# Disable stereo upmix for the software downmix path.
patch(cpp, '                  settings->GetBool(CSettings::SETTING_AUDIOOUTPUT_STEREOUPMIX),',
      '''                  (m_audioBypass || !WebOSTVPlatformConfig::IsNonEarcOutput()) &&
                      settings->GetBool(CSettings::SETTING_AUDIOOUTPUT_STEREOUPMIX),''')

# Count actual decoder pads; use refcounted data owned by GStreamer callbacks.
patch(fel, '#include <atomic>', '#include <atomic>\n#include <memory>\n#include <cstdint>')
patch(fel, '  struct Counter { const char* side; unsigned buffers; };', '''  struct Progress
  {
    std::atomic<std::uint64_t> input{0}, output{0};
  };
  std::shared_ptr<Progress> progress = std::make_shared<Progress>();
  struct Counter
  {
    const char* side;
    unsigned buffers;
    std::shared_ptr<Progress> progress;
  };''')
patch(fel, '    const auto n = ++c->buffers;', '''    // Current probe invocation is a buffer; independent atomics avoid touching FelLive
    // from a streaming callback after a pipeline reload.
    if (c->side[0] == 's' && c->side[1] == 'r')
      ++c->progress->output;
    else
      ++c->progress->input;
    const auto n = ++c->buffers;''')
patch(fel, '  static void Added(GstBin*, GstBin*, GstElement* e, gpointer)', 
      '  static void Added(GstBin*, GstBin*, GstElement* e, gpointer data)')
patch(fel, 'new Counter{side, 0},', 'new Counter{side, 0, *static_cast<std::shared_ptr<Progress>*>(data)},')
patch(fel, '          g_signal_connect(pipeline, "deep-element-added", G_CALLBACK(FelLive::Added), nullptr);',
      '''          g_signal_connect_data(pipeline, "deep-element-added", G_CALLBACK(FelLive::Added),
                                new std::shared_ptr<Progress>(progress),
                                [](gpointer p, GClosure*) {
                                  delete static_cast<std::shared_ptr<Progress>*>(p);
                                }, static_cast<GConnectFlags>(0));''')

patch(cpp, '  m_paused = speed == DVD_PLAYSPEED_PAUSE;', '''  const bool wasPaused = m_paused.exchange(speed == DVD_PLAYSPEED_PAUSE);
  if (speed != DVD_PLAYSPEED_NORMAL)
    m_resumeRequested.store(false);''')
patch(cpp, """  RequestAudioDevice(true);

  if (speed == DVD_PLAYSPEED_NORMAL)
  {
    if (!m_mediaAPIs->Play())""", """  RequestAudioDevice(true);

  bool played = false;
  if (speed == DVD_PLAYSPEED_NORMAL)
  {
    played = m_mediaAPIs->Play();
    if (!played)""")
patch(cpp, '''  if (!m_mediaAPIs->SetPlayRate(output.c_str()))
    CLog::LogF(LOGERROR, "SetPlayRate failed");''', '''  if (!m_mediaAPIs->SetPlayRate(output.c_str()))
    CLog::LogF(LOGERROR, "SetPlayRate failed");
  else if (wasPaused && played && speed == DVD_PLAYSPEED_NORMAL)
    m_resumeRequested.store(true);''')
patch(cpp, 'void CMediaPipelineWebOS::ResetBuffers()\n{', '''void CMediaPipelineWebOS::ResetBuffers()
{
  m_resumeRequested.store(false);
  m_resumeWatch.Cancel();''')
patch(cpp, '    PollPlaybackPosition();', '    PollPlaybackPosition();\n    CheckFelResume();')
patch(cpp, 'void CMediaPipelineWebOS::PollPlaybackPosition()', '''// Observe actual decoder output as well as Kodi's clock. A stalled output with
// new decoder input after resume gets at most one ordinary accurate seek.
void CMediaPipelineWebOS::CheckFelResume()
{
  if (!m_loaded || m_videoClosed || m_paused || m_feedingPaused || !m_felLive ||
      !m_felLive->armed || m_felLive->failed || m_felLive->draining ||
      m_pendingStart || m_pendingSeekPosition.load() != NO_PTS ||
      m_messageQueueParent.GetPacketCount(CDVDMsg::PLAYER_SEEK) != 0 ||
      m_messageQueueParent.GetPacketCount(CDVDMsg::PLAYER_SEEK_CHAPTER) != 0)
  {
    m_resumeWatch.Cancel();
    // Pending startup/seek is not evidence of a freeze. Do not recover it.
    m_resumeRequested.store(false);
    return;
  }
  if (!m_resumeRequested.load() && !m_resumeWatch.Armed())
    return;
  const auto progress = m_felLive->progress;
  const M3Playback::Sample sample{
      std::chrono::duration_cast<std::chrono::milliseconds>(
          std::chrono::steady_clock::now().time_since_epoch()).count(),
      std::chrono::duration_cast<std::chrono::milliseconds>(m_pts.load()).count(),
      progress->input.load(), progress->output.load()};
  if (m_resumeRequested.exchange(false))
  {
    m_resumeWatch.Arm(sample);
    CLog::Log(LOGINFO, "[M3-RESUME] armed={} input={} output={} position_ms={}",
              m_resumeWatch.Armed(), sample.input, sample.output, sample.positionMs);
    return;
  }
  const auto result = m_resumeWatch.Check(sample);
  if (result == M3Playback::ResumeResult::Healthy)
    CLog::Log(LOGINFO, "[M3-RESUME] decoder output advancing");
  else if (result == M3Playback::ResumeResult::Inconclusive)
    CLog::Log(LOGINFO, "[M3-RESUME] no conclusive decoder stall; input={} output={} position_ms={}",
              sample.input, sample.output, sample.positionMs);
  else if (result == M3Playback::ResumeResult::Recover)
  {
    CDVDMsgPlayerSeek::CMode mode;
    mode.relative = true;
    mode.time = -m_resumeWatch.RewindMs(sample);
    mode.backward = true;
    mode.accurate = true;
    mode.sync = true;
    mode.trickplay = true;
    CLog::Log(LOGWARNING, "[M3-RESUME] decoder stalled; one recovery seek {}ms", mode.time);
    m_messageQueueParent.Put(std::make_shared<CDVDMsgPlayerSeek>(mode));
  }
}

void CMediaPipelineWebOS::PollPlaybackPosition()''')

# The original stage has appeared only on the exact pinned source.
for path, src in edits.items():
    path.write_text(src)
shutil.copyfile(Path(__file__).with_name("M3PlaybackPolicy.h"), video / "M3PlaybackPolicy.h")
print(f"M3 patch applied: {len(edits)} source files + policy header")
