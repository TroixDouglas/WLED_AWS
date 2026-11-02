# AWS IoT Core usermod

This ESP32-only module uses the device MAC address to form the client and AWS
Thing name `PeakLights_<MAC-without-colons>`. It subscribes to the Shadow delta
topic and reports current `on`, `bri`, `col`, and `effect` values to the Shadow.

The `esp32dev` environment enables this module and uses the ESP32 Arduino 3
framework's `NetworkClientSecure` TLS client. MQTT/TLS operations run on a
dedicated FreeRTOS task; WLED state updates are queued and applied from the
main loop so network I/O does not block local control.

## Shadow state

- `on` and `bri` are independent: `bri` is the brightness level and stays set
  while the light is off.
- A command with `"on": false` always switches the light off. `"bri"` sets the
  level and switches it on, as in WLED's JSON API. `"bri": 0` alone still means
  off, for older callers.
- Every report also deletes `on`, `bri`, `col` and `effect` from `desired`, so the
  Shadow never keeps an old command that AWS would send again with the next one.
  `desired.claimed` is left alone.
- Commands sent while the light was offline are dropped when it reconnects: the
  light's own state wins.
- Delta messages are parsed with a filter that keeps only `state`, so commands
  with all four fields fit the parse buffer.

## Memory

The framework's TLS uses fixed 16 KB input and output record buffers, held in
internal RAM for as long as the cloud connection is open. To keep WLED's own
low-memory handling from resetting the light, which after 30 s turns it the
default yellow:

- A connection is only attempted when the largest free block is at least 20 KB
  and 45 KB is free in total.
- Failed attempts back off from 10 s to 5 minutes.
- If the largest free block stays under 15 KB for 6 s, the cloud link is dropped
  (it frees about 35 KB) and retried after 5 minutes.
- The PEM certificate and key are read from NVS for each connection attempt and
  released afterwards.
- The cloud task stack is 10 KB; the measured peak is about 3.5 KB, including
  the TLS handshake.
- `esp32dev` leaves out the audioreactive usermod and sets
  `JSON_BUFFER_SIZE=24576`, which is WLED's ESP32-S2 value.

The info page shows the connection state, the free, largest and lowest memory in
KB, the unused cloud task stack, and failure counts. Measured on hardware with
the cloud connected:

| LEDs | Free memory | Largest free block |
|---|---|---|
| 5 | 32 KB | 23 KB |
| 1200 | 30 KB | 22 KB |

At 1200 LEDs the cloud stayed connected through 40 effects with the app's
requests running.

The endpoint, Amazon Root CA and claim certificate are in
`aws_iot_credentials.example.h`. Copy that file to the ignored local file
`aws_iot_credentials.local.h` and replace the placeholders with your own values
(your IoT endpoint and the shared claim certificate and key). The build prefers
the local file when present and falls back to the example otherwise. Never
commit real credentials. The private key previously shared for setup should be
revoked and replaced before connecting this firmware to AWS.

A normal build contains no device private key: every light registers itself on
first boot (see Provisioning). A development board that was set up by hand can
keep a device certificate and key in the local file and build with
`AWS_IOT_ALLOW_BUILTIN_CREDENTIALS`.

## Thing name and credential storage

The Thing name and MQTT client ID are `PeakLights_` followed by the uppercase
MAC address that WLED reports as `mac` in `/json/info`. The info page also
shows the Thing name and whether the credentials are `stored` or `built-in`.

At boot the usermod looks for a certificate and private key in NVS
(namespace `awsiot`, see `aws_iot_credential_store.h`). If a complete, valid
pair is stored it is used. Otherwise the light provisions itself (see below);
only a build with `AWS_IOT_ALLOW_BUILTIN_CREDENTIALS` falls back to the
credentials compiled in from `aws_iot_credentials.local.h`. NVS is used instead
of the filesystem because filesystem files can be read back through the web UI.

Build flags:

- `AWS_IOT_ALLOW_BUILTIN_CREDENTIALS`: compiles the device certificate and key
  from the local file into the image and uses them when NVS holds no pair. For
  development boards that were set up by hand; never use it for release builds.

Developer-only build flags (never enable them in release builds):

- `AWS_IOT_DEV_SEED_NVS` (needs `AWS_IOT_ALLOW_BUILTIN_CREDENTIALS`): copies the
  built-in credentials into NVS on the first boot, to exercise the storage path.
- `AWS_IOT_DEV_DEVICE_ID="<12 hex digits>"`: replaces the MAC in the Thing name,
  so a development board can use a different identity than its real Thing. It
  also stores credentials in its own NVS namespace (`d_<ID>`), ignores the
  built-in credentials, and provisions the device when no stored pair exists.
  Use a new ID to test provisioning again. It cannot be combined with
  `AWS_IOT_DEV_SEED_NVS`.
- `AWS_IOT_DEV_SIMULATE_CRASH=1` or `=2` (with `AWS_IOT_DEV_DEVICE_ID`): stops provisioning
  as a power loss would, after the new pair is saved (1) or after AWS accepted the
  registration (2). Restart the board without the flag to exercise the recovery.
- `AWS_IOT_DEV_FORGET_STORED` (only with `AWS_IOT_DEV_DEVICE_ID`): erases that
  developer identity's stored data and stays idle for the boot, to free NVS space
  without touching the real device's credentials.

## Provisioning

`aws_iot_provisioner.h` implements AWS IoT fleet provisioning by claim: the
device connects as `PeakLightsClaim_<ID>` with a shared claim certificate, asks
AWS for a new certificate and key, saves them to NVS (not yet usable), registers
itself through the `PeakLights-Template` provisioning template, and only then
marks the saved pair as usable. A failed save therefore never leaves a
registered Thing whose key was lost. Add the claim pair to
`aws_iot_credentials.local.h` (see the placeholders in
`aws_iot_credentials.example.h`); never commit it.

Provisioning runs whenever the light has no stored pair, except in builds with
`AWS_IOT_ALLOW_BUILTIN_CREDENTIALS` (unless they also set `AWS_IOT_DEV_DEVICE_ID`),
which keep using the built-in pair. A failed registration leaves an unused certificate in AWS, so registration is retried at
most three times per boot. After a successful registration the device carries
on as the new identity without rebooting.

### Interrupted provisioning

The saved pair carries a progress marker. After a power loss, a pair saved
before the registration request was sent is discarded (AWS registered nothing).
A pair saved after the request was sent may belong to a registered Thing, so
the light tries to connect with it (five tries, one minute apart): if AWS
accepts it, the pair is adopted; if not, it is discarded and provisioning
starts again. A registration with no usable reply keeps the pair for the same
check. A light that cannot recover this way (for example a registered Thing
whose key was lost) needs the Thing deleted in AWS and its NVS erased.

## Pairing and ownership

A customer takes ownership of a light through the backend's claim endpoint,
which needs proof that the customer is physically near the light:

1. The app generates a one-time code (8 to 32 letters or digits) and sends
   `{"PeakLights":{"pair":"<code>"}}` to the light's `/json/state`. The code is
   kept in RAM only, is never returned by the API, and is ignored once the light
   is claimed.
2. The light reports the code as `pairingCode` in its Shadow for 15 minutes.
3. The claim Lambda compares it with the code the customer sends, records the
   owner, and sets `desired.claimed = true` and clears `reported.pairingCode`.
4. The light saves a `claimed` flag in NVS, reports `claimed: true`, and stops
   accepting pairing codes. The flag is cleared together with the credentials.
5. When the owner hands the light over (backend `unclaim`), the backend sets
   `desired.claimed = false`; the light clears its flag and accepts pairing
   codes again. The light reports its real claimed value at every connect, so
   a light that was offline during a claim or unclaim catches up when it
   reconnects.

The info page shows `AWS IoT ownership` (`unclaimed`, `pairing code set` or
`claimed`).

For 4 MB flash devices, this environment uses
`tools/WLED_ESP32_4MB_OTA_no_coredump.csv` to retain dual OTA app slots while
reallocating the optional coredump partition. The aligned app slots leave 64 KB
for SPIFFS. The build also disables 1D particle-system effects to fit the
application image in each OTA slot.
