---
doc_id: "PLC_2/block/FC_Demo_Valves"
doc_type: "block"
title: "FC_Demo_Valves FC310"
cpu: "PLC_2"
cpu_model: "6ES7 516-3AN02-0AB0"
tia_project: "SAMPLE_Project"
project_version: "2026.10-r3"
project_last_modified: "2026-10-09T18:55:02Z"
project_export_time: "2026-10-09T19:42:10Z"
tia_version: "V19"
block_name: "FC_Demo_Valves"
block_number: 310
block_type: "FC"
block_language: "LAD"
block_version: "1.0"
tag_table: null
export_timestamp: "2026-11-30T12:00:05.0000000Z"
export_timestamp_source: "xml:DocumentInfo/Created"
source_path: "PLC_2/Program blocks/Valves/FC_Demo_Valves.xml"
source_sha256: "a378d27f8d98f072f232dae0ba1112ef97f91b25ed796d177c815759a6fa4e89"
source_content_sha256: "36102abd3af42c3265ab2767f6373e9fcb4d0cf0dfe9c8e8792db453d93bc72d"
generator: "tia2md 0.7.0"
knowledge_class: "Retrieved"
provenance_note: "Static offline TIA export; not live plant state."
memory_layout: "Optimized"
network_ids:
  - "FC_Demo_Valves#N1"
  - "FC_Demo_Valves#N2"
  - "FC_Demo_Valves#N3"
  - "FC_Demo_Valves#N4"
  - "FC_Demo_Valves#N5"
  - "FC_Demo_Valves#N6"
---

# FC 310 "FC_Demo_Valves" (LAD) - CPU PLC_2

<a id="fc-demo-valves"></a>

- **Block:** FC 310 `FC_Demo_Valves`  
- **CPU:** PLC_2 (6ES7 516-3AN02-0AB0)  
- **Language:** LAD; **Version:** 1.0; **Author:** SAMPLE; **Family:** Valves  
- **Memory layout:** Optimized  
- **TIA project:** SAMPLE_Project (project version 2026.10-r3, TIA V19)  
- **Title:** Demo valves  

> Cite: doc_id `PLC_2/block/FC_Demo_Valves`, source `PLC_2/Program blocks/Valves/FC_Demo_Valves.xml` content-sha256 `36102abd3af4`, block version 1.0, exported 2026-11-30T12:00:05.0000000Z

**Block comment:** SAMPLE: runs two valve instances; S5 timer and math examples in STL.

## FC 310 "FC_Demo_Valves" @ CPU PLC_2 - Interface

<a id="fc-demo-valves-interface"></a>

| Section | Name | Datatype | Start value | Comment |
|---|---|---|---|---|
| Temp | Tmp | Real |  |  |

> Cite: doc_id `PLC_2/block/FC_Demo_Valves`, section `interface`, source `PLC_2/Program blocks/Valves/FC_Demo_Valves.xml` content-sha256 `36102abd3af4`, block version 1.0, exported 2026-11-30T12:00:05.0000000Z

## FC 310 "FC_Demo_Valves" @ CPU PLC_2 - Network 1: Valve 1

<a id="fc-demo-valves-n1"></a>

- **Network ID:** `FC_Demo_Valves#N1` (full: `PLC_2/block/FC_Demo_Valves#N1`)  
- **Block:** FC 310 `FC_Demo_Valves`, CPU `PLC_2`, language LAD  
- **Network title:** Valve 1  
- **Network comment:** Runs FB_Demo_Valve with instance Valve1_DB.

Logic (decoded LAD parts; pin = connected operands):

```text
CALL FB "FB_Demo_Valve"[3] instance "Valve1_DB": Is_Open = "Demo_Valve1_Open_Lamp"; Open_Cmd = "Demo_Valve1_Open_PB"
```

Operands in this network:

| Operand | Access | How | Address | Datatype | Comment |
|---|---|---|---|---|---|
| Demo_Valve1_Open_PB | R | call_input:FB_Demo_Valve.Open_Cmd | %I5.0 | Bool | Demo valve 1 open pushbutton |
| Demo_Valve1_Open_Lamp | W | call_output:FB_Demo_Valve.Is_Open | %Q9.0 | Bool | Demo valve 1 open lamp |

> Cite: doc_id `PLC_2/block/FC_Demo_Valves`, network `FC_Demo_Valves#N1`, source `PLC_2/Program blocks/Valves/FC_Demo_Valves.xml` content-sha256 `36102abd3af4`, block version 1.0, exported 2026-11-30T12:00:05.0000000Z

## FC 310 "FC_Demo_Valves" @ CPU PLC_2 - Network 2: Valve 2

<a id="fc-demo-valves-n2"></a>

- **Network ID:** `FC_Demo_Valves#N2` (full: `PLC_2/block/FC_Demo_Valves#N2`)  
- **Block:** FC 310 `FC_Demo_Valves`, CPU `PLC_2`, language LAD  
- **Network title:** Valve 2  
- **Network comment:** Runs FB_Demo_Valve with instance Valve2_DB.

Logic (decoded LAD parts; pin = connected operands):

```text
CALL FB "FB_Demo_Valve"[15] instance "Valve2_DB": Is_Open = "Demo_Valve2_Open_Lamp"; Open_Cmd = "Demo_Valve2_Open_PB"
```

Operands in this network:

| Operand | Access | How | Address | Datatype | Comment |
|---|---|---|---|---|---|
| Demo_Valve2_Open_PB | R | call_input:FB_Demo_Valve.Open_Cmd | %I5.1 | Bool | Demo valve 2 open pushbutton |
| Demo_Valve2_Open_Lamp | W | call_output:FB_Demo_Valve.Is_Open | %Q9.1 | Bool | Demo valve 2 open lamp |

> Cite: doc_id `PLC_2/block/FC_Demo_Valves`, network `FC_Demo_Valves#N2`, source `PLC_2/Program blocks/Valves/FC_Demo_Valves.xml` content-sha256 `36102abd3af4`, block version 1.0, exported 2026-11-30T12:00:05.0000000Z

## FC 310 "FC_Demo_Valves" @ CPU PLC_2 - Network 3: Close all

<a id="fc-demo-valves-n3"></a>

- **Network ID:** `FC_Demo_Valves#N3` (full: `PLC_2/block/FC_Demo_Valves#N3`)  
- **Block:** FC 310 `FC_Demo_Valves`, CPU `PLC_2`, language LAD  
- **Network title:** Close all  
- **Network comment:** Close-all pushbutton writes the instance input directly.

Logic (decoded LAD parts; pin = connected operands):

```text
Contact NO[26]: in = <power rail>; operand = "Demo_Valve_Close_All"
Coil[30]: in = Contact NO[26].out; operand = "Valve1_DB".Close_Cmd
```

Operands in this network:

| Operand | Access | How | Address | Datatype | Comment |
|---|---|---|---|---|---|
| Demo_Valve_Close_All | R | contact:Contact | %I5.2 | Bool | Demo close-all pushbutton |
| Valve1_DB.Close_Cmd | W | coil:Coil | "Valve1_DB".Close_Cmd (optimized, symbolic only) | Bool | Close command |

> Cite: doc_id `PLC_2/block/FC_Demo_Valves`, network `FC_Demo_Valves#N3`, source `PLC_2/Program blocks/Valves/FC_Demo_Valves.xml` content-sha256 `36102abd3af4`, block version 1.0, exported 2026-11-30T12:00:05.0000000Z

## FC 310 "FC_Demo_Valves" @ CPU PLC_2 - Network 4: Valve 2 travel done

<a id="fc-demo-valves-n4"></a>

- **Network ID:** `FC_Demo_Valves#N4` (full: `PLC_2/block/FC_Demo_Valves#N4`)  
- **Block:** FC 310 `FC_Demo_Valves`, CPU `PLC_2`, language LAD  
- **Network title:** Valve 2 travel done  
- **Network comment:** Reads a member of the multi-instance timer in the instance DB.

Logic (decoded LAD parts; pin = connected operands):

```text
Contact NO[39]: in = <power rail>; operand = "Valve2_DB".Travel_Timer.Q
Coil[43]: in = Contact NO[39].out; operand = "Demo_Valve2_Travel_Done"
```

Operands in this network:

| Operand | Access | How | Address | Datatype | Comment |
|---|---|---|---|---|---|
| Valve2_DB.Travel_Timer.Q | R | contact:Contact | "Valve2_DB".Travel_Timer.Q (optimized, symbolic only) | Bool |  |
| Demo_Valve2_Travel_Done | W | coil:Coil | %M40.0 | Bool | Demo valve 2 travel done |

> Cite: doc_id `PLC_2/block/FC_Demo_Valves`, network `FC_Demo_Valves#N4`, source `PLC_2/Program blocks/Valves/FC_Demo_Valves.xml` content-sha256 `36102abd3af4`, block version 1.0, exported 2026-11-30T12:00:05.0000000Z

## FC 310 "FC_Demo_Valves" @ CPU PLC_2 - Network 5: S5 timers, counters, math

<a id="fc-demo-valves-n5"></a>

- **Network ID:** `FC_Demo_Valves#N5` (full: `PLC_2/block/FC_Demo_Valves#N5`)  
- **Block:** FC 310 `FC_Demo_Valves`, CPU `PLC_2`, language STL  
- **Network title:** S5 timers, counters, math  
- **Network comment:** SAMPLE STL: S5 timers, counter, math, OPN, periphery.

_Note:_ STL decoded by tia2md 0.7.0 (observed TIA Portal V19 Openness XML format; indirect/constant operands UNVERIFIED); the source XML is authoritative. Internal TIA token names shown as standard mnemonics: `OPEN_DB` = `OPN`, `OffDelay` = `SF`, `OnDelay` = `SD`.

```stl
A "Demo_Valve1_Open_PB" [I 5.0]
L S5T#3S
SD "Demo_T_Travel" [T 326]
A "Demo_T_Travel" [T 326]
= "Demo_Valve2_Travel_Done" [M 40.0]
A "Demo_Valve_Close_All"
SF %T1001
L "Demo_C_Parts" [C 12]
L "Demo_Flow_Raw" [PIW 920]
T "Demo_Flow_Out" [PQW 920]
L "Demo_Angle" [MD 44]
COS
SIN
ASIN
TAN
ACOS
ATAN
SQR
SQRT
EXP
LN
ABS
T "Demo_Result" [MD 48]
OPN "Valve1_DB" [DB 301]
OPN %DB302
```

Operands in this network:

| Operand | Access | How | Address | Datatype | Comment |
|---|---|---|---|---|---|
| Demo_Valve1_Open_PB | R | stl:A | %I5.0 | Bool | Demo valve 1 open pushbutton |
| Demo_T_Travel | RW | stl:OnDelay (SD), stl:A | %T326 | Timer | Demo S5 travel timer |
| Demo_Valve2_Travel_Done | W | stl:= | %M40.0 | Bool | Demo valve 2 travel done |
| Demo_Valve_Close_All | R | stl:A | %I5.2 | Bool | Demo close-all pushbutton |
| Demo_C_Parts | R | stl:L | %C12 | Counter | Demo S5 parts counter |
| Demo_Flow_Raw | R | stl:L | %IW920:P | Word | Demo flow raw value (periphery) |
| Demo_Flow_Out | W | stl:T | %QW920:P | Word | Demo flow output (periphery) |
| Demo_Angle | R | stl:L | %MD44 | Real | Demo angle, rad |
| Demo_Result | W | stl:T | %MD48 | Real | Demo math result |
| Valve1_DB | R | stl:OPEN_DB (OPN) | "Valve1_DB" (optimized, symbolic only) | DB | SAMPLE instance DB of FB_Demo_Valve. |

> Cite: doc_id `PLC_2/block/FC_Demo_Valves`, network `FC_Demo_Valves#N5`, source `PLC_2/Program blocks/Valves/FC_Demo_Valves.xml` content-sha256 `36102abd3af4`, block version 1.0, exported 2026-11-30T12:00:05.0000000Z

## FC 310 "FC_Demo_Valves" @ CPU PLC_2 - Network 6: (untitled)

<a id="fc-demo-valves-n6"></a>

- **Network ID:** `FC_Demo_Valves#N6` (full: `PLC_2/block/FC_Demo_Valves#N6`)  
- **Block:** FC 310 `FC_Demo_Valves`, CPU `PLC_2`, language LAD  
- **Network title:** (untitled)  
- **Network comment:** (none)

> Cite: doc_id `PLC_2/block/FC_Demo_Valves`, network `FC_Demo_Valves#N6`, source `PLC_2/Program blocks/Valves/FC_Demo_Valves.xml` content-sha256 `36102abd3af4`, block version 1.0, exported 2026-11-30T12:00:05.0000000Z
