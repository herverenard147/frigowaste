// Mains-presence logic for the sensor, free of any Arduino dependency so it is tested on a PC (test_logic.cpp).
#pragma once
#include <stdint.h>

namespace fw {

struct Event { uint32_t ms; bool ok; };   // ms: uptime when the level started to change (the real start of the cut)

template <int N>
class EventQueue {                          // keeps the newest N events; counts what it had to drop
  Event buf_[N];
  int head_ = 0, count_ = 0;
  uint32_t dropped_ = 0;
 public:
  void push(Event e) {
    if (count_ == N) { head_ = (head_ + 1) % N; count_--; dropped_++; }
    buf_[(head_ + count_) % N] = e;
    count_++;
  }
  bool pop(Event& e) {
    if (!count_) return false;
    e = buf_[head_]; head_ = (head_ + 1) % N; count_--;
    return true;
  }
  int size() const { return count_; }
  uint32_t dropped() const { return dropped_; }
};

class MainsMonitor {
  uint32_t stable_ms_;
  bool init_ = false, confirmed_ = true, cand_ = true;
  uint32_t since_ = 0;
 public:
  explicit MainsMonitor(uint32_t stable_ms = 3000) : stable_ms_(stable_ms) {}
  // Call often with the raw level (true = mains present). Returns true when `out` holds a confirmed change.
  // The first call reports the state at boot, so a cut that is already going on is not lost.
  bool update(uint32_t now_ms, bool raw, Event& out) {
    if (!init_) { init_ = true; confirmed_ = cand_ = raw; since_ = now_ms; out = {now_ms, raw}; return true; }
    if (raw != cand_) { cand_ = raw; since_ = now_ms; return false; }
    if (cand_ != confirmed_ && (uint32_t)(now_ms - since_) >= stable_ms_) {   // unsigned: survives the 49-day wrap
      confirmed_ = cand_; out = {since_, confirmed_}; return true;
    }
    return false;
  }
  bool confirmed() const { return confirmed_; }
};

}  // namespace fw
