---
doc_id: "asset/machine-2"
doc_type: "asset"
title: "Machine 2"
asset_id: "machine-2"
asset_name: "Machine 2"
line: "B"
cpus:
  - "PLC_2"
tia_project: "SAMPLE_Project"
project_version: "2026.10-r3"
block_patterns:
  - "FC_Machine2*"
tag_patterns:
  - "Machine2_*"
source_path: "asset_map.yaml"
source_sha256: "7debc2911ce56cda23afdbb03515eb478c63d1820a54d1eb46f6e6f5876dca0c"
generator: "tia2md 0.7.0"
knowledge_class: "Retrieved"
provenance_note: "Asset mapping is user-maintained (asset_map.yaml); links are static export cross-references."
---

# Asset: Machine 2

- **Asset ID:** `machine-2`  
- **Line:** B  
- **CPUs:** PLC_2

> Mapping source: `asset_map.yaml` sha256 `7debc2911ce5` (user-maintained).

## Machine 2 - Blocks

- [FC 120 `FC_Machine2_Perm` @ PLC_2](../cpus/PLC_2/blocks/FC_Machine2_Perm.md) - Machine 2 permissives (doc_id `PLC_2/block/FC_Machine2_Perm`)

## Machine 2 - Networks

- [`FC_Machine2_Perm#N1`](../cpus/PLC_2/blocks/FC_Machine2_Perm.md#fc-machine2-perm-n1) Machine 2 run permissive

## Machine 2 - Tags

| Tag | CPU | Kind | Address | Datatype | Comment | Read in | Written in |
|---|---|---|---|---|---|---|---|
| Machine2_Perm_Out | PLC_2 | global_tag | %Q8.0 | Bool | Machine 2 run permissive output | - | FC_Machine2_Perm#N1 |
| Machine2_Ready | PLC_2 | global_tag | %I4.0 | Bool | Machine 2 drive ready | FC_Machine2_Perm#N1 | - |
