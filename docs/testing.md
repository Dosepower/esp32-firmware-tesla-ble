# Testing

All results below come from one test campaign on a fresh clone of this branch, using the SDK built from the pinned recipe (`docs/build.md`).
They are host tests: real production source compiled natively for Linux, with shims for ESP-IDF, FreeRTOS and the radio.
They cannot replace tests on a wallbox, in a vehicle or over the air.

## Environment

Run everything from `software/` after `docs/build.md`. The SDK root is the one passed to `tesla_sdk.py --root`.

```sh
export TMPDIR=/tmp
export TESLA_BLE_SDK_SOURCE_ROOT=$PWD/.pio/tesla-sdk
export TESLA_BLE_FRAMEWORK_LIBS=$TESLA_BLE_SDK_SOURCE_ROOT/builder/out/tools/esp32-arduino-libs
export TESLA_BLE_FRAMEWORK_CORE=$TESLA_BLE_SDK_SOURCE_ROOT/builder/components/arduino
export TESLA_CLASSIC_TEST_CORE=$TESLA_BLE_FRAMEWORK_CORE
export TESLA_BLE_SDK_POLICY=tesla-psram-first-nimble-single-link-init-v2
export TESLA_BLE_HOST_FRAMEWORK_SOURCE=$TESLA_BLE_SDK_SOURCE_ROOT/builder
export TESLA_BLE_HOST_IDF_SOURCE=$TESLA_BLE_SDK_SOURCE_ROOT/esp-idf-secure
export TESLA_BLE_HOST_MBEDTLS_SOURCE=$TESLA_BLE_HOST_IDF_SOURCE/components/mbedtls/mbedtls
export TESLA_HOST_ARDUINOJSON_SOURCE=$PWD/.pio/libdeps/warp4_tesla_ble_nimble_review/ArduinoJson
export TESLA_LATE_CBV2G_ROOT=$PWD/.pio/libdeps/warp4_tesla_ble_nimble_review/libcbv2g
export TESLA_CLEAN_TEST_OUT=$PWD/.pio/tesla-host TESLA_CLEAN_MBEDTLS_BUILD=$PWD/.pio/tesla-host/mbedtls
# pristine Arduino core for the Classic-memory comparison (public pinned commit)
mkdir -p .pio/arduino-pristine && git -C $TESLA_BLE_FRAMEWORK_CORE archive HEAD cores/esp32 | tar -x -C .pio/arduino-pristine
export TESLA_CLASSIC_TEST_UNPATCHED_CORE=$PWD/.pio/arduino-pristine/cores/esp32
```

## Commands and results

| Command | Normal | ASan/UBSan |
|---|---|---|
| `bash tests/tesla_vehicle/run_host_tests.sh [sanitize]` (all C++ host and cleanroom tests: protocol, crypto vectors, session, storage, queues, runtime, teardown, UI backend) | pass (138 s) | pass (241 s) |
| `python3 tests/tesla_vehicle/test_vin_binding.py [sanitize]` | pass | pass |
| `test_persisted_binding.py` | pass | pass |
| `test_multi_tesla.py` (several profiles, keys and sessions kept apart) | pass | pass |
| `test_nimble_module.py` (NimBLE lifecycle, out-of-memory, teardown) | pass | pass |
| `test_rx_burst.py` | pass | pass |
| `test_binding_persistence.py` | pass | pass |
| `test_nimble_att_client_only_requests.py` (`TESLA_ATT_SANITIZE=1`): real SDK `ble_att*.c`, red on the unpatched file | pass (3) | pass (3) |
| `.venv/bin/python tests/tesla_vehicle/run_upstream_tests.py` (Python and `.mjs` frontend tests) | 67 of 72 pass; see below | – |
| `test_classic_policy.py`, `test_classic_memory_release.py`, `test_secure_sdk.py` (9), `test_upstream_port.py` (4), `test_production_web_freshness.py` (2) | pass | – |
| `.venv/bin/python -m unittest discover -s tests/installer` | 61 tests, OK, 5 skipped (see below) | – |
| `tests.installer.test_xtensa_identity_integration` with `WARP4_TEST_XTENSA_CC`/`WARP4_TEST_ESPTOOL` set | pass | – |

The wrapper run counted 5 failures:

- `test_nimble_att_client_only_requests.py`: assumed a pristine SDK tree. Fixed in this branch; passes, see the table.
- `test_classic_policy.py`: needs `TESLA_CLASSIC_TEST_UNPATCHED_CORE`. Passes when it is set as above.
- `test_nimble_fresh_pipeline.py`: needs `TESLA_NIMBLE_V1_SDK_ROOT`, a retained earlier NimBLE SDK that is not public. **Not run.**
- `test_psram_first.py`: compares against the superseded official package `tf-esp-secure-20260922`. **Not run** in this campaign.
- `test_r13_sdk_off.py`: needs `.pio/libdeps/warp4` from a stock `warp4` build. **Not run.**

Installer-suite skips:
- 3 tests need downloaded registry archives (`TESLA_SDK_REGISTRY_ARCHIVES`).
- 1 test needs a retained older SDK package.
- 1 test, the Xtensa identity integration, needs local tool paths; it was run separately and passes, see above.

The firmware build itself also runs a native LittleFS/VFS fault test before compiling (`tools/tesla_vfs_acceptance.py`), and it passed.

## Not covered by these tests

- The upstream device test framework (`test_runner/`). It needs a real charger and was not run.
- Radio behaviour, WLAN coexistence, OTA transfer, runtime heap and stack usage, long-term operation.

On the author's wallbox (one WARP4, one Tesla) the installed source equivalent of this branch was confirmed for:
- Bluetooth autostart;
- pairing with the key card;
- a manual SoC request;
- an automatic SoC request after plug-in.

That build was `2.13.6+6aed7151`, with the same firmware sources; only build files, tests and docs changed since.
Automatic requests while charging and multiple vehicles are not yet confirmed on hardware. See `known-limitations.md`.
