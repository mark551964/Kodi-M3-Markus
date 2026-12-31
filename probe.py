from pathlib import Path
root = Path("kodi/xbmc/cores/VideoPlayer")
def patch(name, anchor, replacement):
    p = root / name
    src = p.read_text()
    assert src.count(anchor) == 1, (name,anchor)
    p.write_text(src.replace(anchor,replacement))
cpp = "MediaPipelineWebOS.cpp"
h = "MediaPipelineWebOS.h"
patch("CMakeLists.txt", "list(APPEND SOURCES AudioBypassWebOS.cpp", "list(APPEND SOURCES felshvc.c AudioBypassWebOS.cpp")
patch(h, "class CBitstreamConverter;", "struct FelLive;\nclass CBitstreamConverter;")
patch(h, "  CDVDStreamInfo m_videoHint;", "  std::unique_ptr<FelLive> m_felLive;\n  CDVDStreamInfo m_videoHint;")
patch(cpp, '#include "AudioBypassWebOS.h"', '#include "AudioBypassWebOS.h"\n#include "FelProbe.inc"')
patch(h, "  bool FeedVideoData(const std::shared_ptr<CDVDMsg>& msg);", """  bool FeedVideoData(const std::shared_ptr<CDVDMsg>& msg);
  bool SendFelUnits();""")
patch(cpp, "  SetupBitstreamConverter(videoHint);", """  m_felLive.reset();
  const bool felSample = (m_webOSVersion == 10 || m_webOSVersion == 11) && videoHint.codec == AV_CODEC_ID_HEVC &&
      videoHint.dovi.dv_profile == 7 && videoHint.dovi.el_present_flag && !videoHint.cryptoSession &&
      videoHint.width == 3840 && videoHint.height == 2160 && videoHint.extradata &&
      videoHint.extradata.GetSize() >= 23 && videoHint.extradata.GetSize() <= 1048576 &&
      videoHint.extradata.GetData() && videoHint.extradata.GetData()[0] == 1 &&
      (videoHint.extradata.GetData()[21] & 3) == 3;
  SetupBitstreamConverter(videoHint);
  if (felSample && videoHint.dovi.dv_profile == 8 && m_bitstream &&
      videoHint.hdrType == StreamHdrType::HDR_TYPE_DOLBYVISION)
  {
    m_felLive = std::make_unique<FelLive>(videoHint, m_webOSVersion);
    if (!m_felLive->ctx) m_felLive.reset();
  }
  CLog::Log(LOGINFO, "[FEL-DIAG] v11 pause-aware match={} enabled={} profile={}", felSample,
            bool(m_felLive), int(videoHint.dovi.dv_profile));""")
patch(cpp, "    if (m_videoHint.codec == hint.codec && m_videoHint.hdrType == hint.hdrType)", "    if (!m_felLive && m_videoHint.codec == hint.codec && m_videoHint.hdrType == hint.hdrType)")
patch(cpp, "  FlushVideoMessages();\\n  if (m_bitstream)".replace("\\n","\n"), """  FlushVideoMessages();
  if (m_felLive) m_felLive->Reset();
  if (m_bitstream)""")
patch(cpp, "  // we have an input buffer, fill it.\n  if (data && m_bitstream)", """  if (m_felLive && data && packet->iSize > 0)
  {
    auto& f = *m_felLive;
    if (f.failed) return true;
    if (packet->iStreamId != CONVERTED_STREAM_ID)
    {
      // Keep original packets until the converter and the TV path both accept FEL.
      if (!f.armed) f.startup.push_back(msg);
      ++f.packets;
      const auto rc = felshvc_push(f.ctx.get(), FELSHVC_BL, data, size, pts.count());
      if (rc != FELSHVC_OK || (!f.armed && ++f.probing > 32))
      {
        if (f.armed) { f.Fail(felshvc_reason(f.ctx.get())); return true; }
        CLog::Log(LOGWARNING, "[FEL-DIAG] v11 P8 fallback rc={} reason={}", int(rc), felshvc_reason(f.ctx.get()));
      }
      else if (!f.Pull())
        return true;
      else if (!f.armed)
      {
        if (f.pending.fel && m_pipeline)
          f.Scan(static_cast<GstElement*>(m_pipeline->pipeline), "pre-feed", true);
        if (!f.armed)
        {
          CLog::Log(LOGWARNING, "[FEL-DIAG] v11 no SHVC activation, P8 fallback");
        }
      }
      if (!f.armed)
      {
        // PutBack inserts at the head. Restore the first keyframe as well.
        for (auto it = f.startup.rbegin(); it != f.startup.rend(); ++it)
          m_messageQueueVideo.PutBack(*it);
        m_felLive.reset();
        return true;
      }
      f.startup.clear();
      packet->iStreamId = CONVERTED_STREAM_ID;
    }
    if (m_felLive) return SendFelUnits();
  }
  // we have an input buffer, fill it.
  if (data && m_bitstream)""")
patch(cpp, "        if (!m_mediaAPIs->pushEOS())", """        if (m_felLive && m_felLive->armed && !m_felLive->failed)
        {
          if (!m_felLive->draining)
          {
            m_felLive->draining = true;
            if (felshvc_drain(m_felLive->ctx.get()) != FELSHVC_OK)
              m_felLive->Fail("drain");
          }
          if (!SendFelUnits())
          {
            m_messageQueueVideo.PutBack(msg);
            std::this_thread::sleep_for(10ms);
            continue;
          }
        }
        if (!m_mediaAPIs->pushEOS())""")
start = "bool CMediaPipelineWebOS::FeedVideoData(const std::shared_ptr<CDVDMsg>& msg)"
src = (root/cpp).read_text()
init = src[src.index("  PreparePlaybackPosition(pts);",src.index(start)):src.index("  if (!CanFeedVideo())",src.index(start))]
send = src[src.index("  const auto feedPts =",src.index(start)):src.index("    m_videoStats.AddSampleBytes",src.index(start))]
patch(cpp, start, """bool CMediaPipelineWebOS::SendFelUnits()
{
  auto& f = *m_felLive;
  while (!f.failed && f.Pull())
  {
    auto& u = f.pending;
    if (!u.data || !u.size) { f.Fail("empty output"); return true; }
    auto* data = u.data;
    const size_t size = u.size;
    const auto pts = std::chrono::nanoseconds(u.pts < 0 ? 0 : u.pts);
""" + init + """
    if (!CanFeedVideo())
    {
      // A paused presentation clock is expected to stop. Retain the pending AU
      // and reset the retry budget until ordinary playback resumes.
      if (M3Playback::FelWaitExpired(f.waited, m_paused.load(), 1201))
      {
        f.Fail("clock timeout");
        return true;
      }
      return false;
    }
""" + send + """
      m_videoStats.AddSampleBytes(static_cast<int>(size));
      ++f.units;
      if (u.fel != f.lastEnhanced && f.transitions < 24)
      {
        ++f.transitions;
        CLog::Log(LOGINFO, "[FEL-DIAG] v11 unit={} fel={} pts={} reason={}",
                  f.units, u.fel, pts.count(), felshvc_reason(f.ctx.get()));
      }
      f.lastEnhanced = u.fel;
      if (u.fel) ++f.enhanced;
      f.bytes += size;
      f.waited = 0;
      std::free(u.data);
      u = {};
      if (f.units == 1 || f.units == 71 || f.units == 358 || f.units % 1500 == 0)
      {
        CLog::Log(LOGINFO, "[FEL-DIAG] v11 accepted={} flagged={} bytes={} pts={}",
                  f.units, f.enhanced, f.bytes, pts.count());
        if (m_pipeline) f.Scan(static_cast<GstElement*>(m_pipeline->pipeline), "active");
      }
      continue;
    }
    if (result.find("BufferFull") != std::string::npos &&
        !M3Playback::FelWaitExpired(f.waited, m_paused.load(), 1200))
      return false;
    f.Fail(result.c_str());
  }
  return true;
}

""" + start)

# webOS eARC review fixes for Redgrave961 fcb9eae.
# CanTempo runs outside the audio worker. Publish only a boolean, never the pointer.
patch(h, "  void SetSpeed(int speed);", """  void SetSpeed(int speed);
  bool HasAudioBypass() const { return m_bypassActive.load(); }""")
patch(h, "  bool m_audioBypassable{true};", """  std::atomic<bool> m_bypassActive{false};
  bool m_audioBypassable{true};""")
patch("VideoPlayerWebOS.cpp", "  return m_mediaPipelineWebOS || CVideoPlayer::CanTempo();",
      """  if (m_mediaPipelineWebOS)
    return !m_mediaPipelineWebOS->HasAudioBypass();
  return CVideoPlayer::CanTempo();""")
patch(cpp, "\n}\n\nvoid CMediaPipelineWebOS::UpdateAudioBypass()", """
  m_bypassActive.store(m_audioBypass != nullptr);
  CLog::Log(LOGINFO, "[EARC-DIAG] v9 codec={} profile={} bypass={} bitstream={} decoder={}",
            static_cast<int>(audioHint.codec), audioHint.profile, m_audioBypass != nullptr,
            m_audioBypass && m_audioBypass->IsBitstream(),
            m_audioBypass ? m_audioBypass->GetName() : std::string("Starfish"));
}

void CMediaPipelineWebOS::UpdateAudioBypass()""")
patch(cpp, "  m_audioBypass = nullptr;\n\n  if (!m_mediaAPIs->Unload())",
      "  m_audioBypass = nullptr;\n  m_bypassActive.store(false);\n\n  if (!m_mediaAPIs->Unload())")

# Respect the global switch in eligibility checks as well as opening the stream.
patch(cpp, "  return CAudioBypassWebOS::GetPassthroughType(hint) || CAudioBypassWebOS::GetPCMFormat(hint);",
      """  return (CAudioBypassWebOS::GetPassthroughType(hint) &&
          CServiceBroker::GetSettingsComponent()->GetSettings()->GetBool(
              CSettings::SETTING_AUDIOOUTPUT_PASSTHROUGH)) ||
         CAudioBypassWebOS::GetPCMFormat(hint);""")

# Publish new hints while the worker is gated, or after it has joined on reload.
patch(cpp, "  m_audioHint = audioHint;\n  m_hasAudio = true;", "  m_hasAudio = true;")
for cond in ("bypassed && m_pipeline", "m_webOSVersion >= 6 && !bypassed && !UsesAudioBypass(audioHint)"):
    gate = "    if (" + cond + ")\n    {\n      const CWorkerGate::Lock audioLock(m_audioGate);"
    patch(cpp, gate, gate + "\n      m_audioHint = audioHint;")
patch(cpp, "  if (m_audioHint.codec && m_videoHint.codec)",
      "  m_audioHint = audioHint;\n  if (m_audioHint.codec && m_videoHint.codec)")

# Give the passthrough parser the known MA profile before its first XLL sync.
patch("AudioBypassWebOS.cpp", "      return CAEStreamInfo::STREAM_TYPE_DTSHD;", """    {
      if (hint.profile == AV_PROFILE_DTS_HD_MA || hint.profile == AV_PROFILE_DTS_HD_MA_X ||
          hint.profile == AV_PROFILE_DTS_HD_MA_X_IMAX)
        return CAEStreamInfo::STREAM_TYPE_DTSHD_MA;
      return CAEStreamInfo::STREAM_TYPE_DTSHD;
    }""")

# v8: only the audio worker may retry. The sink callback publishes progress atomically.
ac = "AudioBypassWebOS.cpp"
ah = "AudioBypassWebOS.h"
patch(ah, "#include <cstdint>", "#include <atomic>\n#include <chrono>\n#include <cstdint>")
patch(ah, "  unsigned int m_buffers{0};", """  std::atomic<unsigned int> m_buffers{0};
  void CheckTrueHDStartup();
  std::optional<std::chrono::steady_clock::time_point> m_fullSince;
  std::optional<std::chrono::steady_clock::time_point> m_nextCheck;
  unsigned int m_lastCount{0};
  unsigned int m_reports{0};
  bool m_retried{false};
  bool m_progressed{false};
  bool m_flowWarned{false};""")
patch(ac, "  Sync();\n  if (m_pipeline && started", """  Sync();
  CheckTrueHDStartup();
  if (m_pipeline && started""")
patch(ac, "  m_playing = playing;", """  m_playing = playing;
  if (!playing)
    m_fullSince.reset();""")
patch(ac, "  m_nextPts = 0.0;", """  m_nextPts = 0.0;
  m_fullSince.reset();
  m_nextCheck.reset();""")
patch(ac, "  m_buffers = 0;", """  m_buffers = 0;
  m_fullSince.reset();
  m_nextCheck.reset();
  m_lastCount = m_reports = 0;
  m_flowWarned = false;
  CLog::Log(LOGINFO, "[EARC-DIAG] v9 create rate={} channels={} retry={}", rate, channels, m_retried);""")
patch(ac, '  g_signal_emit_by_name(m_source, "push-buffer", buffer, &ret);', """
  g_signal_emit_by_name(m_source, "push-buffer", buffer, &ret);
  if (ret != GST_FLOW_OK && !m_flowWarned)
  {
    m_flowWarned = true;
    CLog::Log(LOGWARNING, "[EARC-DIAG] v9 push-buffer flow={}", static_cast<int>(ret));
  }""")
patch(ac, "    if (converter)\n      ConfigureConverter", """    CLog::Log(LOGINFO, "[EARC-DIAG] v9 first sink buffer converter={} rate={} channels={}",
              converter, m_rate, m_channels);
    if (converter)
      ConfigureConverter""")
patch(ac, "void CAudioBypassWebOS::Sync()", """// Called under m_mutex. Never switch track, force a mixer mode or reset the video clock.
// Keep the parser and MAT packer intact. Only rebuild a stalled output once per stream.
void CAudioBypassWebOS::CheckTrueHDStartup()
{
  if (m_progressed || !m_parser || m_format.m_streamInfo.m_type != CAEStreamInfo::STREAM_TYPE_TRUEHD)
    return;
  const auto now = std::chrono::steady_clock::now();
  if (m_nextCheck && now < *m_nextCheck)
    return;
  m_nextCheck = now + 100ms;
  const auto count = m_buffers.load();
  if (count >= 3)
  {
    m_progressed = true;
    CLog::Log(LOGINFO, "[EARC-DIAG] v9 sink advancing buffers={} retry={} mixed={}",
              count, m_retried, IsMixed());
    return;
  }
  guint64 level = 0;
  if (m_source)
    g_object_get(m_source, "current-level-bytes", &level, nullptr);
  const auto limit = static_cast<guint64>(m_rate) * m_channels;
  const int video = m_starfish ? static_cast<int>(GST_STATE(m_starfish)) : -1;
  const int audio = m_pipeline ? static_cast<int>(GST_STATE(m_pipeline)) : -1;
  const bool eligible = m_pipeline && m_source && m_starfish && m_playing &&
                        video == GST_STATE_PLAYING && limit > 0 && level >= limit &&
                        count <= 1 && gst_element_get_base_time(m_starfish) != m_staleBaseTime;
  if (!eligible || count != m_lastCount)
    m_fullSince.reset();
  m_lastCount = count;
  if (eligible && !m_fullSince)
    m_fullSince = now;
  const bool retry = !m_retried && m_fullSince && now - *m_fullSince >= 1250ms;
  if (retry || m_reports == 0 || m_reports == 3 || m_reports == 10 ||
      m_reports == 20 || m_reports == 40 || m_reports == 80)
  {
    const auto out = OutputType(m_controlFd, SNDRV_CTL_IOCTL_ELEM_READ);
    CLog::Log(LOGINFO, "[EARC-DIAG] v9 startup video={} audio={} playing={} buffers={} queued={}/{} codec={} mix={} retry={}",
              video, audio, m_playing, count, level, limit, out ? (*out)[1] : -1L,
              out ? (*out)[4] : -1L, m_retried);
  }
  ++m_reports;
  if (!retry || m_buffers.load() != count)
    return;
  m_retried = true;
  const unsigned int rate = m_rate;
  const unsigned int channels = m_channels;
  CLog::Log(LOGWARNING, "[EARC-DIAG] v9 TrueHD startup stalled, rebuilding audio output once");
  if (!CreatePipeline(rate, channels))
    CLog::Log(LOGERROR, "[EARC-DIAG] v9 unable to recreate TrueHD output");
}

void CAudioBypassWebOS::Sync()""")

# v9: recover before the first MAT output, using the player's normal seek queue.
patch(cpp, '#include "DVDOverlayContainer.h"', '#include "DVDOverlayContainer.h"\n#include "DVDMessage.h"')
patch(ah, "  void Flush();", """  void Flush();
  bool RequestStartupResync(std::chrono::nanoseconds position);""")
patch(ah, "  std::unique_ptr<CDVDAudioCodecPassthrough> m_parser;", """  CProcessInfo* m_parserInfo{nullptr};
  std::unique_ptr<CDVDAudioCodecPassthrough> m_parser;""")
patch(ah, "  bool m_flowWarned{false};", """  bool m_flowWarned{false};
  unsigned int m_inputs{0};
  unsigned int m_framesReady{0};
  bool m_resyncUsed{false};
  bool m_refreshPending{false};
  std::optional<std::chrono::steady_clock::time_point> m_waitingForMAT;""")
patch(ac, "  m_atmos = profile ==", "  m_parserInfo = &processInfo;\n  m_atmos = profile ==")
patch(ac, "  if (!playing)\n    m_fullSince.reset();", """  if (!playing)
  {
    m_fullSince.reset();
    m_waitingForMAT.reset();
  }""")
patch(ac, "  if (m_parser)\n    m_parser->Reset();", """  m_waitingForMAT.reset();
  m_inputs = m_framesReady = 0;
  if (m_refreshPending && !m_pipeline && m_parser && m_parserInfo &&
      m_format.m_streamInfo.m_type == CAEStreamInfo::STREAM_TYPE_TRUEHD)
  {
    auto fresh = std::make_unique<CDVDAudioCodecPassthrough>(*m_parserInfo, m_format.m_streamInfo.m_type);
    CDVDStreamInfo hints;
    CDVDCodecOptions options;
    if (fresh->Open(hints, options))
    {
      m_parser = std::move(fresh);
      CLog::Log(LOGINFO, "[EARC-DIAG] v9 fresh TrueHD parser on resync");
    }
    else
      m_parser->Reset();
  }
  else if (m_parser)
    m_parser->Reset();
  m_refreshPending = false;
  m_reports = 0;""")
patch(ac, "  DVDAudioFrame frame;", """  if (!m_pipeline && m_format.m_streamInfo.m_type == CAEStreamInfo::STREAM_TYPE_TRUEHD)
  {
    ++m_inputs;
    if (m_inputs == 1 || m_inputs == 24 || m_inputs == 120 || m_inputs == 1200)
      CLog::Log(LOGINFO, "[EARC-DIAG] v9 input={} bytes={} pts={} frames={}",
                m_inputs, packet.iSize, packet.pts, m_framesReady);
  }
  DVDAudioFrame frame;""")
patch(ac, "    const unsigned int size = m_packer.GetSize();", """    const unsigned int size = m_packer.GetSize();
    if (!m_pipeline && m_format.m_streamInfo.m_type == CAEStreamInfo::STREAM_TYPE_TRUEHD &&
        ++m_framesReady == 1)
      CLog::Log(LOGINFO, "[EARC-DIAG] v9 first parser frame inputs={} packed={} pts={}",
                m_inputs, size, pts);""")
patch(ac, "void CAudioBypassWebOS::Sync()", """bool CAudioBypassWebOS::RequestStartupResync(std::chrono::nanoseconds position)
{
  std::unique_lock lock(m_mutex);
  if (m_resyncUsed || m_pipeline || !m_parser || !m_playing || !m_starfish ||
      m_format.m_streamInfo.m_type != CAEStreamInfo::STREAM_TYPE_TRUEHD ||
      m_inputs == 0 || position < 250ms || position > 10s ||
      GST_STATE(m_starfish) != GST_STATE_PLAYING)
  {
    m_waitingForMAT.reset();
    return false;
  }
  const auto now = std::chrono::steady_clock::now();
  if (!m_waitingForMAT)
    m_waitingForMAT = now;
  if (now - *m_waitingForMAT < 1500ms)
    return false;
  m_resyncUsed = m_refreshPending = true;
  CLog::Log(LOGWARNING, "[EARC-DIAG] v9 TrueHD resync requested pos_ns={} inputs={} frames={}",
            position.count(), m_inputs, m_framesReady);
  return true;
}

void CAudioBypassWebOS::Sync()""")
patch(cpp, "  m_audioBypass->Update(started);", """  m_audioBypass->Update(started);
  if (started && !m_feedingPaused && !m_audioClosed && !m_paused &&
      m_audioHint.codec == AV_CODEC_ID_TRUEHD &&
      m_audioBypass->RequestStartupResync(m_pts.load()) &&
      m_messageQueueParent.GetPacketCount(CDVDMsg::PLAYER_SEEK) == 0 &&
      m_messageQueueParent.GetPacketCount(CDVDMsg::PLAYER_SEEK_CHAPTER) == 0)
  {
    CDVDMsgPlayerSeek::CMode mode;
    mode.relative = true;
    mode.backward = true;
    mode.accurate = true;
    mode.trickplay = true;
    mode.sync = true;
    m_messageQueueParent.Put(std::make_shared<CDVDMsgPlayerSeek>(mode));
  }""")
