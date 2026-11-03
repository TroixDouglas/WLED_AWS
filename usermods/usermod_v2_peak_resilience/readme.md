# Peak resilience usermod

Keeps a light usable after power cuts. ESP32 only; enabled in the `esp32dev` environment.

## Remember the last state

The light's on/off state, brightness, and the main segment's effect, palette, speed, intensity and
first three colors are saved to NVS and restored at boot. NVS is journaled, so after a power cut the
stored value is either the old one or the new one; a LittleFS preset or config file can be cut
off half way. This replaces the Auto Save usermod, which wrote a preset file to LittleFS.

- A new state is saved after it has stayed unchanged for 5 seconds, and at most once every 20 seconds, to
  limit flash wear. A power cut inside that window brings back the previously saved state.
- Only the main segment is remembered; other zones start with WLED's defaults.
- A failed save is retried after 5 minutes instead of on every loop.

Tested on hardware with 20 hard resets at random moments (some during a save): the light came back every
time, with its Wi-Fi and settings intact, and with the last saved state (including "off").

## Quiet LED driver log

On ESP-IDF 5, WLED asks the RMT LED driver "are you still sending?" several times per frame, and the driver
logs every "yes" as `E rmt: rmt_tx_wait_all_done(593): flush timeout`. This is not a fault: with a few
hundred LEDs a frame takes long enough that most checks see it busy (~200 lines a second at 300 LEDs,
measured). Writing those lines to the serial port blocks the CPU for several milliseconds each and makes the
light sluggish. The usermod sets the `rmt` log tag to `ESP_LOG_NONE` at boot.

## Main loop watchdog

A small task checks that WLED's main loop keeps running. If it has not run for 30 seconds (and no firmware
update is in progress), the light restarts; the last state is restored from NVS. After 3 restarts in a row
without 30 minutes of healthy running, it stops restarting so a light can never restart forever. It never
deletes settings. The info page shows `Watchdog restarts` when any have happened, and the longest main loop
pause seen since boot.

## Wi-Fi watchdog

Some lights never joined Wi-Fi after a real power cut, although the saved network was correct and a restart
fixed it at once. When Wi-Fi is configured but the light has been offline for 3 minutes, it restarts (the
last state is restored). If it is still offline, the next wait doubles, up to 60 minutes, so a light whose
router is really gone does not restart every few minutes. The wait goes back to 3 minutes after 10 minutes
online. It never restarts while someone is connected to the light's own setup network (WLED-AP) or during a
firmware update, and never deletes settings.

The info page shows `Wi-Fi drops (count / last reason)` (the ESP-IDF disconnect reason code) and, when any
have happened, `Restarted to rejoin Wi-Fi (times / reason)`. The counters survive the restart.

## Settings

Usermod settings page, section "Peak resilience": `rememberState`, `loopWatchdog` and `wifiWatchdog` (all on by default).
