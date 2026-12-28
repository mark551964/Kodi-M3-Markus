// Experimental webOS 25/26 SHVC playback. Only arm before first input.
#include "utils/log.h"
#include <gst/gst.h>
#include <string>
#include <fstream>

namespace
{
std::string FelReadString(GstElement* element, const GParamSpec* spec)
{
  if (!spec || G_PARAM_SPEC_VALUE_TYPE(spec) != G_TYPE_STRING ||
      !(spec->flags & G_PARAM_READABLE))
    return "<unreadable>";
  // Keep ownership inside GObject so no direct libglib link is required.
  GValue value{};
  g_value_init(&value, G_TYPE_STRING);
  g_object_get_property(G_OBJECT(element), spec->name, &value);
  const gchar* contents = g_value_get_string(&value);
  std::string result = contents ? contents : "<null>";
  g_value_unset(&value);
  return result;
}
}
#include <vector>
#include <algorithm>
#include <atomic>
#include <cstdlib>
extern "C" {
#include "felshvc.h"
}

// Decoder selection adapted from josippapez/dts_restore_plus gstdovifel.c.
// Some webOS 25 devices already use the newer video decoder.
static bool FelNewDecoder(int os)
{
  if (os == 11)
    return true;
  static const bool detected = []() -> bool {
    constexpr char marker[] = "vx_codec";
    for (const char* path : {"/lib/firmware/vdec.bin", "/usr/lib/firmware/vdec.bin"})
    {
      std::ifstream input(path, std::ios::binary);
      if (!input) continue;
      char data[16384 + sizeof(marker)];
      size_t keep = 0;
      bool readAny = false;
      while (input)
      {
        input.read(data + keep, 16384);
        const auto count = input.gcount();
        if (count <= 0) break;
        readAny = true;
        const size_t total = keep + static_cast<size_t>(count);
        if (std::search(data, data + total, marker, marker + sizeof(marker) - 1) != data + total)
          return true;
        keep = std::min(total, sizeof(marker) - 2);
        std::copy(data + total - keep, data + total, data);
      }
      if (readAny && input.eof() && !input.bad()) return false;
    }
    guint major{}, minor{}, micro{}, nano{};
    gst_version(&major, &minor, &micro, &nano);
    CLog::Log(LOGINFO, "[FEL-DIAG] v11 decoder fallback GStreamer {}.{}.{}", major, minor, micro);
    return major > 1 || (major == 1 && (minor > 24 || (minor == 24 && micro > 0)));
  }();
  return detected;
}

struct FelLive
{
  std::unique_ptr<FelShvc, decltype(&felshvc_free)> ctx{nullptr, felshvc_free};
  std::vector<std::shared_ptr<CDVDMsg>> startup;
  unsigned packets{}, units{}, enhanced{};
  size_t bytes{};

  static bool Describe(GstElement* e, const char* stage)
  {
    auto* klass = G_OBJECT_GET_CLASS(e);
    auto* sh = g_object_class_find_property(klass, "shvc-layer");
    auto* dv = g_object_class_find_property(klass, "dolby-vision-layer");
    GstState current = GST_STATE_NULL, pending = GST_STATE_VOID_PENDING;
    gst_element_get_state(e, &current, &pending, 0);
    CLog::Log(LOGINFO, "[FEL-DIAG] v11 {} type={} state={} pending={} SHVC={} writable={} DV={}",
              stage, G_OBJECT_TYPE_NAME(e), int(current), int(pending),
              sh ? FelReadString(e, sh) : "-", bool(sh && (sh->flags & G_PARAM_WRITABLE)),
              dv ? FelReadString(e, dv) : "-");
    return sh != nullptr;
  }

  struct Counter { const char* side; unsigned buffers; };
  static GstPadProbeReturn Count(GstPad*, GstPadProbeInfo* info, gpointer data)
  {
    auto* c = static_cast<Counter*>(data);
    const auto n = ++c->buffers;
    if (n <= 8 || n == 24 || n == 120 || n % 1000 == 0)
    {
      auto* b = GST_PAD_PROBE_INFO_BUFFER(info);
      if (b)
        CLog::Log(LOGINFO, "[FEL-DIAG] v11 LX {} buffers={} size={} pts={}",
                  c->side, n, gst_buffer_get_size(b), GST_BUFFER_PTS(b));
    }
    return GST_PAD_PROBE_OK;
  }
  static void Added(GstBin*, GstBin*, GstElement* e, gpointer)
  {
    if (std::string(G_OBJECT_TYPE_NAME(e)) != "GstLXVideoDec") return;
    auto* sh = g_object_class_find_property(G_OBJECT_GET_CLASS(e), "shvc-layer");
    const auto state = GST_STATE(e);
    for (const char* side : {"sink", "src"})
    {
      auto* pad = gst_element_get_static_pad(e, side);
      if (!pad) continue;
      gst_pad_add_probe(pad, GST_PAD_PROBE_TYPE_BUFFER, Count, new Counter{side, 0},
                        [](gpointer p) { delete static_cast<Counter*>(p); });
      gst_object_unref(pad);
    }
    if (state <= GST_STATE_READY && sh && (sh->flags & G_PARAM_WRITABLE) &&
        G_PARAM_SPEC_VALUE_TYPE(sh) == G_TYPE_STRING && FelReadString(e, sh) != "el")
      g_object_set(G_OBJECT(e), "shvc-layer", "el", nullptr);
    CLog::Log(LOGINFO, "[FEL-DIAG] v11 added LX state={} SHVC={}", int(state), FelReadString(e, sh));
  }

  // Before the first AU, keep the parser in the bin but forward its input
  // directly through its source pad. Its chain function cannot split SHVC AUs.
  // The probe owns its data and the src pad reference for the pad's lifetime.
  struct Relay
  {
    GstPad* src;
    unsigned buffers{};
    std::atomic<bool> primed{false};
    ~Relay() { gst_object_unref(src); }

    bool Forward(GstEvent* event)
    {
      const auto type = GST_EVENT_TYPE(event);
      if (type == GST_EVENT_CAPS)
      {
        GstCaps* caps = nullptr;
        gst_event_parse_caps(event, &caps);
        if (!caps || !gst_caps_is_fixed(caps) ||
            !gst_structure_has_name(gst_caps_get_structure(caps, 0), "video/x-h265"))
        {
          gst_event_unref(event);
          CLog::Log(LOGERROR, "[FEL-DIAG] v11 relay invalid HEVC caps");
          return false;
        }
        auto* copy = gst_caps_copy(caps);
        auto* str = gst_caps_get_structure(copy, 0);
        const auto* fmt = gst_structure_get_string(str, "stream-format");
        const auto* alignment = gst_structure_get_string(str, "alignment");
        CLog::Log(LOGINFO, "[FEL-DIAG] v11 relay caps input={}/{} output=byte-stream/au P8",
                  fmt ? fmt : "-", alignment ? alignment : "-");
        gst_structure_remove_field(str, "codec_data");
        gst_structure_set(str, "stream-format", G_TYPE_STRING, "byte-stream",
                          "alignment", G_TYPE_STRING, "au",
                          "parsed", G_TYPE_BOOLEAN, TRUE,
                          "width", G_TYPE_INT, 3840, "height", G_TYPE_INT, 2160,
                          "dolby-vision", G_TYPE_BOOLEAN, TRUE,
                          "dolby-vision-profile", G_TYPE_INT, 8, nullptr);
        auto* out = gst_event_new_caps(copy);
        gst_event_set_seqnum(out, gst_event_get_seqnum(event));
        gst_caps_unref(copy);
        gst_event_unref(event);
        event = out;
      }
      const bool ok = gst_pad_push_event(src, event);
      if (type == GST_EVENT_CAPS || type == GST_EVENT_SEGMENT ||
          type == GST_EVENT_STREAM_START || type == GST_EVENT_EOS)
        CLog::Log(LOGINFO, "[FEL-DIAG] v11 relay event={} accepted={}",
                  gst_event_type_get_name(type), ok);
      return ok;
    }

    bool Prime(GstPad* sink)
    {
      if (primed) return true;
      // The appsrc may already have emitted sticky events before installation.
      // Replay anything missing on the parser's src, in canonical order.
      for (auto type : {GST_EVENT_STREAM_START, GST_EVENT_CAPS, GST_EVENT_SEGMENT})
      {
        auto* existing = gst_pad_get_sticky_event(src, type, 0);
        auto* original = gst_pad_get_sticky_event(sink, type, 0);
        const bool available = existing || original;
        // Always normalize CAPS one time, even if the original parser already sent caps.
        if (type == GST_EVENT_CAPS && (original || existing))
        {
          auto* caps = original ? original : gst_event_ref(existing);
          original = nullptr;
          if (!Forward(caps))
          {
            if (existing) gst_event_unref(existing);
            return false;
          }
        }
        else if (!existing && original)
        {
          auto* event = original;
          original = nullptr;
          if (!Forward(event)) return false;
        }
        if (original) gst_event_unref(original);
        if (existing) gst_event_unref(existing);
        if (!available)
        {
          CLog::Log(LOGERROR, "[FEL-DIAG] v11 relay missing sticky event {}",
                    gst_event_type_get_name(type));
          return false;
        }
      }
      primed = true;
      return true;
    }

    static GstPadProbeReturn Transfer(GstPad* pad, GstPadProbeInfo* info, gpointer data)
    {
      auto& self = *static_cast<Relay*>(data);
      const auto type = GST_PAD_PROBE_INFO_TYPE(info);
      if (type & (GST_PAD_PROBE_TYPE_EVENT_DOWNSTREAM | GST_PAD_PROBE_TYPE_EVENT_FLUSH))
      {
        auto* event = GST_PAD_PROBE_INFO_EVENT(info);
        if (!event) return GST_PAD_PROBE_OK;
        const auto eventType = GST_EVENT_TYPE(event);
        if (eventType == GST_EVENT_STREAM_START || eventType == GST_EVENT_FLUSH_STOP)
          self.primed = false;
        // A dropped event will not be recorded by the normal sink event handler.
        // Store sticky events ourselves, for later queries and ordered replay.
        if (GST_EVENT_IS_STICKY(event))
          gst_pad_store_sticky_event(pad, event);
        // The extra ref is consumed by Forward. DROP releases the original event.
        self.Forward(gst_event_ref(event));
        return GST_PAD_PROBE_DROP;
      }
      if (type & GST_PAD_PROBE_TYPE_BUFFER_LIST)
      {
        auto* list = GST_PAD_PROBE_INFO_BUFFER_LIST(info);
        if (!list) return GST_PAD_PROBE_OK;
        auto flow = GST_FLOW_NOT_NEGOTIATED;
        if (self.Prime(pad))
        {
          self.buffers += gst_buffer_list_length(list);
          flow = gst_pad_push_list(self.src, gst_buffer_list_ref(list));
        }
        gst_buffer_list_unref(list);
        GST_PAD_PROBE_INFO_DATA(info) = nullptr;
        GST_PAD_PROBE_INFO_FLOW_RETURN(info) = flow;
        return GST_PAD_PROBE_HANDLED;
      }
      if (!(type & GST_PAD_PROBE_TYPE_BUFFER)) return GST_PAD_PROBE_OK;
      auto* buffer = GST_PAD_PROBE_INFO_BUFFER(info);
      if (!buffer) return GST_PAD_PROBE_OK;
      GstFlowReturn flow = GST_FLOW_NOT_NEGOTIATED;
      if (self.Prime(pad))
      {
        const auto n = ++self.buffers;
        if (n <= 8 || n == 24 || n == 120 || n % 1000 == 0)
          CLog::Log(LOGINFO, "[FEL-DIAG] v11 relay AU={} size={} pts={}",
                    n, gst_buffer_get_size(buffer), GST_BUFFER_PTS(buffer));
        // Push the original AU through the parser output, with original metadata.
        flow = gst_pad_push(self.src, gst_buffer_ref(buffer));
      }
      if (flow != GST_FLOW_OK && flow != GST_FLOW_FLUSHING)
        CLog::Log(LOGERROR, "[FEL-DIAG] v11 relay flow={}", int(flow));
      gst_buffer_unref(buffer);
      GST_PAD_PROBE_INFO_DATA(info) = nullptr;
      GST_PAD_PROBE_INFO_FLOW_RETURN(info) = flow;
      return GST_PAD_PROBE_HANDLED;
    }

    static bool Install(GstElement* parser, GstElement* bin, gulong& id, GstPad*& sink)
    {
      sink = gst_element_get_static_pad(parser, "sink");
      auto* src = gst_element_get_static_pad(parser, "src");
      auto* peer = src ? gst_pad_get_peer(src) : nullptr;
      auto* next = peer ? gst_pad_get_parent_element(peer) : nullptr;
      const bool direct = next == bin;
      if (next) gst_object_unref(next);
      if (peer) gst_object_unref(peer);
      if (!sink || !src || !direct || !gst_pad_is_linked(sink))
      {
        if (src) gst_object_unref(src);
        if (sink) gst_object_unref(sink);
        sink = nullptr;
        CLog::Log(LOGWARNING, "[FEL-DIAG] v11 relay parser topology mismatch");
        return false;
      }
      auto* relay = new Relay{src};
      id = gst_pad_add_probe(sink, static_cast<GstPadProbeType>(
                           GST_PAD_PROBE_TYPE_BUFFER | GST_PAD_PROBE_TYPE_BUFFER_LIST | GST_PAD_PROBE_TYPE_EVENT_DOWNSTREAM |
                           GST_PAD_PROBE_TYPE_EVENT_FLUSH),
                           Transfer, relay, [](gpointer p) { delete static_cast<Relay*>(p); });
      CLog::Log(LOGINFO, "[FEL-DIAG] v11 relay installed={}", id != 0);
      if (!id)
      {
        gst_object_unref(sink);
        sink = nullptr;
      }
      return id != 0;
    }
  };

  void Scan(GstElement* pipeline, const char* stage, bool arm = false)
  {
    if (!pipeline || !GST_IS_BIN(pipeline))
    {
      CLog::Log(LOGINFO, "[FEL-DIAG] v11 {} no pipeline bin", stage);
      return;
    }
    auto* it = gst_bin_iterate_recurse(GST_BIN(pipeline));
    if (!it) return;
    GstElement* bin = nullptr;
    GstElement* parser = nullptr;
    GValue item{};
    unsigned count = 0, found = 0, retries = 0;
    GstIteratorResult result = GST_ITERATOR_ERROR;
    while (count < 96)
    {
      result = gst_iterator_next(it, &item);
      if (result == GST_ITERATOR_RESYNC && ++retries <= 2)
      {
        gst_iterator_resync(it);
        continue;
      }
      if (result != GST_ITERATOR_OK) break;
      auto* e = static_cast<GstElement*>(g_value_get_object(&item));
      if (arm && e && !parser && std::string(G_OBJECT_TYPE_NAME(e)) == "GstH265Parse")
        parser = GST_ELEMENT(gst_object_ref(e));
      if (e && Describe(e, stage))
      {
        ++found;
        if (arm && !bin && std::string(G_OBJECT_TYPE_NAME(e)) == "GstDVBin")
          bin = GST_ELEMENT(gst_object_ref(e));
      }
      ++count;
      g_value_reset(&item);
    }
    if (G_VALUE_TYPE(&item)) g_value_unset(&item);
    gst_iterator_free(it);
    if (bin)
    {
      auto* spec = g_object_class_find_property(G_OBJECT_GET_CLASS(bin), "shvc-layer");
      gulong relayId = 0;
      GstPad* relaySink = nullptr;
      if (parser && found == 1 && result == GST_ITERATOR_DONE && spec &&
          G_PARAM_SPEC_VALUE_TYPE(spec) == G_TYPE_STRING && (spec->flags & G_PARAM_WRITABLE) &&
          FelReadString(bin, spec) == "none" &&
          Relay::Install(parser, bin, relayId, relaySink))
      {
        g_object_set(G_OBJECT(bin), "shvc-layer", "el", nullptr);
        armed = FelReadString(bin, spec) == "el";
        if (!armed)
          gst_pad_remove_probe(relaySink, relayId);
        gst_object_unref(relaySink);
        if (armed)
          g_signal_connect(pipeline, "deep-element-added", G_CALLBACK(FelLive::Added), nullptr);
        CLog::Log(LOGINFO, "[FEL-DIAG] v11 DVBin armed={}", armed);
      }
      gst_object_unref(bin);
    }
    if (parser) gst_object_unref(parser);
    CLog::Log(LOGINFO, "[FEL-DIAG] v11 {} elements={} SHVC candidates={} resync={} complete={}",
              stage, count, found, retries, result == GST_ITERATOR_DONE);
  }

  bool Headers(const uint8_t* d, size_t n, unsigned width)
  {
    if (!n) return true;
    if (!width) return felshvc_push(ctx.get(), FELSHVC_BL, d, n, -1) == FELSHVC_OK;
    size_t off = 23;
    std::vector<uint8_t> v;
    for (unsigned a = 0; a < d[22]; ++a)
    {
      if (n - off < 3) return false;
      unsigned count = unsigned(d[off+1])*256 + d[off+2];
      off += 3;
      while (count--)
      {
        if (n - off < 2) return false;
        unsigned len = unsigned(d[off])*256 + d[off+1];
        off += 2;
        if (len < 2 || len > n-off || (width == 1 && len > 255)) return false;
        for (unsigned k = width; k; --k)
          v.push_back(static_cast<uint8_t>(len >> (8*(k-1))));
        v.insert(v.end(), d+off, d+off+len);
        off += len;
      }
    }
    return v.empty() || felshvc_push(ctx.get(), FELSHVC_BL, v.data(), v.size(), -1) == FELSHVC_OK;
  }

  explicit FelLive(CDVDStreamInfo& hint, int os)
  {
    const auto* d = hint.extradata.GetData();
    const size_t n = hint.extradata.GetSize();
    if (n > 1048576 || (n && !d)) return;
    width = n >= 23 && d[0] == 1 ? 1u+(d[21]&3u) : 0u;
    if (width != 4) return;
    extra.assign(d, d+n);
    ctx.reset(felshvc_new(width));
    if (ctx)
    {
      felshvc_set_buffers(ctx.get(), 10);
      const bool modern = FelNewDecoder(os);
      CLog::Log(LOGINFO, "[FEL-DIAG] v11 webOS={} newDecoder={}", os, modern);
      felshvc_set_webos26(ctx.get(), modern);
      if (hint.fpsrate > 0 && hint.fpsscale > 0)
        felshvc_set_rate(ctx.get(), hint.fpsrate, hint.fpsscale);
      if (!Headers(d, n, width))
      {
        CLog::Log(LOGINFO, "[FEL-DIAG] v11 rejected headers {}", felshvc_reason(ctx.get()));
        ctx.reset();
      }
    }
    CLog::Log(LOGINFO, "[FEL-DIAG] v11 P7+EL prepared={} width={} extra={}",
              bool(ctx), width, n);
  }

  unsigned transitions{};
  bool lastEnhanced{true};
  unsigned width{};
  std::vector<uint8_t> extra;
  FelShvcUnit pending{};
  bool armed{}, failed{}, draining{}, afterSeek{};
  unsigned waited{}, probing{};
  ~FelLive() { std::free(pending.data); }

  void Fail(const char* reason)
  {
    if (failed) return;
    failed = true;
    CLog::Log(LOGERROR, "[FEL-DIAG] v11 stopped packet={} units={} reason={}", packets, units, reason);
  }
  void Reset()
  {
    std::free(pending.data);
    pending = {};
    startup.clear();
    waited = probing = 0;
    draining = false;
    afterSeek = units != 0;
    if (failed || !ctx) return;
    felshvc_flush(ctx.get());
    if (!Headers(extra.data(), extra.size(), width)) Fail("seek headers");
  }
  bool Pull()
  {
    if (pending.data) return true;
    if (!felshvc_pull(ctx.get(), &pending)) return false;
    if (afterSeek)
    {
      const uint8_t eos[] = {0,0,0,1,72,1,0,0,0,1,72,9};
      auto* p = static_cast<uint8_t*>(std::malloc(sizeof(eos)+pending.size));
      if (!p) { Fail("allocation"); return false; }
      std::copy(eos, eos+sizeof(eos), p);
      std::copy(pending.data, pending.data+pending.size, p+sizeof(eos));
      std::free(pending.data);
      pending.data = p;
      pending.size += sizeof(eos);
      afterSeek = false;
    }
    return true;
  }
};
