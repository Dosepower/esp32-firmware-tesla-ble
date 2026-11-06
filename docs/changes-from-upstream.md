# Changes from upstream

Base: Tinkerforge `esp32-firmware`, tag `warp4-2.13.6` = `afa5c782176f2397ead9020ddc346b3d163fd840`.
Counted with `git diff --numstat afa5c782 HEAD`: **13 upstream files modified, all other changes are new files, 0 upstream files removed**.
Recount at any time with `git diff --stat --diff-filter=M afa5c782`.

Each entry lists problem, change, benefit, drawback, tests and what is still open.
"Host test" means a native Linux build of the real production source with shims below it, run normally and with ASan/UBSan.
Host tests do not qualify radio, OTA or a real wallbox.

## Upstream files modified

| File | +/- | Why |
|---|---|---|
| `src/tools/malloc.h` | 10/2 | Bug fix: `make_permanent()` wrote through NULL when the arena was full |
| `src/modules/api/api.cpp` | 31/6 | Command table: IRAM as upstream, PSRAM only if IRAM is exhausted |
| `src/modules/ev/ev.h`, `ev.cpp` | 38/0, 73/1 | Coherent live vehicle identity for the Tesla task |
| `src/modules/iso15118/common.{h,cpp}`, `iso15118.{h,cpp}`, `slac.cpp` | 17/1, 22/8, 12/0, 3/0, 7/5 | Keep Tesla on SLAC-only; two codec bounds |
| `src/modules/meters_iso15118/EV Data Source.uint8.enum` | 1/0 | New value `Tesla` |
| `web/src/modules/ev/main.tsx` | 8/1 | Hook so the Tesla section appears under *Vehicles* |
| `pio_hooks.py` | 51/0 | Guard against stale preprocessed web UI |
| `patches/lib-builder/esp-idf/0009-…patch` | 6/3 | Do not reserve a DRAM range that Bluetooth ROM uses |

### malloc.h – `make_permanent()`
- Problem: when `perm_aligned_alloc()` returned NULL, upstream used placement-new into NULL.
  A real coredump of an earlier Tesla build shows exactly this: EXCVADDR 0, 173 commands, 5536 bytes, IRAM arena.
  Upstream has the same unguarded path for its own command count.
- Change: return an empty span and leave the source vector untouched; release the source by swapping with an empty vector.
- Benefit: no crash at boot; the caller can fall back.
- Drawback: callers must handle an empty result (only `api.cpp` here).
- Tests: `test_iram_permanent_allocation.py` (8 cases, red before, green after, normal + ASan).

### api.cpp – command table placement
- Problem: the additional Tesla API commands can exhaust the IRAM arena (see above).
- Change: try IRAM first, exactly as upstream. Only on failure, log once and use PSRAM. If that also fails, keep the existing vector.
  States stay in IRAM and responses in DRAM.
- Benefit: upstream placement in the normal case; a defined fallback instead of a crash.
- Drawback: one extra allocation attempt at boot. The table is read from task context only (HTTP/MQTT), so a PSRAM table is not read with the cache off; no ISR reader was found.
- Tests: same as above.
- Open: on the device the log line `Permanent API commands: RAM=… exhausted` tells whether the fallback is used. This is not recorded for the current build.

### ev.h / ev.cpp – live vehicle identity
- Problem: the Tesla BLE task must bind pairing/SoC to the vehicle profile that is physically plugged in.
  Reading the mutable `Config` from another task is a data race.
  Also, every save of `ev/config` invalidated the live identity until the next plug-in.
- Change:
  - A session generation number.
  - Seqlock snapshots of profile index and MAC, written only by the main task.
  - Injected (simulated) EVs never become a physical identity.
  - After an `ev/config` save, the same session is re-admitted only if profile slot and MAC are exactly unchanged.
- Benefit: no cross-task reads of `Config`; unplug or MAC change revokes authority; saving profiles does not require re-plugging.
- Drawback: about 110 lines in an upstream module; one deferred task per save.
- Tests: `test_ev_config_live_identity.py` (10), `test_profile_snapshot.py`, `test_identity_two_writers.py`, cleanroom `test_warp_no_wrap.cpp`; normal + ASan.
- Open: behaviour on a real wallbox, beyond the user test below.

### iso15118 – Tesla on SLAC-only, codec bounds
- (a) Problem: a Tesla that enters the PLC/V2G SoC flow can end up unable to start ordinary AC charging until it is unplugged.
  - Change: new `is_tesla_ev()` (upstream OUI table and protocol namespace) makes the session SLAC-only for Tesla.
  - `is_soc_compatible()` is byte-identical to upstream, so every other vehicle behaves exactly as upstream, including the testing override.
- (b) The vehicle vendor is kept per PEV MAC across SLAC retries and reset on unplug, even with ISO 15118 disabled.
  This affects all vehicles. Upstream already resets the vendor in two places, so the effect is small.
- (c) The `supported_protocols` capacity is derived from the decoder bound (5 instead of 4, with `static_assert`).
  Otherwise a valid 5-entry request could abort in `Config::add`. Affects all vehicles.
- (d) An empty EXI payload is rejected before the decoder is called. Affects all vehicles.
- Benefit: Tesla charges by IEC 61851 without a PLC detour; two robustness fixes.
- Drawback: (b)–(d) touch every ISO 15118 session.
- Tests: `test_plc_soc_safety.py` (policy matrix incl. non-Tesla + override), `test_late_protocol_tesla.py` (real libcbv2g decoder, max+1, empty boundary); normal + ASan.
- Open: real PLC vehicles.

### EV Data Source enum
- Adds `Tesla` so the BLE SoC is published through the common EV model. One line; necessary.

### web ev/main.tsx
- `registerVehicleExtension()` lets the Tesla module render its section inside *Vehicles* (no separate menu).
- Registration performs no API or radio action.
- Tests: frontend tests `test_guided_*.mjs`, `test_bootstrap_frontend.mjs`.

### pio_hooks.py
- Problem: a stale generated UI (`web/src_tfpp`) could be embedded next to a new backend; this happened during development.
- Change:
  - A receipt of the selected frontend modules.
  - `verify_preprocessed_web()` re-runs the production preprocessor and requires an exact tree before bundling.
  - `tsconfig.tsbuildinfo` is removed.
  - `pio_hooks.py` and `src_tfpp` count as cache inputs of `index_html`.
- Benefit: no stale UI in the image. Drawback: build-time only, about 50 lines in an upstream script.
- Tests: `test_production_web_freshness.py`.

### esp-idf patch 0009
- Problem: upstream reserves a manual 6432-byte DRAM arena at `0x3FFAE6E0`. With the Bluetooth controller linked, that range is Bluetooth ROM data.
- Change: wrap the reservation in `#ifndef CONFIG_BT_ENABLED`.
- Benefit: no overlap. Drawback: Bluetooth builds lose this 6432-byte arena.
- Tests: SDK header check in `test_secure_sdk.py`; firmware link. Runtime effect only on the device.

## Build integration (new files, upstream files untouched)

- `warp4_tesla_ble.ini`: extends `env:warp4` (same board, partitions, secure boot, flash encryption), prepends `tesla_build_guard.py` to upstream `extra_scripts`.
- `warp4_tesla_ble_nimble_review.ini`: the published firmware environment. The name is historical.
- No signature preset: an **unsigned custom build**, the upstream semantics for self-built firmware. The upstream updater asks for confirmation.
- `tesla_build_guard.py`:
  - Allows only the default build and `clean`.
  - Verifies the SDK package manifest and the NimBLE source policy.
  - Reruns a native LittleFS/VFS acceptance.
  - Adds `--wrap` for the two Bluetooth memory-release functions.
  - Excludes lab sources (`tesla_ble_bench_*`, radio spike, IRAM diagnostics) from the image.

## SDK (ESP-IDF / Arduino libraries)

The official 2.13.6 package `tf-esp-secure-20261022` cannot be reproduced byte for byte.
Its `versions.txt` names `esp-idf a3afb692749`, `arduino b280564c6`, `builder b63070e`, and these commits are not public.
This fork builds its own SDK from public pinned sources (`lib-builder/tesla_sdk.py`):

| Source | Pin |
|---|---|
| espressif/esp-idf | `3ea97e7591b6a83f5d6f8e0cc7f1b16f27b2b855` (release/v5.5 = tag v5.5.6 + 2 merges, same tree as v5.5.6) |
| espressif/esp32-arduino-lib-builder | `ce4c80a2f6cbf8c55ba246ffa2000fcdb33d9e6c` |
| Tinkerforge/arduino-esp32 | `0ca24d74b6ec582e2780a9fdc9aadead8e272739` (tf-3-3-12) |
| managed components | mdns 1.14.0, libsodium 1.0.22~1, littlefs 1.23.1 (registry hashes pinned) |
| CA bundle | `lib-builder/cacert-2026-10-20.pem` (pinned instead of a live curl.se download) |

The package manifest keeps `exact_upstream_package: false` and the disposition label `noninstallable-fallback-review`.
That label only means "not the manufacturer's package". It does not describe the OTA container, which uses the upstream format.

**Explicit configuration** (`defconfig.warp4-tesla-nimble`, `-psram-first`, on top of upstream `defconfig.esp32secure`):
- NimBLE host instead of Bluedroid.
- Roles central + observer only; no GATT server.
- 1 connection; SMP on; host stack 8192 internal.
- BLE-only controller.
- `CONFIG_SPIRAM_MALLOC_ALWAYSINTERNAL` 2048 → **0**. This is a **global** change: after PSRAM is added to the heap, ordinary allocations ≤ 2048 B of the whole firmware prefer PSRAM, not only Tesla's.
  Explicit INTERNAL/DMA requests and task stacks are unaffected.
  No cache-off audit and no A/B measurement exist for this build. See `known-limitations.md`.
- Security, partition, flash-encryption and bootloader keys: no line differs from the official secure config. `tesla_sdk.py` rejects changes to protected keys.

**Derived** (by Kconfig, not set by hand): Bluetooth controller memory reserve, interrupt level checks, coexistence, NimBLE buffer defaults.

**Source patches**:
- `lib-builder/nimble-init-v2/sdk.patch`, 12 NimBLE/OSAL files:
  - Allocation failures during host init/stop are propagated instead of asserted or ignored.
  - `ble_att.c`: in a client-only build, peer ATT requests get the spec error response *Request Not Supported* instead of silence, which could hang the peer for 30 s. MTU stays 23.
  - A real GATT server would answer MTU/read positively; this build does not have one.
- `patches/lib-builder/components/arduino/0002-…`: `esp32-hal-bt.c` tracks Classic-controller memory by silicon capability, not by host config, and refuses a release that would free the BLE region.
- esp-idf patch 0009: see above.

Tests: `test_secure_sdk.py`, `test_psram_first.py`, `test_classic_policy.py`, `test_classic_memory_release.py`, `test_nimble_att_client_only_requests.py` (real SDK sources, real PDU injection, red on pristine), `test_sdk_recipe_closeout.py`.

## New code

- `src/modules/tesla_vehicle/`: Bluetooth page, Tesla profiles under *Vehicles*, NimBLE central, pairing, SoC.
- `lib/TeslaBLEClean/`: the Tesla BLE protocol subset, Apache-2.0. It is derived from Tesla's official `teslamotors/vehicle-command` at `a4b43c1e`; see `NOTICE` and `PROVENANCE.md`.
  It is not an official Tesla product. We do not claim a clean-room implementation.
- `web/src/modules/tesla_vehicle/`: UI.
- `tests/`: host, cleanroom, frontend, SDK and build tests (see `testing.md`).
- `installer_*.py`: offline OTA/metadata verification helpers used by tests. They are not part of the device update path.

## Unchanged on purpose

These are byte-identical to upstream:
- `firmware_update.cpp`, `prepare.py` (signature/update path)
- `mqtt.cpp`, `config.{h,cpp}`
- `web_server`, `coredump`, `esp32_common`
- partition tables, bootloader, secure boot and flash encryption settings
