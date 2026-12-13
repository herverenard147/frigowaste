# Sensor firmware (ESP32) and its simulation

Verified: `mains_logic.h` (debounce, true start time of the cut, 49-day millis wrap, bounded event queue) compiled with `g++ -Wall -Wextra -Werror` and run by `test_logic.cpp`; `sim_host.cpp` runs the same code against a scripted mains signal.
NOT verified: `sketch.ino`, `diagram.json`, `wokwi.toml`, `scenario.test.yaml` were written from memory of Wokwi's formats without access to the simulator (wokwi.com does not load from this machine). Part names, pin labels and CLI keys may need correcting.

Use in the Wokwi web editor: new ESP32 project, paste `sketch.ino`, add `mains_logic.h` as a tab, paste `diagram.json`, run, toggle the switch. Copy the serial lines into a file and replay them: `python3 -m frigowaste.replay serial.log --start 2026-12-13T08:00:00 --db frigowaste.db`.
Wokwi's simulated Wi-Fi cannot reach a server on your PC without its private gateway, so the device is designed to print events on serial, and the replay script feeds them to the server's store.
