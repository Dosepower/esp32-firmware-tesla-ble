# Known limitations

This is an experimental fork. It is not supported by Tinkerforge and is not a stable release.

## Memory

- **Global allocation policy.** `CONFIG_SPIRAM_MALLOC_ALWAYSINTERNAL=0` (upstream: 2048).
  After PSRAM is added to the heap, ordinary allocations up to 2048 bytes of the *whole* firmware prefer PSRAM, not only Tesla code.
  - Explicit internal/DMA allocations and task stacks stay internal.
  - It frees internal RAM that Bluetooth needs, but PSRAM access is slower.
  - Code that touches such data while the flash cache is disabled (ISR/flash operations) would fault. No such case is known, but **no complete cache-off audit was done** and there is no A/B measurement against 2048.
- **Reserve below the manufacturer's recommendation.** Tinkerforge recommends at least 50 KiB free internal DRAM and an 8 KiB largest free block with mDNS and MQTT enabled.
  Measured on the author's WARP4 after pairing and a SoC request:
  - 23,964 bytes free;
  - largest block 23,540 bytes;
  - minimum since boot 5,624 bytes.
  This was measured once and is not a long-term test. More active features (WLAN under load, OCPP, EEBUS, …) reduce it further.
- Bluetooth controller memory is reserved at compile time. Switching Bluetooth off in the UI does not return all of it.
- The 6,432-byte manual DRAM arena of upstream patch 0009 is not available in Bluetooth builds.

## Bluetooth / vehicle

- Tested with one WARP4 and one Tesla only. Confirmed there:
  - Bluetooth autostart after reboot;
  - pairing with the key card;
  - manual SoC request;
  - automatic SoC request after plug-in.
- **Not** yet confirmed on hardware:
  - automatic requests *while charging* (implemented, host-tested);
  - several vehicles alternating;
  - long-term operation;
  - WLAN under load with Bluetooth active.
- Client-only NimBLE (no GATT server). Peer ATT requests now get the standard error response instead of silence; MTU stays 23.
- The SoC is informational. It never starts, stops or authorizes charging, and Bluetooth errors never block AC charging.
- The Tesla profile selector under *Vehicles* offers only profiles whose exact EV MAC has a Tesla OUI from the firmware table, or that already have a Tesla setup or key.
  A Tesla with an unlisted OUI and no existing setup is not offered (details in German: `changes-from-upstream.md`, „Tesla-Fahrzeugauswahl").

## Observed once, cause unknown, not fixed

- Network log line `getpeername failed with errno 128` (ENOTCONN).
- `factory_data` warnings at boot: factory partition not mounted, SKU empty.
  It is not known whether they also occur with the original firmware on the same device. This fork does not change `factory_data`.

## Build and provenance

- The SDK is built from public pinned sources and is **not** the manufacturer's precompiled package (see `build.md`).
- The firmware is an unsigned custom build. Update and signature code is unchanged from upstream.
- `metadata.json` and ELF assertion strings contain build-machine paths.
- Lab/diagnostic sources (`tesla_ble_bench_*`, radio spike, IRAM diagnostics) are kept in the tree for tests but excluded from the image by the build guard.
- The environment names `warp4_tesla_ble_*_review` are historical.

## Not affected

These are byte-identical to upstream 2.13.6:
- secure boot, flash encryption, partitions, bootloader
- update/signature path, coredump download
- web server, MQTT
