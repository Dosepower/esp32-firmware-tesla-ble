#!/usr/bin/env python3
"""Regression for the 2.14.0 Tesla boot crash in Mqtt::register_events().

With Bluetooth active the permanent IRAM arena can already be exhausted. The
MQTT timestamp table must keep IRAM as first choice, fall back to PSRAM/DRAM,
and never write through an unchecked null pointer.
"""
from pathlib import Path
import os, re, sys

source = Path(os.environ.get('TESLA_MQTT_SOURCE', Path(__file__).resolve().parents[2] / 'src/modules/mqtt/mqtt.cpp')).read_text()
body = source[source.index('void Mqtt::register_events()'):]
body = body[:body.index('network.on_network_connected')]
assert re.search(r'perm_new_array_prefer<micros_t>\(state_count,\s*IRAM,\s*PSRAM,\s*DRAM\)', body), 'IRAM-first fallback missing'
assert 'perm_new_array<micros_t>(state_count, IRAM)' not in body, 'unchecked IRAM-only allocation remains'
guard = body.index('state_last_send == nullptr')
assert guard < body.index('memset(this->state_last_send'), 'null guard must precede memset'
print('MQTT state timestamp IRAM fallback: PASS')
