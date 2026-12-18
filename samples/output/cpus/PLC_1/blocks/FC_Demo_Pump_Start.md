---
doc_id: "PLC_1/block/FC_Demo_Pump_Start"
doc_type: "block"
title: "FC_Demo_Pump_Start FC900"
cpu: "PLC_1"
cpu_model: "6ES7 518-4AP00-0AB0"
tia_project: "SAMPLE_Project"
project_version: "2026.10-r3"
project_last_modified: "2026-10-09T18:55:02Z"
project_export_time: "2026-10-09T19:42:10Z"
tia_version: "V19"
block_name: "FC_Demo_Pump_Start"
block_number: 900
block_type: "FC"
block_language: "STL"
block_version: "0.1"
tag_table: null
export_timestamp: "2026-10-09T19:42:12.5000000Z"
export_timestamp_source: "xml:DocumentInfo/Created"
source_path: "PLC_1/Program blocks/Demo/FC_Demo_Pump_Start.xml"
source_sha256: "f44ad405c20c4c1095e42b8b37ce4ce9d68dcbef53d921ae508be64645eae334"
source_content_sha256: "d12607a7541c59ae4ba20be336413d7a680359ae7075ec201bb9c105b3b52276"
generator: "tia2md 0.7.0"
knowledge_class: "Retrieved"
provenance_note: "Static offline TIA export; not live plant state."
memory_layout: "Optimized"
network_ids:
  - "FC_Demo_Pump_Start#N1"
  - "FC_Demo_Pump_Start#N2"
  - "FC_Demo_Pump_Start#N3"
  - "FC_Demo_Pump_Start#N4"
---

# FC 900 "FC_Demo_Pump_Start" (STL) - CPU PLC_1

<a id="fc-demo-pump-start"></a>

- **Block:** FC 900 `FC_Demo_Pump_Start`  
- **CPU:** PLC_1 (6ES7 518-4AP00-0AB0)  
- **Language:** STL; **Version:** 0.1; **Author:** SAMPLE; **Family:** Demo  
- **Memory layout:** Optimized  
- **TIA project:** SAMPLE_Project (project version 2026.10-r3, TIA V19)  
- **Title:** Demo pump start (mixed LAD/SCL/STL)  

> Cite: doc_id `PLC_1/block/FC_Demo_Pump_Start`, source `PLC_1/Program blocks/Demo/FC_Demo_Pump_Start.xml` content-sha256 `d12607a7541c`, block version 0.1, exported 2026-10-09T19:42:12.5000000Z

**Block comment:** SAMPLE mixed-language block; STL shape UNVERIFIED.

## FC 900 "FC_Demo_Pump_Start" @ CPU PLC_1 - Interface

<a id="fc-demo-pump-start-interface"></a>

| Section | Name | Datatype | Start value | Comment |
|---|---|---|---|---|
| Input | Reset | Bool |  | Fault reset |
| Output | Run_Confirmed | Bool |  | Run confirmed |
| Temp | Run_Edge | Bool |  | Edge memory |
| Temp | Speed_Ref | Real |  |  |
| Temp | Speed_Max | Real |  |  |
| Temp | Mode | Int |  |  |
| InOut | Pump | Struct |  | Demo pump data |
| InOut | Pump.Cmd | Struct |  |  |
| InOut | Pump.Cmd.Start | Bool |  |  |
| InOut | Pump.Sts | Struct |  |  |
| InOut | Pump.Sts.Running | Struct |  |  |
| InOut | Pump.Sts.Running.Bit | Bool |  |  |

> Cite: doc_id `PLC_1/block/FC_Demo_Pump_Start`, section `interface`, source `PLC_1/Program blocks/Demo/FC_Demo_Pump_Start.xml` content-sha256 `d12607a7541c`, block version 0.1, exported 2026-10-09T19:42:12.5000000Z

## FC 900 "FC_Demo_Pump_Start" @ CPU PLC_1 - Network 1: Demo pump start/stop latch

<a id="fc-demo-pump-start-n1"></a>

- **Network ID:** `FC_Demo_Pump_Start#N1` (full: `PLC_1/block/FC_Demo_Pump_Start#N1`)  
- **Block:** FC 900 `FC_Demo_Pump_Start`, CPU `PLC_1`, language STL  
- **Network title:** Demo pump start/stop latch  
- **Network comment:** SAMPLE STL: seal-in start/stop.

_Note:_ STL decoded by tia2md 0.7.0 (observed TIA Portal V19 Openness XML format; indirect/constant operands UNVERIFIED); the source XML is authoritative. Internal TIA token names shown as standard mnemonics: `A_BRACK` = `A(`, `BRACKET` = `)`, `GT_I` = `>I`, `GT_R` = `>R`, `MUL_R` = `*R`, `NOP_0` = `NOP 0`, `O_BRACK` = `O(`.

```stl
// Start latch
A "Demo_Pump_Start_PB" [I 30.0]
O "Demo_Pump_Run" [Q 30.0]
A "Demo_Pump_Stop_PB"
AN "Demo_Pump_Fault" [M 30.0]   // no fault
= "Demo_Pump_Run"

A "Demo_Pump_Run"
FP #Run_Edge
JCN SKIP
L "Demo_Pump_Starts" [MW 32]
L 1
+I
T "Demo_Pump_Starts"
SKIP: NOP 0
A %I30.2
S "Demo_Pump_Fault"
A #Reset
R "Demo_Pump_Fault"

// Speed plausibility (internal token names)
A(
L #Speed_Ref
L 1.5
*R
L #Speed_Max
>R
)
O(
L "Demo_Pump_Starts"
L 100
>I
)
= "Demo_Pump_Fault"
L "DB_Demo_Tank".Level [DB90.DBD18]
T "DB_Demo_Tank".Level_Copy [DB90.DBD1762]
A "DB_Demo_Tank".High [DB90.DBX0.1]
L #Mode
JL LEND
JU M0
JU M1
LEND: JU SKIP2
M0: CLR
M1: SET
SKIP2: SAVE
A #Pump.Cmd.Start   // struct path, 3 components
= #Pump.Sts.Running.Bit
```

Operands in this network:

| Operand | Access | How | Address | Datatype | Comment |
|---|---|---|---|---|---|
| Demo_Pump_Start_PB | R | stl:A | %I30.0 | Bool | Demo pump start pushbutton |
| Demo_Pump_Run | RW | stl:O, stl:=, stl:A | %Q30.0 | Bool | Demo pump run command |
| Demo_Pump_Stop_PB | R | stl:A | %I30.1 | Bool | Demo pump stop pushbutton (NC) |
| Demo_Pump_Fault | RW | stl:AN, stl:S, stl:R, stl:= | %M30.0 | Bool | Demo pump fault flag |
| #Run_Edge | RW | stl:FP | local | | |
| Demo_Pump_Starts | RW | stl:L, stl:T | %MW32 | Int | Demo pump start counter |
| #Reset | R | stl:A | local | | |
| #Speed_Ref | R | stl:L | local | | |
| #Speed_Max | R | stl:L | local | | |
| "DB_Demo_Tank.Level" | R | stl:L | unresolved (not in export) | | |
| "DB_Demo_Tank.Level_Copy" | W | stl:T | unresolved (not in export) | | |
| "DB_Demo_Tank.High" | R | stl:A | unresolved (not in export) | | |
| #Mode | R | stl:L | local | | |
| #Pump.Cmd.Start | R | stl:A | local | | |
| #Pump.Sts.Running.Bit | W | stl:= | local | | |

> Cite: doc_id `PLC_1/block/FC_Demo_Pump_Start`, network `FC_Demo_Pump_Start#N1`, source `PLC_1/Program blocks/Demo/FC_Demo_Pump_Start.xml` content-sha256 `d12607a7541c`, block version 0.1, exported 2026-10-09T19:42:12.5000000Z

## FC 900 "FC_Demo_Pump_Start" @ CPU PLC_1 - Network 2: Demo timer call

<a id="fc-demo-pump-start-n2"></a>

- **Network ID:** `FC_Demo_Pump_Start#N2` (full: `PLC_1/block/FC_Demo_Pump_Start#N2`)  
- **Block:** FC 900 `FC_Demo_Pump_Start`, CPU `PLC_1`, language STL  
- **Network title:** Demo timer call  
- **Network comment:** SAMPLE STL: CALL with parameters plus tolerance cases.

_Note:_ STL decoded by tia2md 0.7.0 (observed TIA Portal V19 Openness XML format; indirect/constant operands UNVERIFIED); the source XML is authoritative.

```stl
CALL "Demo_Pump_Timer", "Demo_Pump_Timer_DB"   // demo timer call
   IN := "Demo_Pump_Run"
   Q := #Run_Confirmed
SET
= #Run_Confirmed
FUTURE_OP "Demo_Pump_Run"
A "Demo_Pump_Aux" [Area=Mystic Type=Bool BitOffset=8]
A /* undecoded: FutureThing */
/* undecoded: Mystery */
```

Operands in this network:

| Operand | Access | How | Address | Datatype | Comment |
|---|---|---|---|---|---|
| Demo_Pump_Run | R | call_input:Demo_Pump_Timer, stl:FUTURE_OP | %Q30.0 | Bool | Demo pump run command |
| #Run_Confirmed | W | call_output:Demo_Pump_Timer, stl:= | local | | |
| "Demo_Pump_Aux" | R | stl:A | unresolved (not in export) | | |

> Cite: doc_id `PLC_1/block/FC_Demo_Pump_Start`, network `FC_Demo_Pump_Start#N2`, source `PLC_1/Program blocks/Demo/FC_Demo_Pump_Start.xml` content-sha256 `d12607a7541c`, block version 0.1, exported 2026-10-09T19:42:12.5000000Z

## FC 900 "FC_Demo_Pump_Start" @ CPU PLC_1 - Network 3: Demo LAD permissive

<a id="fc-demo-pump-start-n3"></a>

- **Network ID:** `FC_Demo_Pump_Start#N3` (full: `PLC_1/block/FC_Demo_Pump_Start#N3`)  
- **Block:** FC 900 `FC_Demo_Pump_Start`, CPU `PLC_1`, language LAD  
- **Network title:** Demo LAD permissive  
- **Network comment:** SAMPLE LAD network in a mixed block.

Logic (decoded LAD parts; pin = connected operands):

```text
Contact NO[268]: in = <power rail>; operand = "Demo_Pump_Run"
Coil[272]: in = Contact NO[268].out; operand = #Run_Confirmed
```

Operands in this network:

| Operand | Access | How | Address | Datatype | Comment |
|---|---|---|---|---|---|
| Demo_Pump_Run | R | contact:Contact | %Q30.0 | Bool | Demo pump run command |
| #Run_Confirmed | W | coil:Coil | local | | |

> Cite: doc_id `PLC_1/block/FC_Demo_Pump_Start`, network `FC_Demo_Pump_Start#N3`, source `PLC_1/Program blocks/Demo/FC_Demo_Pump_Start.xml` content-sha256 `d12607a7541c`, block version 0.1, exported 2026-10-09T19:42:12.5000000Z

## FC 900 "FC_Demo_Pump_Start" @ CPU PLC_1 - Network 4: Demo SCL confirm

<a id="fc-demo-pump-start-n4"></a>

- **Network ID:** `FC_Demo_Pump_Start#N4` (full: `PLC_1/block/FC_Demo_Pump_Start#N4`)  
- **Block:** FC 900 `FC_Demo_Pump_Start`, CPU `PLC_1`, language SCL  
- **Network title:** Demo SCL confirm  
- **Network comment:** SAMPLE SCL network in a mixed block.

```scl
#Run_Confirmed := "Demo_Pump_Run" AND NOT "Demo_Pump_Fault";
```

Operands in this network:

| Operand | Access | How | Address | Datatype | Comment |
|---|---|---|---|---|---|
| #Run_Confirmed | W | assignment | local | | |
| Demo_Pump_Run | R | expression | %Q30.0 | Bool | Demo pump run command |
| Demo_Pump_Fault | R | expression | %M30.0 | Bool | Demo pump fault flag |

> Cite: doc_id `PLC_1/block/FC_Demo_Pump_Start`, network `FC_Demo_Pump_Start#N4`, source `PLC_1/Program blocks/Demo/FC_Demo_Pump_Start.xml` content-sha256 `d12607a7541c`, block version 0.1, exported 2026-10-09T19:42:12.5000000Z
