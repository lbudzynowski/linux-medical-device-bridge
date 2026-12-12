<!-- SPDX-License-Identifier: MIT -->

# Installation and validation (release candidate)

This is the generic adaptation of two independently working device-to-CSV pipelines. **Not an in-place upgrade:** the new CSV headers, accounts and paths differ. Prefer a separate clean host. On a host already running another collector, stop and back up existing services and private CSVs/ledgers before planning a migration. Do not start both against the same adapter or state paths, overwrite existing unit files, or reuse an old CSV with a new header. A migration tool is not provided. The adaptation has not yet been deployed on a clean host. Do not treat it as a medical alarm or a clinical decision system. Keep using the device display and established medical care.

## Requirements

Ubuntu 26.04 amd64 was the reference platform. Python 3, distribution packages python3-dbus and python3-gi, BlueZ, systemd and a Bluetooth adapter supporting the device's transport. For the optional Sheets export, python3-google-auth and python3-requests. Omron requires a BlueZ build exposing the HealthManager1 API. Accu-Chek requires BLE/GATT, not the HDP patch.

## Offline validation

Install the test dependencies python3-google-auth and python3-requests in advance (or google-auth and requests in a dedicated virtual environment). From the repository root, without hardware, cloud credentials, network access, or sudo:
```sh
(cd omron-hdp && python3 test_receiver.py && python3 -m unittest test_sheets_push)
(cd accu-chek-ble && python3 -m unittest test_accu test_pipeline test_glucose_sheets)
```
Only generated fixtures are used. The BlueZ regression harness takes the path to a matching upstream source tree and before/after, compiles the actual extracted function against synthetic socket options and checks ten conditions. Run before/after on clean source, never on a production host.
```sh
python3 bluez/test-hdp-mode.py /path/to/bluez-source before
# apply the patch only to the matching reviewed source tree
python3 bluez/test-hdp-mode.py /path/to/bluez-source after
```

## BlueZ correction

Use the distribution's supported build and packaging procedure; check source version and patch compatibility first. The patch targets two enum comparisons in BlueZ 5.85 builds that include HDP. Upstream subsequently removed the Health plugin ([commit](https://github.com/bluez/bluez/commit/e2551c5b9809605b402b47d1c8c3b922c9d2acca)); this patch does not add HDP to versions without it. It is not a precompiled package or a universal fix. Do not downgrade security updates to obtain the old plugin. Retain a supported rollback path, check other Bluetooth devices, and do not weaken D-Bus or pairing policy.

## Local receivers

The service templates are examples, not an automatic installation script. Create a dedicated least-privilege system user named medicalbridge (or adapt every service consistently to your chosen account). Install reviewed Python files root-owned, readable but not writable by the service user, under /usr/local/lib/medical-bridge/{omron-hdp,accu-chek-ble}. Review BlueZ D-Bus access for this account; do not grant unrestricted root or global Bluetooth privileges. Program directories should be root:root 0755, Python files root:root 0644. The service account needs read access to the configured address file, not write access. For example, on a fresh host with a dedicated medicalbridge group, use root:medicalbridge 0750 for /etc/accu-glucose and root:medicalbridge 0640 for its address file. Existing state must not be changed recursively. Use systemd StateDirectory as supplied by the templates, or equivalent private 0700 directories owned by that account. The Omron receiver expects exactly one paired, bonded, unblocked HEM-7081-IT with a powered adapter. Pair the correct owned device using its manufacturer instructions and verify device selection. For the Accu-Chek, locally store the exact bonded device address in /etc/accu-glucose/address (root-owned, group-readable only by the service account, mode 0640). Do not commit this file or enter the pairing PIN in a script. The meter may retain only one pairing; changing that association may disconnect another receiver. The receiver requests only the latest stored measurement, which can be a fresh reading. It does not import the meter's full history or retrieve an arbitrary older reading.

Before starting a receiver, an authorized local administrator can verify basic visibility and exact device selection without publishing any output:

```sh
sudo -u medicalbridge busctl --system call org.bluez / org.freedesktop.DBus.ObjectManager GetManagedObjects >/dev/null
sudo -u medicalbridge /usr/bin/python3 /usr/local/lib/medical-bridge/omron-hdp/receiver.py --check
sudo -u medicalbridge /usr/bin/python3 /usr/local/lib/medical-bridge/accu-chek-ble/glucose_receive.py --check
```

Run only the check for the device being installed. These checks do not prove permission for active operations or autostart. If denied, inspect the distribution-specific BlueZ D-Bus policy; do not add a blanket allow rule or run the receiver as root.

Review and install only the receiver unit(s) you need, then use systemctl daemon-reload and start the chosen unit(s). Enable autostart only after reviewing the local output and confirming a normal transfer. Stop and disable only the relevant units to roll back; do not delete CSVs or bonds. Local files: /var/lib/omron-hdp/measurements.csv and /var/lib/accu-glucose/measurements.csv. Keep them private. Validate a normal reading against the device; do not create extra measurements solely to test software.

## Optional Google Sheets

Local collection does not require Google. If choosing export, use a dedicated private workbook explicitly selected through Google Picker with an authorized-user OAuth credential limited to drive.file. This project does not ship a Google Cloud project, API key, credential or working OAuth enrollment helper. Use a new, dedicated OAuth client and authorized-user credential, not an existing credential with broader grants. Request only [`https://www.googleapis.com/auth/drive.file`](https://developers.google.com/workspace/drive/api/guides/api-specific-auth#choose-scopes) and inspect the actual granted scope returned by the OAuth authorization/token flow before saving the credential. Reject missing or additional scopes; do not reuse an earlier broad grant or enable incremental authorization that combines it with earlier grants. Passing scopes to google.auth.default() alone does not narrow or prove the existing grant. Use Google's documented native app and Picker flow to authorize only the selected workbook; verify access before installation. Store the credential root-only at /etc/medical-bridge/google.json (0600), pass it via systemd LoadCredential, and never broaden scope simply to make the export work. The sample environment file requires your workbook and numeric tab IDs. The drive.file OAuth scope authorizes access to the **whole selected workbook**, not one worksheet; the exporter enforces the specific tab ID/name and header. Use a dedicated workbook, with distinct tab IDs and the first row frozen in each tab. Use these exact headers, in order (one cell per value). Glucose requires 2–20,005 grid rows and at least four columns; Blood pressure requires 2–100,000 grid rows and at least eight columns. Keep adequate spare capacity: inserts are bounded and can be refused before writing.

| Tab | Header cells |
| --- | --- |
| Blood pressure | Device time · Omron; Received · host; Received · UTC; Device person ID; Systolic (mmHg); Diastolic (mmHg); Mean (mmHg); Pulse (bpm) |
| Glucose | Device time · Accu-Chek; Received · host; Received · UTC; Glucose (mg/dL) |

Before enabling exporters, check the selected workbook with a transient service (after installing the reviewed files and setting the root-only configuration). These are example commands for an authorized local administrator on a clean host, not commands to run automatically:

```sh
sudo systemd-run --wait --collect --pipe -p User=medicalbridge -p EnvironmentFile=/etc/medical-bridge/sheets.env -p LoadCredential=google.json:/etc/medical-bridge/google.json -E 'GOOGLE_APPLICATION_CREDENTIALS=%d/google.json' /usr/bin/python3 /usr/local/lib/medical-bridge/omron-hdp/sheets_push.py --check
sudo systemd-run --wait --collect --pipe -p User=medicalbridge -p EnvironmentFile=/etc/medical-bridge/sheets.env -p LoadCredential=google.json:/etc/medical-bridge/google.json -E 'GOOGLE_APPLICATION_CREDENTIALS=%d/google.json' /usr/bin/python3 /usr/local/lib/medical-bridge/accu-chek-ble/glucose_sheets.py --check
```

The check modes perform metadata/header reads without requiring a CSV. Review the command syntax for the installed systemd version and do not enable export if a check fails. Do not put adjacent notes in either tab. Blood pressure export sorts A:H independently, and deleted rows may reappear. Accu-Chek keeps a local confirmation ledger. Keep CSVs and ledgers together in encrypted backups, not Git. Do not enable a competing importer. Review the systemd .path and .timer units and verify the check mode before enabling automatic export. If the check or readback fails, leave the CSV local and investigate. No public webhook or third-party relay is required.

## Privacy and support

No real readings, device IDs, addresses, tokens, pairing keys, private links, captures or proprietary binaries in public issues. Submit only synthetic fixtures or carefully redacted metadata. Clinical accuracy and compatibility beyond the tested devices are unverified.
