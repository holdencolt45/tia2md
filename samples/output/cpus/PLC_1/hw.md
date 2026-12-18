---
doc_id: "PLC_1/hw"
doc_type: "hardware"
title: "Hardware PLC_1"
cpu: "PLC_1"
cpu_model: "6ES7 518-4AP00-0AB0"
tia_project: "SAMPLE_Project"
project_version: "2026.10-r3"
project_last_modified: "2026-10-09T18:55:02Z"
project_export_time: "2026-10-09T19:42:10Z"
device: "Station_1"
device_item: "PLC_1"
firmware_version: "V3.1"
io_systems:
  - "PROFINET IO-System IO_1 (100)"
subnets:
  - "PN/IE_1"
  - "PN/IE_PLANT"
io_devices:
  - "ET200SP_1"
  - "Machine1_Drive"
peer_devices:
  - "HMI_1"
export_timestamp: "2026-10-09T19:42:20Z"
export_timestamp_source: "hardware.json:exported_utc"
source_path: "hardware.json"
source_sha256: "0e680e33b84761452eb287c939cae625fe450f02147c4a8af9b6bbe6fb717e36"
source_content_sha256: "1c7608e4dd54a8c86cb30427b829d189f231111e2a4ef1b9c1b738c92a05bbf3"
generator: "tia2md 0.7.0"
knowledge_class: "Retrieved"
provenance_note: "Configured hardware from the offline TIA project; not live network state."
---

# Hardware - CPU PLC_1 (device Station_1)

> Cite: doc_id `PLC_1/hw`, source `hardware.json` content-sha256 `1c7608e4dd54`, exported 2026-10-09T19:42:20Z

## Hardware PLC_1 - CPU

| Field | Value |
|---|---|
| CPU (PLC software) | PLC_1 |
| Device | Station_1 |
| Device item | PLC_1 |
| Order number | 6ES7 518-4AP00-0AB0 |
| Firmware | V3.1 |
| Device type | System:Device.S71500 |
| IO systems (controller) | PROFINET IO-System IO_1 (100) |
| Subnets | PN/IE_1, PN/IE_PLANT |

> Cite: doc_id `PLC_1/hw`, source `hardware.json` content-sha256 `1c7608e4dd54`, exported 2026-10-09T19:42:20Z, section `cpu`

## Hardware PLC_1 - Network interfaces

| Device | Item | Interface | IP address | Subnet mask | PROFINET name | Subnet | IO system |
|---|---|---|---|---|---|---|---|
| Station_1 | PROFINET interface_1 | Ethernet | 10.20.30.10 | 255.255.255.0 | plc-1 | PN/IE_1 | PROFINET IO-System IO_1 (100) (controller) |
| Station_1 | PROFINET interface_2 | Ethernet | 192.168.50.10 | 255.255.255.0 | plc-1-x2 | PN/IE_PLANT |  |

> Cite: doc_id `PLC_1/hw`, source `hardware.json` content-sha256 `1c7608e4dd54`, exported 2026-10-09T19:42:20Z, section `network interfaces`

## Hardware PLC_1 - Modules

| Device | Item | Position | Order number | Firmware | Classification |
|---|---|---|---|---|---|
| Station_1 | PLC_1 | 1 | 6ES7 518-4AP00-0AB0 | V3.1 | CPU |
| Station_1 | DI 32x24VDC HF_1 | 2 | 6ES7 521-1BL00-0AB0 | V2.2 | None |
| Station_1 | DQ 32x24VDC/0.5A HF_1 | 3 | 6ES7 522-1BL01-0AB0 | V1.1 | None |

> Cite: doc_id `PLC_1/hw`, source `hardware.json` content-sha256 `1c7608e4dd54`, exported 2026-10-09T19:42:20Z, section `modules`

## Hardware PLC_1 - IO devices (on this CPU's IO systems)

| Device | Item | Interface | IP address | Subnet mask | PROFINET name | Subnet | IO system |
|---|---|---|---|---|---|---|---|
| ET200SP_1 | PROFINET interface | Ethernet | 10.20.30.21 | 255.255.255.0 | et200sp-1 | PN/IE_1 | PROFINET IO-System IO_1 (100) (device) |
| Machine1_Drive | PROFINET interface | Ethernet | 10.20.30.31 | 255.255.255.0 | machine1-drive | PN/IE_1 | PROFINET IO-System IO_1 (100) (device) |

> Cite: doc_id `PLC_1/hw`, source `hardware.json` content-sha256 `1c7608e4dd54`, exported 2026-10-09T19:42:20Z, section `io devices (on this cpu's io systems)`

## Hardware PLC_1 - IO device modules

| Device | Item | Position | Order number | Firmware | Classification |
|---|---|---|---|---|---|
| ET200SP_1 | IM155-6PN HF | 0 | 6ES7 155-6AU01-0CN0 | V4.2 | None |
| ET200SP_1 | DI 16x24VDC ST_1 | 1 | 6ES7 131-6BH01-0BA0 | V2.0 | None |
| Machine1_Drive | CU320-2 PN | 0 | 6SL3040-1MA01-0AA0 | V5.2 | None |

> Cite: doc_id `PLC_1/hw`, source `hardware.json` content-sha256 `1c7608e4dd54`, exported 2026-10-09T19:42:20Z, section `io device modules`

## Hardware PLC_1 - Other devices on the same subnets

| Device | Item | Interface | IP address | Subnet mask | PROFINET name | Subnet | IO system |
|---|---|---|---|---|---|---|---|
| HMI_1 | PROFINET interface | Ethernet | 192.168.50.40 | 255.255.255.0 | hmi-1 (auto) | PN/IE_PLANT |  |

> Cite: doc_id `PLC_1/hw`, source `hardware.json` content-sha256 `1c7608e4dd54`, exported 2026-10-09T19:42:20Z, section `other devices on the same subnets`
