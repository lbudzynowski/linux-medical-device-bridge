# Security and privacy

This project concerns device interoperability and local data collection, not medical diagnosis, alarms, or treatment decisions. Physical transfer verification is not clinical validation.

## Reporting vulnerabilities

Use GitHub's private vulnerability reporting feature if available, or contact the maintainer privately through the public profile. Do not put secrets or personal data in a public issue.

Never attach real measurements, raw Bluetooth captures, Bluetooth pairing keys, PINs, serial numbers, device addresses, local usernames, private URLs, OAuth credentials, or spreadsheet identifiers. Use generated fixtures and redacted metadata.

## Deployment boundaries

- Pair only devices that you own or are authorized to manage.
- Preserve Bluetooth authentication and the host's supported security updates. Never downgrade BlueZ solely for this project.
- Treat CSV files and confirmation ledgers as sensitive health information; restrict access and use encrypted backups.
- Local collection does not require Google. Optional export should authorize only the owner-selected workbook via OAuth drive.file, use private credentials and keep the spreadsheet private.
- Do not use competing importers against the same table.
- Validate a normal reading against the physical device. No availability, clinical accuracy or compatibility beyond the documented devices is guaranteed.
