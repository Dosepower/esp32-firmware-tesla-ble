# WARP Tesla BLE (Experimental)

Tesla state-of-charge over Bluetooth Low Energy for the WARP4 charger. This is an experimental fork that Tinkerforge does not support.

Documentation lives at the repository root:

- `README.md` (German): what it does, what is tested, and a short list of changes.
- `docs/changes-from-upstream.md`: every modified upstream file and every SDK delta.
- `docs/build.md`: how to build the SDK and the firmware (`pio run -e warp4_tesla_ble_nimble_review`).
- `docs/testing.md`: the tests and their results.
- `docs/known-limitations.md`: memory, global PSRAM policy, open issues.

## Charging and SoC separation

The cable-side SLAC/PEV MAC remains the source for WARP vehicle identification and, when enabled, the existing Autocharge authorization path.

A vehicle recognized as Tesla is excluded from cable-based ISO 15118 SoC acquisition.
Recognition uses Tesla OUI entries or, for an unknown OUI, Tesla's protocol namespace before a decoder is selected.
This avoids the PLC/V2G SoC flow, which can leave a Tesla unable to start ordinary AC charging until it is unplugged.

The Tesla SoC comes only from BLE and is published into the common EV model.
BLE discovery, pairing, polling success or failure never authorize, start or block IEC 61851 AC charging.
Other vehicles keep the upstream cable-based SoC behaviour.

All VINs, MAC addresses, keys and protocol identities in the tests are synthetic fixtures.
