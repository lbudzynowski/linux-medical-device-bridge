# Linux Medical Device Bridge v0.1.0-preview

First public experimental source edition.

- Reference deployment verified with real Omron HDP and Accu-Chek BLE devices, including routine measurement transfers to a private spreadsheet.
- BlueZ 5.85 channel-mode correction and regression harness.
- Local CSV collection, optional Google Sheets exporters, generic systemd templates, and installation documentation.
- Synthetic offline regression tests and independent source review.
- Original project materials: MIT. BlueZ patch and harness: GPL-2.0-or-later.

This is a prerelease, not an installable package or a clinically validated product. The generalized installation on a clean host, systemd/D-Bus permissions and live OAuth configuration have not been independently validated. See docs/installation.md and SECURITY.md before use.

The source archive includes only tracked public files. SHA256SUMS covers the uploaded source archive.
