// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <cstdint>
#include <string_view>

namespace M3Playback
{
enum class Route { Unknown, Earc, Other };
constexpr Route ParseRoute(std::string_view value)
{
  if (value.empty()) return Route::Unknown;
  return value == "external_arc" ? Route::Earc : Route::Other;
}
constexpr bool AllowEarc(Route route, bool active, bool digitalPassThrough)
{
  return route == Route::Earc && active && digitalPassThrough;
}

// One media restart per changed eligibility, never while paused, loading,
// or closing. Route loss is applied immediately; acquisition must be stable.
class RouteRestart
{
public:
  void Reset() { m_pending = false; m_since = -1; }
  bool Sample(bool bypassOpen, bool eligible, bool ready, std::int64_t nowMs)
  {
    if (m_pending || !ready || bypassOpen == eligible)
    {
      m_since = -1;
      return false;
    }
    if (!eligible)
    {
      m_pending = true;
      return true;
    }
    if (m_since < 0) m_since = nowMs;
    if (nowMs - m_since < 500) return false;
    m_pending = true;
    return true;
  }
  bool Pending() const { return m_pending; }
private:
  bool m_pending{false};
  std::int64_t m_since{-1};
};

// A stopped clock or full video queue is expected while the user is paused.
// Keep the pending FEL access unit; only count consecutive active retries.
// Saturate at the original threshold to avoid overflow on a real stall.
constexpr bool FelWaitExpired(unsigned& waited, bool paused, unsigned limit)
{
  if (paused)
  {
    waited = 0;
    return false;
  }
  if (waited < limit)
    ++waited;
  return waited >= limit;
}

enum class ResumeResult { Waiting, Healthy, Recover, Inconclusive };
struct Sample
{
  std::int64_t nowMs, positionMs;
  std::uint64_t input, output;
};
class ResumeWatch
{
public:
  void Arm(Sample sample) { m_start = sample; m_armed = sample.output > 0; }
  void Cancel() { m_armed = false; }
  bool Armed() const { return m_armed; }
  ResumeResult Check(Sample sample)
  {
    if (!m_armed) return ResumeResult::Inconclusive;
    if (sample.input < m_start.input || sample.output < m_start.output ||
        sample.positionMs < m_start.positionMs)
    {
      Cancel();
      return ResumeResult::Inconclusive;
    }
    if (sample.output > m_start.output)
    {
      Cancel();
      return ResumeResult::Healthy;
    }
    const auto elapsed = sample.nowMs - m_start.nowMs;
    if (elapsed >= 4000 && elapsed <= 6000 &&
        sample.input - m_start.input >= 12 &&
        sample.positionMs - m_start.positionMs >= 2000)
    {
      Cancel();
      return ResumeResult::Recover;
    }
    if (elapsed >= 6000)
    {
      Cancel();
      return ResumeResult::Inconclusive;
    }
    return ResumeResult::Waiting;
  }
  std::int64_t RewindMs(Sample sample) const
  {
    // Relative seek to the resume point, never a large rewind.
    const auto delta = sample.positionMs - m_start.positionMs;
    if (delta <= 0) return 0;
    return delta > 6000 ? 6000 : delta;
  }
private:
  bool m_armed{false};
  Sample m_start{};
};
}
