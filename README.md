# WARP Tesla BLE (Experimental)

Experimenteller Fork der [Tinkerforge-Firmware `esp32-firmware`](https://github.com/Tinkerforge/esp32-firmware) für die **WARP4-Wallbox**.
Er liest den Ladezustand (SoC) eines Tesla lokal über Bluetooth Low Energy, ohne Cloud.

> **Experimentell, nicht von Tinkerforge unterstützt, keine stabile Version.**
> Nutzung auf eigene Verantwortung. Bei Problemen mit dieser Firmware bitte nicht den Tinkerforge-Support fragen,
> sondern hier ein Issue öffnen. Die Original-Firmware lässt sich über den normalen Update-Weg wieder installieren.

Die Übersicht des Original-Repositorys steht unverändert in [README.rst](README.rst).
Fork-Repository: `https://github.com/Dosepower/esp32-firmware-tesla-ble` (Link wird bei Veröffentlichung geprüft).

## Was es kann

- Tesla-Profile direkt unter **Fahrzeuge**; mehrere Teslas mit getrennten VINs, Schlüsseln und Bindungen.
- Ablauf: Fahrzeug per VIN suchen → übernehmen → mit Schlüsselkarte im Auto koppeln → SoC abrufen.
- Technische Bluetooth-Seite unter **Schnittstellen**. Ist Bluetooth dort eingeschaltet, startet es nach jedem Neustart automatisch.
- SoC-Abfrage:
  - manuell per Knopf;
  - automatisch einmal nach dem Anstecken;
  - automatisch während des Ladens im einstellbaren Intervall pro Profil (300–3600 s, Standard 300 s).
  - Bei Ladepause oder Ladeende wird nicht weiter abgefragt.
- Laden bleibt unabhängig: Bluetooth, Kopplung oder SoC-Fehler starten oder blockieren keine normale AC-Ladung.
- Ein Tesla wird über das Ladekabel nicht in den ISO-15118-SoC-Weg geschickt (nur SLAC). Andere Fahrzeuge verhalten sich wie im Original.

## Was getestet ist – und was nicht

Am Gerät des Autors (eine WARP4, ein Tesla). Gemessen wurde mit der installierten Version `2.13.6+6aed7151`, intern „C3“ genannt.
Das ist der Quellstand dieses Forks vor den reinen Build- und Doku-Commits, siehe [docs/testing.md](docs/testing.md).

- Bestätigt:
  - Bluetooth-Autostart.
  - Neue Kopplung mit Schlüsselkarte.
  - SoC-Abfrage manuell und automatisch nach dem Anstecken (Wert 70 %).
- Noch nicht am Gerät bestätigt:
  - automatische Abfrage **während des Ladens** (implementiert und per Host-Test geprüft);
  - Langzeitbetrieb;
  - WLAN-Betrieb unter Last;
  - mehrere Fahrzeuge im Wechsel.
- Freier interner Speicher nach der Fahrzeugabfrage: 23.964 Byte frei, größter Block 23.540 Byte, Minimum seit Start 5.624 Byte.
  - Das liegt **unter** der Tinkerforge-Empfehlung: mindestens 50 KiB frei und 8 KiB größter Block bei aktivem mDNS und MQTT.
  - Siehe [docs/known-limitations.md](docs/known-limitations.md).

## Änderungen gegenüber dem Original (Kurzfassung)

Basis ist der Tinkerforge-Tag `warp4-2.14.0` (`36e7147d5`). Die oben beschriebenen Wallbox-Messwerte stammen aus dem Vorgänger und sind keine Hardware-Freigabe für 2.14.0.
13 Originaldateien sind geändert, alles andere ist neu, keine Originaldatei ist entfernt.
Details mit Tests stehen in [docs/changes-from-upstream.md](docs/changes-from-upstream.md).

| Was | Problem | Änderung | Nutzen | Nachteil / offen |
|---|---|---|---|---|
| `malloc.h` | Bei vollem Speicherbereich schrieb `make_permanent` über einen NULL-Zeiger (echter Absturz belegt) | Leeres Ergebnis statt Absturz | Kein Bootabsturz | Aufrufer muss reagieren (nur `api.cpp`) |
| `api.cpp` | Durch die Tesla-Befehle kann der IRAM-Bereich der Befehlstabelle voll werden | Erst IRAM wie original, nur bei Mangel PSRAM | Original-Platzierung im Normalfall | Am Gerät nicht protokolliert, welcher Weg genutzt wird |
| `ev.h/.cpp` | Der Tesla-Task braucht das angesteckte Profil, ohne Konfiguration aus anderem Task zu lesen; Profil speichern sperrte bis zum Abstecken | Abgesicherte Momentaufnahme von Profil und MAC; gleiche Sitzung bleibt nach dem Speichern gültig | Kein Datenrennen, kein Neu-Anstecken | ~110 Zeilen im EV-Modul |
| `iso15118/*` | Tesla im PLC-SoC-Weg kann normales Laden verhindern | Tesla nur SLAC; dazu zwei Robustheitskorrekturen (Protokollanzahl, leere Nutzlast) | Tesla lädt normal; andere Autos unverändert | Die zwei Korrekturen gelten für alle Fahrzeuge |
| Enum, `ev/main.tsx` | Tesla-SoC und Tesla-Abschnitt brauchen einen Platz | Wert `Tesla`; Einhängepunkt unter Fahrzeuge | Kein eigenes Menü | – |
| `pio_hooks.py` | Veraltete Web-Oberfläche konnte eingebaut werden | Prüfung vor dem Bündeln | Keine alte UI im Image | Nur Build |
| SDK-Patch 0009 | Reservierter DRAM-Bereich überlappt Bluetooth-ROM-Daten | Reservierung nur ohne Bluetooth | Keine Überlappung | 6.432 Byte Reserve entfallen |
| SDK | Das Herstellerpaket ist nicht öffentlich nachbaubar | Eigenes SDK aus öffentlich gepinnten Quellen; NimBLE statt Bluedroid; NimBLE-Patch für saubere Fehlerantworten und Speicherfehler | Nachvollziehbar, Bluetooth möglich | Kein offizielles Paket; **globale** Einstellung `ALWAYSINTERNAL=0` (siehe unten) |

Bewusst **unverändert**:
- Update- und Signaturpfad (`firmware_update.cpp`, `prepare.py`)
- MQTT
- Webserver
- Coredump
- `esp32_common`
- Partitionen, Bootloader, Secure Boot, Flash-Verschlüsselung

Die Firmware ist ein **unsignierter Eigenbau**, wie jede selbst gebaute Firmware. Das Update-Menü fragt deshalb nach einer Bestätigung.

## Wichtigste Einschränkungen

- `CONFIG_SPIRAM_MALLOC_ALWAYSINTERNAL=0` gilt für die ganze Firmware, nicht nur für Tesla.
  Kleine Speicheranforderungen landen bevorzugt im langsameren PSRAM. Ein Cache-off-Audit und ein A/B-Vergleich fehlen.
- Die Speicherreserve liegt unter der Herstellerempfehlung (siehe oben).
- Einmal beobachtet, Ursache nicht geklärt, nicht behoben:
  - Netzwerkmeldung `getpeername failed with errno 128`;
  - Warnungen zu `factory_data` (Partition nicht eingebunden, SKU leer).
- Kein Pairing, kein Wecken und keine Suche durch bloßes Öffnen der Seite oder Speichern.

Mehr dazu in [docs/known-limitations.md](docs/known-limitations.md).

## Bauen

Kurz: SDK aus gepinnten Quellen bauen, dann `pio run -e warp4_tesla_ble_nimble_review`.
Das Ergebnis liegt in `software/build/`. Die genauen Befehle stehen in [docs/build.md](docs/build.md), die Tests in [docs/testing.md](docs/testing.md).

## Lizenz und Herkunft

- Firmware: wie das Original, siehe `software/LICENSE`.
- `software/lib/TeslaBLEClean`: Apache-2.0, abgeleitet aus Teslas offiziellem `teslamotors/vehicle-command` (Commit `a4b43c1e`), siehe `NOTICE` und `PROVENANCE.md`.
- Kein offizielles Tesla- oder Tinkerforge-Produkt.
