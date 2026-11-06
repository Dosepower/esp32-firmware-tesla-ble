// Which existing WARP vehicle profiles the Tesla extension offers for selection.
// Pure functions only: no API access, no radio/save side effects.
//
// TESLA_EVCC_OUIS mirrors exactly the EVCCVendor::Tesla rows of the upstream
// firmware table evcc_vendor_ouis (src/modules/iso15118/common.cpp); the test
// test_tesla_selector_frontend.mjs fails on any drift. The table identifies the
// vendor of the vehicle's charging-communication controller (SLAC/PEV MAC). It
// is not a complete list of every Tesla: an unlisted prefix is "unknown", never
// "not a Tesla". Such a profile stays selectable only through explicit saved
// Tesla configuration or retained key evidence (see teslaProfileEligibility).
export const TESLA_EVCC_OUIS: readonly string[] = ["0C298F", "4CFCAA", "54F8F0", "90E643", "98ED5C", "D44F14", "DC4427"];

// The Tesla backend needs an exact EV MAC (no wildcard octets).
const EXACT_MAC = /^[0-9A-F]{2}(?::[0-9A-F]{2}){5}$/i;
// Same syntax gate as the explicit VIN search (17 characters, no I/O/Q).
const VIN = /^[A-HJ-NPR-Z0-9]{17}$/;

export function hasTeslaOui(mac: string) {
    if (typeof mac !== "string" || !EXACT_MAC.test(mac)) return false;
    return TESLA_EVCC_OUIS.indexOf(mac.slice(0, 8).replace(/:/g, "").toUpperCase()) >= 0;
}

function sameMac(a: string, b: string) {
    return typeof a === "string" && typeof b === "string" && EXACT_MAC.test(a) && a.toUpperCase() === b.toUpperCase();
}

interface WarpProfile { mac: string; }
interface SavedTesla { ev_index: number; ev_mac: string; vin: string; ble_address: string; discovery_revision: number; }
interface GuidanceRow { ev_index: number; paired: boolean; key_presence: string; }

export type TeslaEligibility = "" | "oui" | "configured" | "credential";

// Evidence order: firmware Tesla OUI of the profile MAC; otherwise an explicit
// saved Tesla configuration bound to this exact index and MAC (valid VIN or
// saved BLE assignment); otherwise backend key evidence for this index
// (paired / key present / cleanup required) so that Entkoppeln and key cleanup
// never become unreachable. Unknown or absent key evidence is not evidence.
export function teslaProfileEligibility(index: number, evs: readonly WarpProfile[] | undefined, saved: readonly SavedTesla[] | undefined,
                                        guidance: readonly GuidanceRow[] | undefined): TeslaEligibility {
    if (!Number.isInteger(index) || index < 0 || !evs || index >= evs.length) return "";
    const mac = evs[index]?.mac;
    if (hasTeslaOui(mac)) return "oui";
    if ((saved ?? []).some(e => e?.ev_index === index && sameMac(e.ev_mac, mac) &&
            (VIN.test(e.vin ?? "") || (!!e.ble_address && !!e.discovery_revision)))) return "configured";
    if ((guidance ?? []).some(r => r?.ev_index === index &&
            (r.paired === true || r.key_presence === "present" || r.key_presence === "cleanup"))) return "credential";
    return "";
}

// Original ev_index values (never renumbered), ascending.
export function teslaSelectableIndices(evs: readonly WarpProfile[] | undefined, saved: readonly SavedTesla[] | undefined,
                                       guidance: readonly GuidanceRow[] | undefined): number[] {
    const result: number[] = [];
    for (let i = 0; i < (evs?.length ?? 0); ++i)
        if (teslaProfileEligibility(i, evs, saved, guidance)) result.push(i);
    return result;
}
