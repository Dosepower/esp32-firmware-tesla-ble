/* esp32-firmware
 * Copyright (C) 2026 Olaf Lüke <olaf@tinkerforge.com>
 *
 * This library is free software; you can redistribute it and/or
 * modify it under the terms of the GNU Lesser General Public
 * License as published by the Free Software Foundation; either
 * version 2 of the License, or (at your option) any later version.
 *
 * This library is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU
 * Lesser General Public License for more details.
 *
 * You should have received a copy of the GNU Lesser General Public
 * License along with this library; if not, write to the
 * Free Software Foundation, Inc., 59 Temple Place - Suite 330,
 * Boston, MA 02111-1307, USA.
 */

#pragma once

#include <math.h>
#include <atomic>

#include "module.h"
#include "config.h"

#include "generated/module_available.h"

#if MODULE_METERS_ISO15118_AVAILABLE()
#include "modules/meters_iso15118/generated/ev_data_source.enum.h"
#else
enum class EVDataSource : uint8_t {
    API = 1
};
#endif

#define EV_MAC_ADDRESS_LENGTH 6
#define EV_MAC_STRING_LENGTH 17 // "AA:BB:CC:DD:EE:FF"
#define EV_MAX_EVS 16
#define EV_SEEN_MAC_COUNT 8

static constexpr float EV_DEFAULT_CHARGING_EFFICIENCY = 0.92f;
static constexpr float EV_DEFAULT_CAPACITY            = 60.0f;

static constexpr uint8_t EV_SOC_UNKNOWN = 255; // CM Protocol representation of an unknown SoC

struct EVSession {
    float soc = NAN;                      // Current SOC (%)
    float soc_initial = NAN;              // Initial SOC for estimation (%)
    float energy_at_soc_reading = 0.0f;   // Energy at last SOC reading (kWh)
    float capacity = EV_DEFAULT_CAPACITY; // Battery capacity (kWh)
    float charging_efficiency = EV_DEFAULT_CHARGING_EFFICIENCY;
    float power = NAN;                    // EV current power (W, only iso15118-20)
    bool capacity_from_ev = false;        // Capacity was reported by the EV itself (iso15118-20).
};

class Ev final : public IModule
{
public:
    void pre_setup() override;
    void setup() override;
    void register_urls() override;
    void register_events() override;

    int16_t get_user_id(const uint8_t mac[EV_MAC_ADDRESS_LENGTH]);
    void remove_user(uint8_t user_id);

    [[gnu::const]] static uint16_t capacity_to_dkwh(float capacity_kwh);
    [[gnu::const]] static uint8_t efficiency_to_pct(float efficiency);
    [[gnu::const]] static uint8_t soc_to_pct(float soc);

    void get_charge_parameters(const uint8_t mac[EV_MAC_ADDRESS_LENGTH], uint16_t *capacity_dkwh, uint8_t *efficiency_pct);

// Everything related to the locally connected EV  only exists on chargers.
#if MODULE_EVSE_COMMON_AVAILABLE()
    void on_ev_connected(const uint8_t mac[EV_MAC_ADDRESS_LENGTH], bool injected = false);
    void on_ev_disconnected();

    void set_soc(float soc); // Overwrites current and initial soc
    void update_estimated_soc();
    void session_updated(EVDataSource source); // Called after writing session fields.
    void add_seen_mac_address(const uint8_t mac[EV_MAC_ADDRESS_LENGTH], millis_t seen_at);

    void set_remote_charge_parameters(uint16_t capacity_dkwh, uint8_t efficiency_pct);
    bool is_ev_connected(const String &mac_str);

    int get_active_ev_index() const { return active_ev_index; }
    uint64_t get_session_generation() const { return session_generation; }
    bool session_exhausted() const { return session_generation_exhausted; }
    uint64_t get_active_ev_mac() const { return active_ev_mac; }
    // Thread-safe value snapshot. Never traverses mutable Config/String data.
    // Tesla identities require an exact existing profile, never a wildcard.
    uint64_t get_profile_mac(int index) const;
    struct LiveIdentity { uint64_t generation; int index; uint64_t mac; };
    LiveIdentity get_live_identity() const {
        for (unsigned tries = 0; tries < 2; ++tries) {
            const auto revision = live_revision.load();
            if (revision & 1) { continue; }
            LiveIdentity value{live_generation.load(), live_index.load(), live_mac.load()};
            if (revision == live_revision.load()) { return value; }
        }
        return {UINT64_MAX, -1, 0}; // Transition/contention is never authorization.
    }

    EVSession session;
#endif

private:
#if MODULE_EVSE_COMMON_AVAILABLE()
    void publish_profile_macs(const Config &update);
    void rebind_live_identity_after_config();
    std::atomic<uint32_t> profile_revision{0};
    std::atomic<uint64_t> profile_macs[EV_MAX_EVS]{};
    void publish_live_identity() {
        live_generation.store(session_generation);
        // Keep injected EV support for upstream charging/API use, but never
        // publish it as physical SLAC authority for Tesla pairing/actions.
        live_mac.store(active_ev_injected ? 0 : active_ev_mac);
        live_index.store(active_ev_injected ? -1 : active_ev_index);
        live_revision.fetch_add(1); // odd -> even, writer is the EV main task only.
    }
    std::atomic<uint32_t> live_revision{0};
    std::atomic<uint64_t> live_generation{0}, live_mac{0};
    std::atomic<int> live_index{-1};
#endif
    int find_matching_ev_index(const uint8_t mac[EV_MAC_ADDRESS_LENGTH]);

    ConfigRoot config;
    Config ev_config_prototype;

#if MODULE_EVSE_COMMON_AVAILABLE()
    float get_session_energy_kwh();
    void clear_session();

    ConfigRoot state;
    ConfigRoot inject_soc;
    ConfigRoot inject_ev;
    Config seen_macs_prototype;
    ConfigRoot seen_macs;
    Config auth_info;

    int active_ev_index = -1; // Index into config evs array, -1 = no match / unknown EV
    uint64_t session_generation = 0; // Invalidates asynchronous data after EV changes; never truncate at BLE boundaries.
    bool session_generation_exhausted = false;
    uint64_t active_ev_mac = 0;
    bool active_ev_injected = false;

    uint64_t soc_estimation_task = 0;
#endif
};

#include "generated/module_available_end.h"
