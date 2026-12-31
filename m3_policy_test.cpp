// SPDX-License-Identifier: GPL-2.0-or-later
#include "M3PlaybackPolicy.h"
#include <cassert>
#include <iostream>
using namespace M3Playback;
int main()
{
  static_assert(ParseRoute("external_arc") == Route::Earc);
  static_assert(ParseRoute("bt_soundbar") == Route::Other);
  static_assert(ParseRoute("tv_speaker") == Route::Other);
  static_assert(ParseRoute("unverified_output") == Route::Other);
  static_assert(ParseRoute("") == Route::Unknown);
  for (auto route : {Route::Unknown, Route::Other, Route::Earc})
    for (bool active : {false,true})
      for (bool pass : {false,true})
        assert(AllowEarc(route, active, pass) == (route==Route::Earc && active && pass));

  RouteRestart route;
  assert(!route.Sample(false,false,true,0));  // stable BT/unknown
  assert(!route.Sample(true,false,false,0));  // paused
  assert(route.Sample(true,false,true,0));   // eARC -> BT
  assert(!route.Sample(true,false,true,100)); // only once
  assert(route.Pending());
  route.Reset();
  assert(!route.Sample(false,true,true,1000)); // BT -> eARC debounce
  assert(!route.Sample(false,true,true,1499));
  assert(route.Sample(false,true,true,1500));
  assert(!route.Sample(false,true,true,2500));
  route.Reset();
  assert(!route.Sample(false,true,true,0));
  assert(!route.Sample(false,false,true,400)); // transient eARC
  assert(!route.Sample(false,true,true,500));
  assert(!route.Sample(false,true,true,999));
  assert(route.Sample(false,true,true,1000));
  route.Reset();
  assert(!route.Sample(true,true,true,0)); // stable eARC
  assert(!route.Sample(false,true,false,0)); // no restart while loading

  // Match both original clock and BufferFull thresholds; long pauses
  // must not exhaust the budget or discard the pending access unit.
  for (unsigned limit : {1200u, 1201u})
  {
    unsigned waited = 0;
    for (unsigned i = 0; i < limit - 1; ++i)
      assert(!FelWaitExpired(waited, false, limit));
    assert(waited == limit - 1);
    for (unsigned i = 0; i < 18000; ++i)
      assert(!FelWaitExpired(waited, true, limit));
    assert(waited == 0);
    // Full budget after resume; keep real sustained stalls detectable.
    for (unsigned i = 0; i < limit - 1; ++i)
      assert(!FelWaitExpired(waited, false, limit));
    assert(FelWaitExpired(waited, false, limit));
    assert(FelWaitExpired(waited, false, limit));
    assert(waited == limit);
    assert(!FelWaitExpired(waited, true, limit));
    assert(waited == 0);
    assert(!FelWaitExpired(waited, false, limit));
  }

  ResumeWatch watch;
  watch.Arm({0, 10000, 50, 20});
  assert(watch.Armed());
  assert(watch.Check({1000,11000,70,21}) == ResumeResult::Healthy);
  assert(!watch.Armed());
  watch.Arm({0,10000,50,20});
  assert(watch.Check({3999,13999,80,20}) == ResumeResult::Waiting);
  Sample stalled{4000,14000,80,20};
  assert(watch.Check(stalled) == ResumeResult::Recover);
  assert(watch.RewindMs(stalled)==4000);
  assert(watch.Check(stalled) == ResumeResult::Inconclusive);
  watch.Arm({0,10000,50,20});
  assert(watch.Check({6000,16000,50,20}) == ResumeResult::Inconclusive); // network/input absent
  watch.Arm({0,10000,50,20});
  assert(watch.Check({6000,10000,90,20}) == ResumeResult::Inconclusive); // real pause
  watch.Arm({0,10000,50,20});
  assert(watch.Check({100,5000,55,21}) == ResumeResult::Inconclusive); // seek
  watch.Arm({0,10000,50,20});
  assert(watch.Check({100,10100,1,1}) == ResumeResult::Inconclusive); // reset
  watch.Arm({0,10000,50,0});
  assert(!watch.Armed()); // no attached hardware probe
  watch.Arm({0,10000,50,20});
  watch.Cancel();
  assert(watch.Check(stalled) == ResumeResult::Inconclusive);
  std::cout << "M3 policy tests PASSED (route matrix, restart, FEL pause/timeout, resume and cancellation)\n";
}
