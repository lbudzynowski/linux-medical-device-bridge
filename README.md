<h1 align="center">Linux Medical Device Bridge</h1>
<p align="center"><strong>Giving existing medical devices a second life on modern Linux.</strong></p>

<p align="center">
  <img alt="Ubuntu 26.04" src="https://img.shields.io/badge/Ubuntu-26.04-E95420?logo=ubuntu&amp;logoColor=white">
  <img alt="BlueZ 5.85" src="https://img.shields.io/badge/BlueZ-5.85-2474B5?logo=bluetooth&amp;logoColor=white">
  <img alt="Python 3" src="https://img.shields.io/badge/Python-3-3776AB?logo=python&amp;logoColor=white">
  <img alt="Physical interoperability verified" src="https://img.shields.io/badge/Device%20interoperability-verified-238636">
</p>

<p align="center"><a href="docs/protocols.md">Technical notes</a> · <a href="docs/README.pl.md">Polski</a> · <a href="SECURITY.md">Security &amp; privacy</a></p>

A community interoperability project connecting two Bluetooth medical devices directly to a Linux computer, without requiring a phone or a vendor cloud service for routine transfers.

## From a legacy Bluetooth failure to a working integration

The key discovery was a mismatch between Bluetooth mode enumerations in the BlueZ HDP stack. A two-line correction restored the tested legacy blood pressure monitor's data channel. A separate BLE receiver solved the glucose meter's connection issue by stopping its own discovery before connecting.

The result is a local-first, phone-independent collection pipeline. Fresh ordinary transfers from both devices were confirmed in December 2026; the generic public source distribution is still undergoing review.

## Devices

| Omron HEM-7081-IT | Accu-Chek Instant (972, mg/dL) |
| --- | --- |
| [Product photograph — Medaval](https://www.medaval.ie/images/devices/Omron/BP792IT.jpg) | [Product photograph — Medme](https://media.medme.pl/catalog/product/cache/9bb9d677791f8666003e194c8a94aeff/6/6/66b91d3e82740_291939_1b76.jpg) |
| Bluetooth Classic HDP / IEEE 11073 | Bluetooth LE Glucose Service (0x1808) |
| Fresh measurement transferred successfully | Stored and fresh measurements transferred successfully |

External photo references: [Medaval model page](https://www.medaval.ie/resources/EN/devices/Omron-BP792IT-HEM-7081-IT.html) and [Medme product page](https://www.medme.pl/produkt/accuchek-instant-glukometr-1-szt-291939). The photos are linked, not redistributed; their reuse licences have not been established. Other regional variants are not claimed to be compatible.

## Architecture

![Data pipelines from HDP and BLE devices to Linux, local CSV and optional Google Sheets](docs/architecture.svg)

Both receivers persist records locally before attempting a spreadsheet export. Separate systemd path units and retry timers drive the optional Google Sheets integration, using OAuth `drive.file` for an explicitly selected workbook. No public webhook or third-party relay is needed.

## The BlueZ discovery

A legacy HDP connection could be established but failed channel-configuration validation. In the tested BlueZ 5.85 code, `check_channel_conf()` in `profiles/health/hdp.c` compared the returned kernel L2CAP mode to a different enumeration. Comparing against the kernel mode constants instead resolved the observed problem.

![Two different mode enumerations and the fix](docs/bluez-modes.svg)

See [technical notes](docs/protocols.md) for the HDP and BLE formats, the historical SPP investigation and the limits of the evidence.

![IEEE 11073 SFLOAT bit layout](docs/sfloat.svg)

### Historical alternative protocol

![Historical SPP GMD record](docs/spp-record.svg)

This layout documents the earlier SPP investigation, not the deployed HDP receiver. The 16-bit systolic field occupies bytes 11–12.

## Validation and limitations

- Tested on Ubuntu 26.04, amd64, using BlueZ 5.85 with the HDP correction.
- Both device-to-local-storage-to-spreadsheet paths were demonstrated with real devices.
- The HDP receiver supports the observed custom configuration and report format; this is not a universal IEEE 11073 implementation.
- Clean installation on a second system and whole-host restart have not been independently demonstrated.
- This is a data interoperability project, not a medical device, clinical validation, diagnostic tool or therapy recommendation. Verify readings against the device display. Do not rely on this software for alarms or treatment decisions.

## Publication status

Public technical documentation and diagrams are available. The generalized source, synthetic regression tests, systemd templates and installation guide are being reviewed privately for publication. No public installable release or CI badge is claimed yet. No personal measurements, device identifiers, private infrastructure details, credentials, proprietary APKs or raw captures are included.

Device names belong to their respective owners; this independent project is not affiliated with or endorsed by the manufacturers.
