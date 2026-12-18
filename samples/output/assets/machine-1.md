---
doc_id: "asset/machine-1"
doc_type: "asset"
title: "Machine 1"
asset_id: "machine-1"
asset_name: "Machine 1"
line: "A"
cpus:
  - "PLC_1"
tia_project: "SAMPLE_Project"
project_version: "2026.10-r3"
block_patterns:
  - "*Machine1*"
tag_patterns:
  - "Machine1_*"
  - "DB_Machine1.*"
  - "EStop_Chain_OK"
source_path: "asset_map.yaml"
source_sha256: "7debc2911ce56cda23afdbb03515eb478c63d1820a54d1eb46f6e6f5876dca0c"
generator: "tia2md 0.7.0"
knowledge_class: "Retrieved"
provenance_note: "Asset mapping is user-maintained (asset_map.yaml); links are static export cross-references."
---

# Asset: Machine 1

Sample machine: cycle sequence and home-return watchdog.

- **Asset ID:** `machine-1`  
- **Line:** A  
- **CPUs:** PLC_1

> Mapping source: `asset_map.yaml` sha256 `7debc2911ce5` (user-maintained).

## Machine 1 - Blocks

- [DB 212 `DB_Machine1` @ PLC_1](../cpus/PLC_1/blocks/DB_Machine1.md) - Machine 1 sequence data (doc_id `PLC_1/block/DB_Machine1`)
- [DB 213 `DB_Machine1Recipe` @ PLC_1](../cpus/PLC_1/blocks/DB_Machine1Recipe.md) - Machine 1 recipe (doc_id `PLC_1/block/DB_Machine1Recipe`)
- [FB 210 `FB_Machine1_Seq` @ PLC_1](../cpus/PLC_1/blocks/FB_Machine1_Seq.md) - Machine 1 sequence (doc_id `PLC_1/block/FB_Machine1_Seq`)
- [FC 211 `FC_Machine1_Step` @ PLC_1](../cpus/PLC_1/blocks/FC_Machine1_Step.md) - Machine 1 step logic (doc_id `PLC_1/block/FC_Machine1_Step`)

## Machine 1 - Networks

- [`FB_Machine1_Seq#N1`](../cpus/PLC_1/blocks/FB_Machine1_Seq.md#fb-machine1-seq-n1) Machine 1 ready permissive
- [`FB_Machine1_Seq#N2`](../cpus/PLC_1/blocks/FB_Machine1_Seq.md#fb-machine1-seq-n2) Machine 1 drive enable
- [`FB_Machine1_Seq#N3`](../cpus/PLC_1/blocks/FB_Machine1_Seq.md#fb-machine1-seq-n3) Sequence fault indication
- [`FB_Machine1_Seq#N4`](../cpus/PLC_1/blocks/FB_Machine1_Seq.md#fb-machine1-seq-n4) Run machine 1 step logic
- [`FC_Machine1_Step#N1`](../cpus/PLC_1/blocks/FC_Machine1_Step.md#fc-machine1-step-n1) Step sequencer
- [`FC_Machine1_Step#N2`](../cpus/PLC_1/blocks/FC_Machine1_Step.md#fc-machine1-step-n2) Sequence watchdogs

## Machine 1 - Tags

| Tag | CPU | Kind | Address | Datatype | Comment | Read in | Written in |
|---|---|---|---|---|---|---|---|
| DB_Machine1.Cut_Count | PLC_1 | db_member | "DB_Machine1".Cut_Count (optimized, symbolic only) | DInt | Cuts since reset | FC_Machine1_Step#N1 | FC_Machine1_Step#N1 |
| DB_Machine1.Fault_Code | PLC_1 | db_member | "DB_Machine1".Fault_Code (optimized, symbolic only) | Word | 101 = home timeout, 102 = drive not ready during cut | - | FB_Machine1_Seq#N3, FC_Machine1_Step#N1, FC_Machine1_Step#N2 |
| DB_Machine1.Last_Step | PLC_1 | db_member | "DB_Machine1".Last_Step (optimized, symbolic only) | Int | Step reported by FC_Machine1_Step | - | FB_Machine1_Seq#N4 |
| DB_Machine1.Seq_Fault | PLC_1 | db_member | "DB_Machine1".Seq_Fault (optimized, symbolic only) | Bool | Sequence fault latched | FB_Machine1_Seq#N1, FB_Machine1_Seq#N3 | FC_Machine1_Step#N1, FC_Machine1_Step#N2 |
| DB_Machine1.Seq_Ready | PLC_1 | db_member | "DB_Machine1".Seq_Ready (optimized, symbolic only) | Bool | Machine 1 permissives OK | FB_Machine1_Seq#N2, FC_Machine1_Step#N1 | FB_Machine1_Seq#N1 |
| DB_Machine1.Seq_Step | PLC_1 | db_member | "DB_Machine1".Seq_Step (optimized, symbolic only) | Int | Sequence step: 0 idle, 10 cutting, 20 return to home | FC_Machine1_Step#N1, FC_Machine1_Step#N2 | FC_Machine1_Step#N1, FC_Machine1_Step#N2 |
| DB_Machine1.Step_Time_ms | PLC_1 | db_member | "DB_Machine1".Step_Time_ms (optimized, symbolic only) | DInt | Time in current step, ms | FC_Machine1_Step#N2 | - |
| DB_Machine1.Timeouts | PLC_1 | db_member | "DB_Machine1".Timeouts (optimized, symbolic only) | "UDT_Machine1Timeouts" | Sequence timeouts | FC_Machine1_Step#N2 | - |
| EStop_Chain_OK | PLC_1 | global_tag | %I0.0 | Bool | Exit section E-stop chain healthy (monitor only) | FB_Machine1_Seq#N2 | - |
| Machine1_Cut_Cmd | PLC_1 | global_tag | %Q20.1 | Bool | Cut command to machine 1 drive | - | FC_Machine1_Step#N1 |
| Machine1_Cut_Request | PLC_1 | global_tag | %I10.2 | Bool | Cut request from flying-cut length logic | FC_Machine1_Step#N1 | - |
| Machine1_Drive_Enable | PLC_1 | global_tag | %Q20.0 | Bool | Enable command to machine 1 drive | - | FB_Machine1_Seq#N2 |
| Machine1_Drive_Ready | PLC_1 | global_tag | %I10.1 | Bool | Machine 1 drive ready / no drive fault | FB_Machine1_Seq#N1, FC_Machine1_Step#N2 | - |
| Machine1_Fault_Lamp | PLC_1 | global_tag | %Q20.2 | Bool | Machine 1 fault lamp at operator desk | - | FB_Machine1_Seq#N3 |
| Machine1_Fault_Reset_PB | PLC_1 | global_tag | %I10.3 | Bool | Operator desk fault reset pushbutton | FB_Machine1_Seq#N4 | - |
| Machine1_Home_Prox | PLC_1 | global_tag | %I10.0 | Bool | Machine 1 tool at home position (prox, 1 = home) | FB_Machine1_Seq#N1, FC_Machine1_Step#N1 | - |

## Machine 1 - Notes

- Fault_Code 101 = home timeout, 102 = drive not ready during cut (from FC_Machine1_Step N2 comment).
