# AWS IoT Core usermod

This ESP32-only module uses the device MAC address to form the client and AWS
Thing name `PeakLights_<MAC-without-colons>`. It subscribes to the Shadow delta
topic and reports current `on`, `bri`, `col`, and `effect` values to the Shadow.

The `esp32dev` environment enables this module and uses the ESP32 Arduino 3
framework's `NetworkClientSecure` TLS client. MQTT/TLS operations run on a
dedicated FreeRTOS task; WLED state updates are queued and applied from the
main loop so network I/O does not block local control.

The endpoint and Amazon Root CA are in
`aws_iot_credentials.example.h`. Copy that file to the ignored local file
`aws_iot_credentials.local.h`, then put a rotated device certificate and its
matching private key in the local copy. The build prefers the local file when
present and falls back to the example otherwise. The example contains only
placeholders for the device certificate and key; never commit real device
credentials. The private key previously shared for setup should be revoked and
replaced before connecting this firmware to AWS.

## Thing name and credential storage

The Thing name and MQTT client ID are `PeakLights_` followed by the uppercase
MAC address that WLED reports as `mac` in `/json/info`. The info page also
shows the Thing name and whether the credentials are `stored` or `built-in`.

At boot the usermod looks for a certificate and private key in NVS
(namespace `awsiot`, see `aws_iot_credential_store.h`). If a complete, valid
pair is stored it is used; otherwise the credentials compiled in from
`aws_iot_credentials.local.h` are used. NVS is used instead of the filesystem
because filesystem files can be read back through the web UI.

Developer-only build flags (never enable them in release builds):

- `AWS_IOT_DEV_SEED_NVS`: copies the built-in credentials into NVS on the first
  boot, to exercise the storage path.
- `AWS_IOT_DEV_DEVICE_ID="<12 hex digits>"`: replaces the MAC in the Thing name,
  so a development board can use a different identity than its real Thing. It
  also stores credentials in its own NVS namespace (`d_<ID>`), ignores the
  built-in credentials, and provisions the device (see below) when no stored
  pair exists. Use a new ID to test provisioning again. It cannot be combined
  with `AWS_IOT_DEV_SEED_NVS`.

## Provisioning (work in progress)

`aws_iot_provisioner.h` implements AWS IoT fleet provisioning by claim: the
device connects as `PeakLightsClaim_<ID>` with a shared claim certificate, asks
AWS for a new certificate and key, registers itself through the
`PeakLights-Template` provisioning template, saves the new pair to NVS and
requests a WLED reboot. Add the claim pair to `aws_iot_credentials.local.h`
(see the placeholders in `aws_iot_credentials.example.h`); never commit it.

For now provisioning only runs in builds with `AWS_IOT_DEV_DEVICE_ID`. A failed
registration leaves an unused certificate in AWS, so registration is retried at
most three times per boot.

For 4 MB flash devices, this environment uses
`tools/WLED_ESP32_4MB_OTA_no_coredump.csv` to retain dual OTA app slots while
reallocating the optional coredump partition. The aligned app slots leave 64 KB
for SPIFFS. The build also disables 1D particle-system effects to fit the
application image in each OTA slot.
