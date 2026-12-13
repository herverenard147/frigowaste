#include <cstdio>
#include <cstdlib>
#include "mains_logic.h"
#define CHECK(c) do { if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); std::exit(1); } } while (0)

// feeds `level` for [from,to) ms every 50 ms, collects events
static int run(fw::MainsMonitor& m, uint32_t from, uint32_t to, bool level, fw::Event* ev, int n) {
  for (uint32_t t = from; t < to; t += 50) { fw::Event e; if (m.update(t, level, e)) ev[n++] = e; }
  return n;
}

int main() {
  fw::Event ev[16]; int n;
  { // boot with mains: one event ok=1
    fw::MainsMonitor m; n = run(m, 0, 1000, true, ev, 0);
    CHECK(n == 1 && ev[0].ok && ev[0].ms == 0);
  }
  { // boot during a cut is reported
    fw::MainsMonitor m; n = run(m, 0, 5000, false, ev, 0);
    CHECK(n == 1 && !ev[0].ok);
  }
  { // clean cut: event carries the START of the change, not the confirmation time
    fw::MainsMonitor m; n = run(m, 0, 10000, true, ev, 0); n = run(m, 10000, 20000, false, ev, n); n = run(m, 20000, 30000, true, ev, n);
    CHECK(n == 3);
    CHECK(!ev[1].ok && ev[1].ms == 10000);
    CHECK(ev[2].ok && ev[2].ms == 20000);
  }
  { // blip shorter than the debounce is ignored
    fw::MainsMonitor m; n = run(m, 0, 10000, true, ev, 0); n = run(m, 10000, 11500, false, ev, n); n = run(m, 11500, 20000, true, ev, n);
    CHECK(n == 1);
  }
  { // bounce at the edge: still one confirmed event with the first edge time
    fw::MainsMonitor m; n = run(m, 0, 1000, true, ev, 0);
    uint32_t t = 1000; bool lv = false;
    for (int i = 0; i < 6; i++) { fw::Event e; if (m.update(t, lv, e)) ev[n++] = e; t += 50; lv = !lv; }
    n = run(m, t, t + 8000, false, ev, n);
    CHECK(n == 2 && !ev[1].ok);
  }
  { // millis() wraps at 2^32 during a cut
    fw::MainsMonitor m; uint32_t start = 0xFFFFFFFFu - 5000u;
    fw::Event e; m.update(start, true, e);
    bool got = false;
    for (uint32_t k = 0; k < 20000; k += 50) { if (m.update(start + 1000u + k, false, e)) { got = true; break; } }
    CHECK(got && !e.ok && e.ms == start + 1000u);
  }
  { // queue keeps the newest, counts drops, pops in order
    fw::EventQueue<4> q;
    for (uint32_t i = 0; i < 6; i++) q.push({i, (i % 2) == 0});
    CHECK(q.size() == 4 && q.dropped() == 2);
    fw::Event e; CHECK(q.pop(e) && e.ms == 2);
    CHECK(q.pop(e) && e.ms == 3); CHECK(q.pop(e) && e.ms == 4); CHECK(q.pop(e) && e.ms == 5);
    CHECK(!q.pop(e));
  }
  std::puts("all firmware logic tests passed");
  return 0;
}
