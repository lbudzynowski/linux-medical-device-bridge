# Linux Medical Device Bridge

**Giving existing medical devices a second life on modern Linux.**

A community interoperability project connecting two Bluetooth medical devices directly to a Linux computer, without requiring a phone or a vendor cloud service for routine transfers.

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

## Validation and limitations

- Tested on Ubuntu 26.04, amd64, using BlueZ 5.85 with the HDP correction.
- Both device-to-local-storage-to-spreadsheet paths were demonstrated with real devices.
- The HDP receiver supports the observed custom configuration and report format; this is not a universal IEEE 11073 implementation.
- Clean installation on a second system and whole-host restart have not been independently demonstrated.
- This is a data interoperability project, not a medical device, clinical validation, diagnostic tool or therapy recommendation. Verify readings against the device display. Do not rely on this software for alarms or treatment decisions.

## Publication status

Initial public technical documentation. General-purpose installation scripts, source distribution and licensing review are separate release steps. No personal measurements, device identifiers, private infrastructure details, credentials, proprietary APKs or raw captures are included.

Device names belong to their respective owners; this independent project is not affiliated with or endorsed by the manufacturers.
