---
doc_id: "PLC_2/block/FB_Demo_Valve"
doc_type: "block"
title: "FB_Demo_Valve FB300"
cpu: "PLC_2"
cpu_model: "6ES7 516-3AN02-0AB0"
tia_project: "SAMPLE_Project"
project_version: "2026.10-r3"
project_last_modified: "2026-10-09T18:55:02Z"
project_export_time: "2026-10-09T19:42:10Z"
tia_version: "V19"
block_name: "FB_Demo_Valve"
block_number: 300
block_type: "FB"
block_language: "LAD"
block_version: "1.0"
tag_table: null
export_timestamp: "2026-11-30T12:00:01.0000000Z"
export_timestamp_source: "xml:DocumentInfo/Created"
source_path: "PLC_2/Program blocks/Valves/FB_Demo_Valve.xml"
source_sha256: "ed786618ba2526b1d98ad74c8f9e5b20b2c183379d19527eccd96093745d6612"
source_content_sha256: "7dc0ffaf146dd4f96274fbbabce2ab2b90df48fdd3853b8f36069b905652bad0"
generator: "tia2md 0.7.0"
knowledge_class: "Retrieved"
provenance_note: "Static offline TIA export; not live plant state."
memory_layout: "Optimized"
network_ids:
  - "FB_Demo_Valve#N1"
  - "FB_Demo_Valve#N2"
---

# FB 300 "FB_Demo_Valve" (LAD) - CPU PLC_2

<a id="fb-demo-valve"></a>

- **Block:** FB 300 `FB_Demo_Valve`  
- **CPU:** PLC_2 (6ES7 516-3AN02-0AB0)  
- **Language:** LAD; **Version:** 1.0; **Author:** SAMPLE; **Family:** Valves  
- **Memory layout:** Optimized  
- **TIA project:** SAMPLE_Project (project version 2026.10-r3, TIA V19)  
- **Title:** Demo valve  

> Cite: doc_id `PLC_2/block/FB_Demo_Valve`, source `PLC_2/Program blocks/Valves/FB_Demo_Valve.xml` content-sha256 `7dc0ffaf146d`, block version 1.0, exported 2026-11-30T12:00:01.0000000Z

**Block comment:** SAMPLE: generic valve with travel-time monitor.

## FB 300 "FB_Demo_Valve" @ CPU PLC_2 - Interface

<a id="fb-demo-valve-interface"></a>

| Section | Name | Datatype | Start value | Comment |
|---|---|---|---|---|
| Input | Open_Cmd | Bool |  | Open command |
| Input | Close_Cmd | Bool |  | Close command |
| Output | Is_Open | Bool |  | Valve is open |
| Output | Fault | Bool |  | Travel fault |
| Static | Travel_Timer | TON_TIME |  | Travel time monitor |
| Static | Travel_ms | DInt | 3000 | Allowed travel time, ms |
| Temp | Tmp_Open | Bool |  |  |
| Constant | Max_Retries | Int | 3 |  |

> Cite: doc_id `PLC_2/block/FB_Demo_Valve`, section `interface`, source `PLC_2/Program blocks/Valves/FB_Demo_Valve.xml` content-sha256 `7dc0ffaf146d`, block version 1.0, exported 2026-11-30T12:00:01.0000000Z

## FB 300 "FB_Demo_Valve" @ CPU PLC_2 - Network 1: Travel monitor

<a id="fb-demo-valve-n1"></a>

- **Network ID:** `FB_Demo_Valve#N1` (full: `PLC_2/block/FB_Demo_Valve#N1`)  
- **Block:** FB 300 `FB_Demo_Valve`, CPU `PLC_2`, language LAD  
- **Network title:** Travel monitor  
- **Network comment:** IEC on-delay timer (multi-instance) confirms the valve opened.

Logic (decoded LAD parts; pin = connected operands):

```text
Contact NO[1]: in = <power rail>; operand = #Open_Cmd
TON[3]: IN = Contact NO[1].out; PT = T#3S (Time); Q = #Is_Open
```

Operands in this network:

| Operand | Access | How | Address | Datatype | Comment |
|---|---|---|---|---|---|
| #Open_Cmd | R | contact:Contact | local | | |
| #Is_Open | W | box_output:TON.Q | local | | |

> Cite: doc_id `PLC_2/block/FB_Demo_Valve`, network `FB_Demo_Valve#N1`, source `PLC_2/Program blocks/Valves/FB_Demo_Valve.xml` content-sha256 `7dc0ffaf146d`, block version 1.0, exported 2026-11-30T12:00:01.0000000Z

## FB 300 "FB_Demo_Valve" @ CPU PLC_2 - Network 2: Travel fault

<a id="fb-demo-valve-n2"></a>

- **Network ID:** `FB_Demo_Valve#N2` (full: `PLC_2/block/FB_Demo_Valve#N2`)  
- **Block:** FB 300 `FB_Demo_Valve`, CPU `PLC_2`, language LAD  
- **Network title:** Travel fault  
- **Network comment:** Close command while not open raises the fault output.

Logic (decoded LAD parts; pin = connected operands):

```text
Contact NO[21]: in = <power rail>; operand = #Close_Cmd
Contact NC[25]: in = Contact NO[21].out; operand (negated) = #Is_Open
Coil[29]: in = Contact NC[25].out; operand = #Fault
```

Operands in this network:

| Operand | Access | How | Address | Datatype | Comment |
|---|---|---|---|---|---|
| #Close_Cmd | R | contact:Contact | local | | |
| #Is_Open | R | contact:Contact | local | | |
| #Fault | W | coil:Coil | local | | |

> Cite: doc_id `PLC_2/block/FB_Demo_Valve`, network `FB_Demo_Valve#N2`, source `PLC_2/Program blocks/Valves/FB_Demo_Valve.xml` content-sha256 `7dc0ffaf146d`, block version 1.0, exported 2026-11-30T12:00:01.0000000Z
