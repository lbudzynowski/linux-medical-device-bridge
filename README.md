<h1 align="center">Linux Medical Device Bridge</h1>
<p align="center"><strong>Giving existing medical devices a second life on modern Linux.</strong></p>

<p align="center">
  <img alt="Ubuntu 26.04" src="https://img.shields.io/badge/Ubuntu-26.04-E95420?logo=ubuntu&amp;logoColor=white">
  <img alt="BlueZ 5.85" src="https://img.shields.io/badge/BlueZ-5.85-2474B5?logo=bluetooth&amp;logoColor=white">
  <img alt="Python 3" src="https://img.shields.io/badge/Python-3-3776AB?logo=python&amp;logoColor=white">
  <a href="https://github.com/lbudzynowski/linux-medical-device-bridge/releases/tag/v0.1.0-preview"><img alt="Source preview" src="https://img.shields.io/badge/release-v0.1.0--preview-orange"></a>
  <a href="https://github.com/lbudzynowski/linux-medical-device-bridge/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/lbudzynowski/linux-medical-device-bridge/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Physical interoperability verified" src="https://img.shields.io/badge/Device%20interoperability-verified-238636">
</p>

<p align="center"><a href="https://github.com/lbudzynowski/linux-medical-device-bridge/releases/tag/v0.1.0-preview">Download source release</a> · <a href="docs/installation.md">Installation &amp; tests</a> · <a href="docs/protocols.md">Technical notes</a> · <a href="docs/README.pl.md">Polski</a> · <a href="SECURITY.md">Security &amp; privacy</a></p>

A community interoperability project connecting two Bluetooth medical devices directly to a Linux computer, without requiring a phone or a vendor cloud service for routine transfers.

## From a legacy Bluetooth failure to a working integration

The key discovery was a mismatch between Bluetooth mode enumerations in the BlueZ HDP stack. A two-line correction restored the tested legacy blood pressure monitor's data channel. A separate BLE receiver solved the glucose meter's connection issue by stopping its own discovery before connecting.

The result is a local-first, phone-independent collection pipeline. Fresh ordinary transfers from both devices were confirmed in December 2026, including independently checked entries in the production spreadsheet. The generalized source is now public as an experimental preview.

## Devices

| Omron HEM-7081-IT | Accu-Chek Instant (972, mg/dL) |
| --- | --- |
| [Product photograph — Medaval](https://www.medaval.ie/images/devices/Omron/BP792IT.jpg) | [Product photograph — Medme](https://media.medme.pl/catalog/product/cache/9bb9d677791f8666003e194c8a94aeff/6/6/66b91d3e82740_291939_1b76.jpg) |
| Bluetooth Classic HDP / IEEE 11073 | Bluetooth LE Glucose Service (0x1808) |
| Fresh measurement transferred successfully | Latest stored reading transferred successfully (including a fresh reading); no full-history import |

External photo references: [Medaval model page](https://www.medaval.ie/resources/EN/devices/Omron-BP792IT-HEM-7081-IT.html) and [Medme product page](https://www.medme.pl/produkt/accuchek-instant-glukometr-1-szt-291939). The photos are linked, not redistributed; their reuse licences have not been established. Other regional variants are not claimed to be compatible.

## Architecture

![Data pipelines from HDP and BLE devices to Linux, local CSV and optional Google Sheets](docs/architecture.svg)

Both receivers persist records locally before attempting a spreadsheet export. Separate systemd path units and retry timers drive the optional Google Sheets integration, using OAuth `drive.file` for an explicitly selected workbook. No public webhook or third-party relay is needed.

## The BlueZ discovery

A legacy HDP connection could be established but failed channel-configuration validation. In the tested BlueZ 5.85 code, `check_channel_conf()` in `profiles/health/hdp.c` compared the returned kernel L2CAP mode to a different enumeration. Comparing against the kernel mode constants instead resolved the observed problem. Upstream subsequently removed the Health plugin ([commit](https://github.com/bluez/bluez/commit/e2551c5b9809605b402b47d1c8c3b922c9d2acca)); this patch targets BlueZ 5.85 with HDP support, not current versions without HDP. Do not downgrade security updates to obtain the old plugin.

![Two different mode enumerations and the fix](docs/bluez-modes.svg)

See [technical notes](docs/protocols.md) for the HDP and BLE formats, the historical SPP investigation and the limits of the evidence.

![IEEE 11073 SFLOAT bit layout](docs/sfloat.svg)

### Historical alternative protocol

![Historical SPP GMD record](docs/spp-record.svg)

This layout documents the earlier SPP investigation, not the deployed HDP receiver. The 16-bit systolic field occupies bytes 11–12.

## Validation and limitations

| Scope | Status |
| --- | --- |
| Reference production deployment (Ubuntu 26.04 amd64) | Verified |
| Physical Omron HDP and Accu-Chek BLE interoperability in the reference deployment | Verified |
| Fresh end-to-end transfers to a private spreadsheet | Verified, December 2026 |
| Patched BlueZ component on a second computer | Installed and tested (owner-confirmed) |
| Public source preview: isolated offline regression tests | Passed |
| Clean-host installation, systemd/D-Bus permissions and whole-host restart of the public adaptation | Not yet verified |

Offline verification covered the Omron session scenario, 6 Omron exporter tests, 16 Accu-Chek tests and 10 BlueZ harness cases both before and after the patch (20 checks). The patch applies cleanly to the tested BlueZ 5.85 source. Tests used generated fixtures and mocked Google responses; no live Google OAuth validation of the public adaptation is claimed.
- The HDP receiver supports the observed custom configuration and report format; this is not a universal IEEE 11073 implementation.
- Clean installation on a second system and whole-host restart have not been independently demonstrated.
- This is a data interoperability project, not a medical device, clinical validation, diagnostic tool or therapy recommendation. Verify readings against the device display. Do not rely on this software for alarms or treatment decisions.

## Publication status

**v0.1.0-preview — experimental source edition.** The reviewed source, synthetic tests, [manual installation guide](docs/installation.md), [BlueZ correction](bluez/bluez-5.85-hdp-mode.patch), generic systemd templates and optional spreadsheet exporters are available in this repository. The [source archive and SHA-256 checksums](https://github.com/lbudzynowski/linux-medical-device-bridge/releases/tag/v0.1.0-preview) are available as a GitHub prerelease. [Public CI and release automation passed](https://github.com/lbudzynowski/linux-medical-device-bridge/actions/runs/48989139781). No installable binary package or automatic installer is claimed. This is not an in-place upgrade of an existing deployment. No personal measurements, device identifiers, private infrastructure details, credentials, proprietary APKs or raw captures are included.

## License

Original project code and documentation: [MIT](LICENSES/MIT.txt). The BlueZ patch and regression harness: [GPL-2.0-or-later](LICENSES/GPL-2.0-or-later.txt). See [licensing and provenance](LICENSES/PROVENANCE.md).

Device names belong to their respective owners; this independent project is not affiliated with or endorsed by the manufacturers.
