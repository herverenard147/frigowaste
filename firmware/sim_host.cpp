// Runs the real firmware logic on a PC. stdin: lines "<ms> <0|1>" = raw mains level from that time on (sorted by ms).
// Optional first argument: end time in ms. Output = what the device would print on its serial port.
#include <cstdio>
#include <cstdlib>
#include <vector>
#include "mains_logic.h"

int main(int argc, char** argv) {
  std::vector<std::pair<uint64_t, int>> steps; unsigned long long t; int v;
  while (std::scanf("%llu %d", &t, &v) == 2) steps.push_back({t, v});
  if (steps.empty()) return 1;
  uint64_t end = argc > 1 ? std::strtoull(argv[1], nullptr, 10) : steps.back().first + 10000;
  fw::MainsMonitor m; size_t i = 0; int level = steps[0].second;
  for (uint64_t now = steps[0].first; now <= end; now += 50) {
    while (i < steps.size() && steps[i].first <= now) level = steps[i++].second;
    fw::Event e;
    if (m.update((uint32_t)now, level != 0, e)) std::printf("EV,%u,%d\n", e.ms, e.ok ? 1 : 0);
  }
  return 0;
}
