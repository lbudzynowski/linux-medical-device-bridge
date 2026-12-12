# Technical notes

## 1. Working Omron HDP path

The tested HEM-7081-IT uses Bluetooth Classic Health Device Profile (HDP) in the working Linux deployment. A BlueZ HealthManager1 sink is registered with data type `0x1007`. The receiver accepts a reliable channel from the paired, bonded, selected device. The payload is IEEE 11073 MDER (big-endian), not the historical SPP byte stream.

The tested fix is confined to the comparison in `profiles/health/hdp.c:check_channel_conf()` in BlueZ 5.85:

```diff
- if (mode != BT_IO_MODE_ERTM)
+ if (mode != L2CAP_MODE_ERTM)
- if (mode != BT_IO_MODE_STREAMING)
+ if (mode != L2CAP_MODE_STREAMING)
```

These are two separate comparisons, shown together for clarity, not an apply-ready patch. The returned BR/EDR L2CAP modes are ERTM (0x03) and Streaming (0x04). See [BlueZ btio source](https://kernel.googlesource.com/pub/scm/bluetooth/bluez.git/+/refs/tags/5.85/btio/btio.c) and [HDP source](https://kernel.googlesource.com/pub/scm/bluetooth/bluez.git/+/refs/tags/5.85/profiles/health/hdp.c). Upstream subsequently removed the Health plugin ([commit](https://github.com/bluez/bluez/commit/e2551c5b9809605b402b47d1c8c3b922c9d2acca)). This patch applies only to BlueZ 5.85 with HDP support; it does not restore the plugin in versions without it. Do not downgrade security updates or disable authentication to reproduce this result.

```mermaid
sequenceDiagram
    participant D as Omron
    participant H as Linux HDP sink
    participant C as Local CSV
    D->>H: HDP reliable channel (after UPLOAD)
    D->>H: AARQ 0xe200 (configuration 0x4000)
    H-->>D: AARE 0xe300
    D->>H: PRST 0xe700 / configuration event 0x0d1c
    H-->>D: Configuration response
    D->>H: PRST 0xe700 / measurement event 0x0d1f
    H->>C: Validate and persist complete record(s)
    Note over D,H: No measurement ACK or clock write in tested receiver
```

The implementation validates the configuration object's unit and attribute layout, learns metric handles, checks length and timestamp consistency, rejects nonnumeric mandatory values and persists the record locally. It accepts the observed custom configuration ID 0x4000 and multiperson fixed report 0x0d1f; other configurations are not claimed to work. A normal release before a report is handled separately.

### Observation value layout

Offsets below are relative to the observation value, not the complete APDU or an HCI packet.

| Blood pressure observation | Bytes | Meaning |
|---|---:|---|
| 0–1 | 2 | Compound metric count (3) |
| 2–3 | 2 | Compound value length (6) |
| 4–5 | 2 | Systolic SFLOAT |
| 6–7 | 2 | Diastolic SFLOAT |
| 8–9 | 2 | Mean pressure SFLOAT |
| 10–17 | 8 | Absolute timestamp, BCD |

Pulse observation: 2-byte SFLOAT followed by an 8-byte BCD timestamp. No actual measurements are included.

![SFLOAT bit fields](sfloat.svg)

The exponent and mantissa are signed two's-complement fields. Exclude reserved SFLOAT words 0x07fe, 0x07ff, 0x0800, 0x0801 and 0x0802 before interpreting numeric values.

## 2. Working Accu-Chek Instant BLE path

The tested mg/dL variant uses standard BLE Glucose service 0x1808, Glucose Measurement characteristic 0x2a18 and Record Access Control Point (RACP) 0x2a52. Resolve characteristics within that service, not an unrelated vendor service with similar UUIDs.

```mermaid
sequenceDiagram
    participant M as Meter
    participant L as Linux BLE receiver
    participant C as Local CSV
    L->>L: Detect paired meter; stop own discovery
    L->>M: Connect and resolve Glucose service
    L->>M: Subscribe to measurement and RACP responses
    L->>M: Request last stored record via RACP
    M-->>L: Glucose Measurement notification
    M-->>L: RACP response
    L->>C: Validate and persist record
    L->>L: Resume discovery
```

Stopping the receiver's own scan before connecting resolved the observed connection failure. No firmware modification, clock write or history deletion is required. The implementation requests only the most recent stored record, not full history or an arbitrary older record, and is limited to the tested units and record format.

BLE Glucose uses little-endian fields and SFLOAT concentration. The mg/dL conversion in the tested path is concentration in kg/L multiplied by 100,000. Measurements flagged as mol/L are rejected rather than silently misinterpreted. The optional time-offset field and sensor status change the payload layout. See [Bluetooth SIG Glucose Service](https://www.bluetooth.com/specifications/specs/glucose-service-1-0/).

## 3. Historical SPP investigation (not the deployed receiver)

An earlier working reference transfer to a mobile receiver used Classic SPP/RFCOMM (UUID 0x1101), with a dynamically advertised channel. The following layout describes an observed 18-byte GMD response from that alternative protocol, cross-checked against the application decoder. It is not a vendor specification and is unrelated to the HDP observation layout above.

![Historical SPP GMD record](spp-record.svg)

The systolic field is two bytes, not one. Byte 17 was observed to equal the XOR of bytes 2 through 16. Unknown fields remain unidentified. The timestamp year 0xff marks an invalid slot. Do not confuse the historical SPP registration or transfer-completion commands with the production HDP protocol; their device-side effects were not fully established.

## 4. Local storage and optional spreadsheet export

Both receivers keep local CSV files with restricted access. Independent path-triggered exporters and retry timers allow delivery to an explicitly selected spreadsheet when connectivity is available. The tested implementation uses a restricted OAuth drive.file credential delivered to the service by systemd credentials. Never include a real credential, workbook identifier, Bluetooth address, pairing PIN, serial number, or patient data in issue reports. Use synthetic fixtures only.

This document reports interoperability observations, not clinical accuracy or certification. No public raw Bluetooth trace or proprietary mobile application binary is distributed.
