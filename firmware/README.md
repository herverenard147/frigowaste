# Sensor firmware (ESP32) and its simulation

Verified: `mains_logic.h` (debounce, true start time of the cut, 49-day millis wrap, bounded event queue) compiled with `g++ -Wall -Wextra -Werror` and run by `test_logic.cpp`; `sim_host.cpp` runs the same code against a scripted mains signal.
Verified in the real Wokwi simulator (web, ESP32 DevKit C v4, 2026-12-13): `sketch_wokwi_single.ino` (the header inlined, because a single file is simpler to paste) compiles, boots, reports `EV,<ms>,1` at start, prints the NTC temperature every 5 s (24.0 C at the default dial), and reports a cut and its restoration when the slide switch is toggled. `diagram.json` loads and the wiring works. The serial output of a 6.3 s cut and a 28.0 s cut is in `wokwi_serial_capture.log` and is replayed by `tests/test_replay.py` (the store drops the 6.3 s one, under its 20 s minimum, and keeps the 28.0 s one).
NOT verified: the multi-file `sketch.ino` + `mains_logic.h` layout, `wokwi.toml` and `scenario.test.yaml` (CLI, never run, CLI not installed). The temperature is only checked at one fixed value.

Use in the Wokwi web editor: new ESP32 project, paste `sketch_wokwi_single.ino` into sketch.ino and `diagram.json`, run, toggle the switch. Copy the serial lines into a file and replay them: `python3 -m frigowaste.replay serial.log --start 2026-12-13T08:00:00 --db frigowaste.db`.
Wokwi's simulated Wi-Fi cannot reach a server on your PC without its private gateway, so the device is designed to print events on serial, and the replay script feeds them to the server's store.
