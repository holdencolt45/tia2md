---
doc_id: "PLC_2/block/FC_Machine2_Perm"
doc_type: "block"
title: "FC_Machine2_Perm FC120"
cpu: "PLC_2"
cpu_model: "6ES7 516-3AN02-0AB0"
tia_project: "SAMPLE_Project"
project_version: "2026.10-r3"
project_last_modified: "2026-10-09T18:55:02Z"
project_export_time: "2026-10-09T19:42:10Z"
tia_version: "V19"
block_name: "FC_Machine2_Perm"
block_number: 120
block_type: "FC"
block_language: "LAD"
block_version: "0.9"
tag_table: null
export_timestamp: "2026-10-09T20:05:41.0000000Z"
export_timestamp_source: "xml:DocumentInfo/Created"
source_path: "PLC_2/Program blocks/FC_Machine2_Perm.xml"
source_sha256: "cda8d487dcf87410cbe480f7a296afc2e4e7254d01a337e2b8ba31e94dd618c0"
source_content_sha256: "f1b9d228159a04d5d48914c1ba25b121ec20499b3c1e16e8a1693a55cd5e6329"
generator: "tia2md 0.7.0"
knowledge_class: "Retrieved"
provenance_note: "Static offline TIA export; not live plant state."
memory_layout: "Optimized"
network_ids:
  - "FC_Machine2_Perm#N1"
---

# FC 120 "FC_Machine2_Perm" (LAD) - CPU PLC_2

<a id="fc-machine2-perm"></a>

- **Block:** FC 120 `FC_Machine2_Perm`  
- **CPU:** PLC_2 (6ES7 516-3AN02-0AB0)  
- **Language:** LAD; **Version:** 0.9; **Author:** SAMPLE; **Family:** Machine2  
- **Memory layout:** Optimized  
- **TIA project:** SAMPLE_Project (project version 2026.10-r3, TIA V19)  
- **Title:** Machine 2 permissives  

> Cite: doc_id `PLC_2/block/FC_Machine2_Perm`, source `PLC_2/Program blocks/FC_Machine2_Perm.xml` content-sha256 `f1b9d228159a`, block version 0.9, exported 2026-10-09T20:05:41.0000000Z

**Block comment:** SAMPLE machine 2 permissive.

## FC 120 "FC_Machine2_Perm" @ CPU PLC_2 - Network 1: Machine 2 run permissive

<a id="fc-machine2-perm-n1"></a>

- **Network ID:** `FC_Machine2_Perm#N1` (full: `PLC_2/block/FC_Machine2_Perm#N1`)  
- **Block:** FC 120 `FC_Machine2_Perm`, CPU `PLC_2`, language LAD  
- **Network title:** Machine 2 run permissive  
- **Network comment:** Line run permissive comes from the line master CPU (not part of this export).

Logic (decoded LAD parts; pin = connected operands):

```text
Contact NO[2]: in = <power rail>; operand = "Machine2_Ready"
Contact NO[6]: in = Contact NO[2].out; operand = "Line_Run_Perm"
Coil[10]: in = Contact NO[6].out; operand = "Machine2_Perm_Out"
```

Operands in this network:

| Operand | Access | How | Address | Datatype | Comment |
|---|---|---|---|---|---|
| Machine2_Ready | R | contact:Contact | %I4.0 | Bool | Machine 2 drive ready |
| "Line_Run_Perm" | R | contact:Contact | unresolved (not in export) | | |
| Machine2_Perm_Out | W | coil:Coil | %Q8.0 | Bool | Machine 2 run permissive output |

> Cite: doc_id `PLC_2/block/FC_Machine2_Perm`, network `FC_Machine2_Perm#N1`, source `PLC_2/Program blocks/FC_Machine2_Perm.xml` content-sha256 `f1b9d228159a`, block version 0.9, exported 2026-10-09T20:05:41.0000000Z
