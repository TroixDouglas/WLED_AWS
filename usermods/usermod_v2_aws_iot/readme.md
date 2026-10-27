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

For 4 MB flash devices, this environment uses
`tools/WLED_ESP32_4MB_OTA_no_coredump.csv` to retain dual OTA app slots while
reallocating the optional coredump partition. The aligned app slots leave 64 KB
for SPIFFS. The build also disables 1D particle-system effects to fit the
application image in each OTA slot.
