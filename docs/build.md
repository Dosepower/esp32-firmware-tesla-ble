# Building WARP Tesla BLE (Experimental)

Linux x86_64. You need `git`, `python3` (3.10–3.13, with `venv`), `cmake` ≥ 3.16, `ninja` and [`uv`](https://docs.astral.sh/uv/).
All other sources and tools are downloaded from public URLs at pinned versions.

```sh
git clone https://github.com/Dosepower/esp32-firmware-tesla-ble.git
cd esp32-firmware-tesla-ble/software

# 1. SDK (ESP-IDF 5.5.6 / Arduino 3.3.12 libraries) from pinned public sources, about 3 GB, a few minutes
python3 lib-builder/tesla_sdk.py prepare --build \
    --policy tesla-psram-first-nimble-single-link-init-v2 --root "$PWD/.pio/tesla-sdk"

# 2. Python environment from the upstream lockfile
uv sync --frozen

# 3. Firmware
export TESLA_BLE_SDK_SOURCE_ROOT="$PWD/.pio/tesla-sdk"
export TESLA_BLE_FRAMEWORK_LIBS="$TESLA_BLE_SDK_SOURCE_ROOT/builder/out/tools/esp32-arduino-libs"
export TESLA_BLE_FRAMEWORK_CORE="$TESLA_BLE_SDK_SOURCE_ROOT/builder/components/arduino"
export TESLA_BLE_SDK_POLICY=tesla-psram-first-nimble-single-link-init-v2
uv run --frozen pio run -e warp4_tesla_ble_nimble_review
```

The result in `software/build/` is
`warp4_firmware-UNSIGNED_2_13_6_<build-id>_<commit>_<branch>_ota.bin`.
It is produced by the unchanged upstream post action `merge_firmware_hook.py`.
It is an unsigned custom build; the WARP web updater asks for confirmation before installing it.
`pio run -t upload` and other device targets are rejected by `tesla_build_guard.py`.

## What step 1 does

`lib-builder/tesla_sdk.py`:
- Clones the pinned esp-idf, esp32-arduino-lib-builder and Tinkerforge arduino-esp32 commits.
  It verifies the v5.5.6 release tag and installs the ESP-IDF tools into `<root>/tools`.
- Freezes the three managed components to the versions of the official 2.13.6 package and checks their registry hashes.
- Applies `patches/lib-builder*` (upstream patches plus 0002 and the modified 0009) and `lib-builder/nimble-init-v2/sdk.patch`.
- Writes the configuration: upstream `defconfig.esp32secure` plus the Tesla overlays.
  It rejects any change of protected security/partition keys.
- Builds the esp32 target with `build.sh` and writes `tesla-sdk.json` with pins, input hashes and the hash of every package file.
- Verifies the package with `tesla_sdk.py verify`.

The firmware build checks this manifest again (`tesla_build_guard.py`) and refuses an SDK with a different policy or content.

## Reproducibility notes

- The SDK is **not** the manufacturer's precompiled package; its source commits are not public.
  Our SDK is reproducible from the pins above. Archive bytes differ from another build only by build date/time strings.
- Not pinned by this recipe:
  - The ESP-IDF Python constraints file that `install.sh` downloads (`dl.espressif.com`); it only affects build tooling.
  - The upstream `lib_deps` entry `https://github.com/Tinkerforge/libcbv2g` (no ref). Our verification build resolved `6f9f118`.
- Upstream `ntp/prepare.py` regenerates `timezones.c`/`timezones.ts` from the host's `/usr/share/zoneinfo`.
  Different tzdata therefore changes the timezone table and web UI bytes, and leaves the checkout modified.
  Restore with `git checkout -- software/src/modules/ntp/timezones.*` if you want the committed table.
- `metadata.json` and assertion strings in the ELF contain the build machine's paths (upstream behaviour).
  Do not publish binaries if that matters to you.
- The build guard runs a native LittleFS/VFS acceptance test on the host first (needs `gcc`/`g++`).

## Verification build of this branch

Done once from a fresh `git clone` with a fresh SDK root, a fresh PlatformIO core directory and a fresh `.venv`.
The uv package cache was reused. Build-ID `2.13.6+6aeddbcc`, commit `cc2fdc18614657a`.

Compared with the build installed on the author's wallbox (`2.13.6+6aed7151`, source commit `b4b209b`, same firmware sources):
- All code and data sections have the same addresses and sizes, except `.flash.rodata` (−1008 B).
- The symbol name sets are identical.
- The only differing symbols are the 18 timezone tables and the embedded web UI, whose difference lies entirely in the timezone list (host tzdata 2026f vs 2026e).

Hashes are in the release notes and are not part of this repository.
