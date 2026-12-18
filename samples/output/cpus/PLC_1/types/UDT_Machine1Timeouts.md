---
doc_id: "PLC_1/udt/UDT_Machine1Timeouts"
doc_type: "udt"
title: "PLC data type UDT_Machine1Timeouts"
cpu: "PLC_1"
cpu_model: "6ES7 518-4AP00-0AB0"
tia_project: "SAMPLE_Project"
project_version: "2026.10-r3"
project_last_modified: "2026-10-09T18:55:02Z"
project_export_time: "2026-10-09T19:42:10Z"
tia_version: "V19"
block_name: "UDT_Machine1Timeouts"
block_number: null
block_type: "UDT"
block_language: null
block_version: null
tag_table: null
export_timestamp: "2026-10-09T19:42:11.9000000Z"
export_timestamp_source: "xml:DocumentInfo/Created"
source_path: "PLC_1/PLC data types/Machine1/UDT_Machine1Timeouts.xml"
source_sha256: "b753d77e79bc9bb9cbcdaf80162866fb1c776faf3abda20ca554ac57dd5627bf"
source_content_sha256: "3b3db5c14ceb5502dac593d94752ab6e63c77cbc8893aab2f1250a7f915abc1b"
generator: "tia2md 0.7.0"
knowledge_class: "Retrieved"
provenance_note: "Static offline TIA export; not live plant state."
member_count: 4
used_by:
  - "PLC_1/block/DB_Machine1"
  - "PLC_1/block/DB_Machine1Recipe"
---

# PLC data type (UDT) "UDT_Machine1Timeouts" - CPU PLC_1

<a id="udt-machine1timeouts"></a>

- **UDT:** `UDT_Machine1Timeouts`  
- **CPU:** PLC_1  
- **Version:** n/a; **Author:** n/a; **Family:** n/a  
- **TIA project:** SAMPLE_Project (project version 2026.10-r3, TIA V19)  
- **Title:** Machine 1 timeouts  

> Cite: doc_id `PLC_1/udt/UDT_Machine1Timeouts`, source `PLC_1/PLC data types/Machine1/UDT_Machine1Timeouts.xml` content-sha256 `3b3db5c14ceb`, exported 2026-10-09T19:42:11.9000000Z

**UDT comment:** SAMPLE: machine 1 sequence timeouts.

## UDT "UDT_Machine1Timeouts" @ CPU PLC_1 - Members

| Member | Datatype | Start value | Comment |
|---|---|---|---|
| Home_Timeout_ms | DInt | 5000 | Max time for knife to return home |
| Cut_Timeout_ms | DInt | 2000 | Max time for cut stroke |
| Limits | Struct |  | Plausibility limits |
| Limits.Min_Speed_mpm | Int | 5 | Below this speed the watchdog is suppressed |

> Cite: doc_id `PLC_1/udt/UDT_Machine1Timeouts`, section `members`, source `PLC_1/PLC data types/Machine1/UDT_Machine1Timeouts.xml` content-sha256 `3b3db5c14ceb`, exported 2026-10-09T19:42:11.9000000Z

## UDT "UDT_Machine1Timeouts" @ CPU PLC_1 - Used by

| Used in | Kind | Member | Section |
|---|---|---|---|
| [DB_Machine1](../blocks/DB_Machine1.md) | DB 212 | Timeouts | Static |
| [DB_Machine1Recipe](../blocks/DB_Machine1Recipe.md) | DB 213 | Active | Static |

> Cite: doc_id `PLC_1/udt/UDT_Machine1Timeouts`, section `used_by`, source `PLC_1/PLC data types/Machine1/UDT_Machine1Timeouts.xml` content-sha256 `3b3db5c14ceb`, exported 2026-10-09T19:42:11.9000000Z
