#!/usr/bin/env python3
"""tia2md - convert TIA Portal Openness XML exports into RAG-ready Markdown.

Offline, Python 3.8+ standard library only. Read-only with respect to the
input tree; writes only into the chosen output directory.

Outputs (in --out):
  index.md                          overview + links
  cpus/<CPU>/blocks/<Block>.md      one per OB/FB/FC/DB (YAML front matter,
                                    one self-contained section per network)
  cpus/<CPU>/tags/<Table>.md        one per PLC tag table
  cpus/<CPU>/types/<UDT>.md         one per PLC data type (SW.Types.PlcStruct)
  cpus/<CPU>/hw.md                  per-CPU hardware page when hardware.json is present
  assets/<asset>.md                 only when an asset_map.yaml is supplied
  STL networks: follow the observed TIA Portal V19 Openness XML format;
                                    raw XML is authoritative. Indirect and
                                    constant operands can remain UNVERIFIED.
  tags_catalog.csv / .json          compact tag catalog (PLC tags + DB top-level
                                    members by default) with readers/writers;
                                    see --catalog-depth / --catalog-full
  manifest.json                     every doc, hashes, sources, export-run revision
  tia2md.db                         only with --sqlite: blocks, interface, tags,
                                    xrefs and meta tables (see docs/SQLITE.md)

Usage:
  python tia2md.py convert --in <export_root> --out <out_dir>
        [--project NAME] [--project-version V] [--cpu NAME]
        [--asset-map asset_map.yaml] [--hardware hardware.json | --no-hardware]
        [--catalog-depth N] [--catalog-full] [--catalog-max-rows N] [--sqlite] [--lean]
  python tia2md.py diff <old_manifest.json> <new_manifest.json>

Input layout: <export_root>/<CPU name>/**/*.xml  (one folder per CPU), or a
flat folder plus --cpu.  Optional <export_root>/export_info.json (written by
exporter/TiaExport.exe):
  {"project", "project_path", "project_version", "project_last_modified",
   "tia_version", "export_time", "cpus": {"<CPU>": {"model": "..."}}}
Optional <export_root>/hardware.json (schema tia-export.hardware/1).
"""
import argparse
import csv
import datetime as _dt
import fnmatch
import hashlib
import io
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

GENERATOR = "tia2md"
GENERATOR_VERSION = "0.7.0"
MANIFEST_SCHEMA = "tia2md.manifest/1"
CATALOG_SCHEMA = "tia2md.tags_catalog/2"
DEFAULT_CATALOG_DEPTH = 1
DEFAULT_CATALOG_MAX_ROWS = 200000

BLOCK_TAGS = {
    "SW.Blocks.OB": "OB", "SW.Blocks.FB": "FB", "SW.Blocks.FC": "FC",
    "SW.Blocks.GlobalDB": "DB", "SW.Blocks.InstanceDB": "DB",
    "SW.Blocks.ArrayDB": "DB",
}
DB_KIND = {"SW.Blocks.GlobalDB": "GlobalDB", "SW.Blocks.InstanceDB": "InstanceDB",
           "SW.Blocks.ArrayDB": "ArrayDB"}
# SimaticML root for a technology-object instance DB (Openness export). The
# documented name is SW.TechnologicalObjects.TechnologicalInstanceDB; the
# other spellings are typo/alternate forms mentioned in public docs.
TO_TAGS = {
    "SW.TechnologicalObjects.TechnologicalInstanceDB",
    "SW.TechnologicalObject.TechnologicalInstanceDB",
    "SW.TechnologicalObjects.TechnologicalInstandDB",
    "SW.Blocks.TechnologicalInstanceDB",
}
# LAD/FBD parts whose "operand" pin is written
WRITE_OPERAND_PARTS = {"Coil", "SCoil", "RCoil", "NCoil", "PCoil", "NBCoil", "PBCoil",
                       "SetCoil", "ResetCoil", "Sr", "Rs", "SR", "RS", "SET_BF",
                       "RESET_BF", "PCoil", "NCoil"}
# edge-detection parts write their memory bit ("bit" pin) as well
EDGE_PARTS = {"PContact", "NContact", "P_TRIG", "N_TRIG", "R_TRIG", "F_TRIG"}


# ----------------------------------------------------------------- helpers
def local(tag):
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def child(el, name):
    if el is None:
        return None
    for c in el:
        if local(c.tag) == name:
            return c
    return None


def children(el, name):
    return [c for c in el if local(c.tag) == name] if el is not None else []


def text_of(el, name, default=None):
    c = child(el, name)
    if c is None or c.text is None:
        return default
    return c.text.strip()


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


_DOCINFO_RE = re.compile(rb"<DocumentInfo>.*?</DocumentInfo>|<DocumentInfo\s*/>", re.S)


def content_sha256(raw):
    """SHA-256 of an Openness XML without <DocumentInfo> (export time, installed products), so a
    re-export of unchanged engineering data hashes the same. Line endings are normalised."""
    return sha256_bytes(_DOCINFO_RE.sub(b"", raw).replace(b"\r\n", b"\n"))


def json_content_sha256(obj, volatile=("exported_utc",)):
    clean = {k: v for k, v in obj.items() if k not in volatile} if isinstance(obj, dict) else obj
    return sha256_bytes(json.dumps(clean, sort_keys=True, ensure_ascii=False).encode("utf-8"))


def slug(s):
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", s.strip()).strip("-")
    return s or "unnamed"


def md_escape_cell(s):
    return ("" if s is None else str(s)).replace("|", "\\|").replace("\n", " ")


def multilingual(el, composition, prefer=("en-US", "en-GB", "de-DE")):
    """Text of a <MultilingualText CompositionName=...> child in ObjectList."""
    ol = child(el, "ObjectList")
    if ol is None:
        return ""
    for mt in children(ol, "MultilingualText"):
        if mt.get("CompositionName") != composition:
            continue
        items = {}
        for it in mt.iter():
            if local(it.tag) == "MultilingualTextItem":
                al = child(it, "AttributeList")
                items[text_of(al, "Culture", "")] = text_of(al, "Text", "") or ""
        for p in prefer:
            if items.get(p):
                return items[p]
        for v in items.values():
            if v:
                return v
    return ""


def member_comment(member):
    c = child(member, "Comment")
    if c is None:
        return ""
    best = ""
    for t in c:
        if local(t.tag) == "MultiLanguageText":
            if t.get("Lang", "").startswith("en") and t.text:
                return t.text.strip()
            best = best or (t.text or "").strip()
    return best


def yaml_scalar(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    return json.dumps(str(v), ensure_ascii=False)  # JSON strings are valid YAML


def front_matter(d):
    out = ["---"]
    for k, v in d.items():
        if isinstance(v, list):
            if not v:
                out.append("%s: []" % k)
            else:
                out.append("%s:" % k)
                out.extend("  - %s" % yaml_scalar(x) for x in v)
        else:
            out.append("%s: %s" % (k, yaml_scalar(v)))
    out.append("---")
    return "\n".join(out) + "\n"


def html_anchor(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


# ------------------------------------------------------ minimal YAML reader
class MiniYamlError(ValueError):
    pass


def _strip_comment(line):
    q = None
    for i, ch in enumerate(line):
        if q:
            if ch == q:
                q = None
        elif ch in "\"'":
            q = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i]
    return line


def _split_flow(s):
    parts, cur, q = [], "", None
    for ch in s:
        if q:
            cur += ch
            if ch == q:
                q = None
        elif ch in "\"'":
            q = ch
            cur += ch
        elif ch == ",":
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur)
    return [p.strip() for p in parts]


def _scalar(s):
    s = s.strip()
    if s == "" or s in ("~", "null", "Null", "NULL"):
        return None
    if s[0] == '"' and s[-1] == '"' and len(s) >= 2:
        return json.loads(s)
    if s[0] == "'" and s[-1] == "'" and len(s) >= 2:
        return s[1:-1].replace("''", "'")
    if s[0] == "[" and s[-1] == "]":
        return [_scalar(p) for p in _split_flow(s[1:-1])]
    if s in ("true", "True", "yes"):
        return True
    if s in ("false", "False", "no"):
        return False
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    return s


def _key_split(content):
    """Return (key, rest) if content is 'key: ...' / 'key:' else None."""
    m = re.match(r'^("(?:[^"\\]|\\.)*"|\'[^\']*\'|[^:#\'"][^:]*?)\s*:(\s+|$)(.*)$', content)
    if not m:
        return None
    return _scalar(m.group(1)), m.group(3)


def mini_yaml_load(text):
    """Small YAML subset: block mappings, block lists, flow lists, quoted and
    plain scalars, comments. Enough for asset_map.yaml; no anchors/multiline."""
    lines = []
    for raw in text.splitlines():
        if "\t" in raw[: len(raw) - len(raw.lstrip())]:
            raise MiniYamlError("tabs are not allowed for indentation")
        s = _strip_comment(raw).rstrip()
        if s.strip() in ("", "---"):
            continue
        lines.append([len(s) - len(s.lstrip(" ")), s.strip()])

    def parse(i, indent):
        if i >= len(lines):
            return None, i
        if lines[i][1].startswith("- ") or lines[i][1] == "-":
            return parse_list(i, indent)
        return parse_map(i, indent)

    def parse_list(i, indent):
        out = []
        while i < len(lines) and lines[i][0] == indent and (
                lines[i][1].startswith("- ") or lines[i][1] == "-"):
            rest = lines[i][1][1:].strip()
            if rest == "":
                if i + 1 < len(lines) and lines[i + 1][0] > indent:
                    v, i = parse(i + 1, lines[i + 1][0])
                else:
                    v, i = None, i + 1
                out.append(v)
            elif _key_split(rest) and not rest.startswith(("[", '"', "'")) or (
                    rest[0] in "\"'" and _key_split(rest)):
                new_indent = indent + (len(lines[i][1]) - len(rest))
                lines[i] = [new_indent, rest]
                v, i = parse_map(i, new_indent)
                out.append(v)
            else:
                out.append(_scalar(rest))
                i += 1
        return out, i

    def parse_map(i, indent):
        out = {}
        while i < len(lines) and lines[i][0] == indent and not (
                lines[i][1].startswith("- ") or lines[i][1] == "-"):
            kv = _key_split(lines[i][1])
            if not kv:
                raise MiniYamlError("cannot parse line: %r" % lines[i][1])
            k, rest = kv
            if rest.strip() == "":
                nxt = lines[i + 1] if i + 1 < len(lines) else None
                if nxt and (nxt[0] > indent or (nxt[0] == indent and nxt[1].startswith("-"))):
                    v, i = parse(i + 1, nxt[0])
                else:
                    v, i = None, i + 1
            else:
                v, i = _scalar(rest), i + 1
            out[k] = v
        if i < len(lines) and lines[i][0] > indent:
            raise MiniYamlError("unexpected indentation at: %r" % lines[i][1])
        return out, i

    if not lines:
        return None
    v, i = parse(0, lines[0][0])
    if i != len(lines):
        raise MiniYamlError("could not parse from: %r" % lines[i][1])
    return v


def load_yaml(path):
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    return mini_yaml_load(text)


# ---------------------------------------------------------- symbol helpers
def symbol_path(access):
    """'DB_X.Member.Sub' (indices stripped -> 'Arr[]') from an <Access>."""
    sym = child(access, "Symbol")
    if sym is None:
        return None
    parts = []
    for comp in sym:
        if local(comp.tag) != "Component":
            continue
        name = comp.get("Name", "")
        if comp.get("AccessModifier") == "Array" or any(local(c.tag) == "Access" for c in comp):
            name += "[]"
        parts.append(name)
    return ".".join(parts) if parts else None


def constant_text(access):
    c = child(access, "Constant")
    if c is None:
        return None
    v = text_of(c, "ConstantValue")
    if v is None:
        v = c.get("Name", "")
    t = text_of(c, "ConstantType")
    return v if not t else "%s (%s)" % (v, t)


def render_access(access):
    scope = access.get("Scope", "")
    if scope == "LiteralConstant" or scope == "TypedConstant":
        return constant_text(access) or "?"
    if scope == "GlobalConstant":
        return "\"%s\"" % (constant_text(access) or symbol_path(access) or "?")
    path = symbol_path(access)
    if path is None:
        addr = child(access, "Address")
        if addr is not None:
            return "%%%s%s.%s" % (addr.get("Area", "")[:1], addr.get("BitOffset", ""), "")
        return "?"
    if scope in ("GlobalVariable",):
        first, _, rest = path.partition(".")
        return "\"%s\"%s" % (first, ("." + rest) if rest else "")
    if scope in ("LocalVariable", "LocalConstant"):
        return "#" + path
    return path


# ------------------------------------------------------------ data model
class Ref(object):
    __slots__ = ("scope", "path", "rw", "how")

    def __init__(self, scope, path, rw, how):
        self.scope, self.path, self.rw, self.how = scope, path, rw, how


class Network(object):
    def __init__(self):
        self.number = 0
        self.title = ""
        self.comment = ""
        self.language = ""
        self.body = ""          # rendered logic text
        self.refs = []          # list[Ref]
        self.note = ""
        self.stl = None         # None | "ok" | "warn" (STL networks only)
        self.calls = []         # list of (name, block_type, instance) from CallInfo
        self.boxes = []         # list of (instruction, instance) from box parts / Instruction


class SourceDoc(object):
    def __init__(self):
        self.cpu = ""
        self.kind = ""          # block | tag_table
        self.block_type = None  # OB/FB/FC/DB
        self.db_kind = None
        self.name = ""
        self.number = None
        self.language = None
        self.version = None
        self.author = None
        self.family = None
        self.memory_layout = None
        self.title = ""
        self.comment = ""
        self.tia_version = None
        self.export_ts = None
        self.export_ts_source = None
        self.source_rel = ""
        self.source_sha = ""
        self.content_sha = ""
        self.interface = []     # list of (section, name, type, comment, start)
        self.networks = []
        self.tags = []          # tag tables: dicts
        self.instance_of = None
        self.to_type = None      # OfSystemLibElement, e.g. PID_Compact
        self.to_version = None   # OfSystemLibVersion
        self.warnings = []
        self.udt_used_by = []   # UDT docs: list of (doc, member path, section)


# ------------------------------------------------------------ parse XML
def parse_interface(attr_list):
    out = []
    itf = child(attr_list, "Interface")
    if itf is None:
        return out
    sections = None
    for el in itf.iter():
        if local(el.tag) == "Sections":
            sections = el
            break
    if sections is None:
        return out

    def walk(member, section, prefix):
        name = prefix + member.get("Name", "")
        dtype = member.get("Datatype", "")
        start = None
        sv = child(member, "StartValue")
        if sv is not None and sv.text:
            start = sv.text.strip()
        out.append((section, name, dtype, member_comment(member), start))
        for sub in member:
            if local(sub.tag) == "Member":
                walk(sub, section, name + ".")
            elif local(sub.tag) == "Sections":   # UDT/multi-instance expansion
                for sec in children(sub, "Section"):
                    for m in children(sec, "Member"):
                        walk(m, section, name + ".")

    for sec in children(sections, "Section"):
        for m in children(sec, "Member"):
            walk(m, sec.get("Name", ""), "")
    return out


def parse_flgnet(flg):
    """Return (body_text, refs) for a LAD/FBD FlgNet."""
    parts_el = child(flg, "Parts")
    wires_el = child(flg, "Wires")
    accesses, parts = {}, {}
    order = []
    if parts_el is not None:
        for p in parts_el:
            t = local(p.tag)
            uid = p.get("UId")
            if t == "Access":
                accesses[uid] = p
            elif t in ("Part", "Call"):
                if t == "Call":
                    ci = child(p, "CallInfo")
                    name = ci.get("Name", "?") if ci is not None else "?"
                    btype = ci.get("BlockType", "") if ci is not None else ""
                    sections = {}
                    if ci is not None:
                        for prm in ci.iter():
                            if local(prm.tag) == "Parameter":
                                sections[prm.get("Name")] = prm.get("Section", "")
                    inst = None
                    if ci is not None:
                        ie = child(ci, "Instance")
                        if ie is not None:
                            comps = [c.get("Name", "") for c in ie.iter() if local(c.tag) == "Component"]
                            inst = ".".join(comps)
                    parts[uid] = {"kind": "Call", "name": name, "btype": btype,
                                  "sections": sections, "instance": inst,
                                  "negated": set(), "pins": {}}
                else:
                    neg = {n.get("Name") for n in children(p, "Negated")}
                    parts[uid] = {"kind": "Part", "name": p.get("Name", "?"),
                                  "negated": neg, "pins": {}}
                order.append(uid)
    refs = []
    if wires_el is not None:
        for w in children(wires_el, "Wire"):
            idents = [c.get("UId") for c in w if local(c.tag) == "IdentCon"]
            names = [(c.get("UId"), c.get("Name")) for c in w if local(c.tag) == "NameCon"]
            powerrail = any(local(c.tag) == "Powerrail" for c in w)
            for puid, pin in names:
                if puid not in parts:
                    continue
                pins = parts[puid]["pins"]
                for iu in idents:
                    acc = accesses.get(iu)
                    if acc is not None:
                        pins.setdefault(pin, []).append(render_access(acc))
                        part = parts[puid]
                        rw, how = classify_pin(part, pin)
                        scope = acc.get("Scope", "")
                        path = symbol_path(acc)
                        if path and scope in ("GlobalVariable", "LocalVariable"):
                            refs.append(Ref(scope, path, rw, how))
                if powerrail and pin == "in":
                    pins.setdefault("in", []).append("<power rail>")
            # part-to-part connections
            if len(names) >= 2:
                src = names[0]
                for dst in names[1:]:
                    if src[0] in parts and dst[0] in parts:
                        parts[dst[0]]["pins"].setdefault(dst[1], []).append(
                            "%s.%s" % (part_label(parts[src[0]], src[0]), src[1]))
    lines = []
    for uid in order:
        p = parts[uid]
        lab = part_label(p, uid)
        pin_txt = []
        for pin in sorted(p["pins"]):
            vals = p["pins"][pin]
            neg = " (negated)" if pin in p["negated"] else ""
            pin_txt.append("%s%s = %s" % (pin, neg, ", ".join(vals)))
        extra = ""
        if p["kind"] == "Call" and p.get("instance"):
            extra = " instance \"%s\"" % p["instance"]
        lines.append("%s%s: %s" % (lab, extra, "; ".join(pin_txt) if pin_txt else "(no pins)"))
    return "\n".join(lines), refs


def part_label(p, uid):
    if p["kind"] == "Call":
        return "CALL %s \"%s\"[%s]" % (p.get("btype", ""), p["name"], uid)
    nm = p["name"]
    if nm == "Contact" and "operand" in p["negated"]:
        nm = "Contact NC"
    elif nm == "Contact":
        nm = "Contact NO"
    return "%s[%s]" % (nm, uid)


def classify_pin(part, pin):
    if part["kind"] == "Call":
        sec = part["sections"].get(pin, "")
        if sec == "Output":
            return "W", "call_output:%s.%s" % (part["name"], pin)
        if sec == "InOut":
            return "RW", "call_inout:%s.%s" % (part["name"], pin)
        return "R", "call_input:%s.%s" % (part["name"], pin)
    name = part["name"]
    if pin == "operand" and name in WRITE_OPERAND_PARTS:
        return "W", "coil:%s" % name
    if pin in ("bit",) and name in EDGE_PARTS:
        return "RW", "edge_memory:%s" % name
    if re.fullmatch(r"(out\d*|OUT\d*|Q|ET|CV|ENO|RET_VAL)", pin or ""):
        return "W", "box_output:%s.%s" % (name, pin)
    if name in ("TON", "TOF", "TP", "TONR", "CTU", "CTD", "CTUD") and pin == "operand":
        return "RW", "instance:%s" % name
    if pin == "operand":
        return "R", "contact:%s" % name
    return "R", "box_input:%s.%s" % (name, pin)


def parse_structured_text(st):
    """Render SCL from token XML; refs with writes = targets of ':=' or after '=>'."""
    out = []
    seq = list(st)
    refs = []

    def emit(el):
        t = local(el.tag)
        if t == "Token":
            out.append(el.get("Text", ""))
        elif t == "Blank":
            out.append(" " * int(el.get("Num", "1")))
        elif t == "NewLine":
            out.append("\n" * int(el.get("Num", "1")))
        elif t == "Access":
            out.append(render_access(el))
        elif t == "LineComment":
            txt = "".join((x.text or "") for x in el.iter() if local(x.tag) == "Text")
            out.append("//" + txt)
        elif t == "Comment":
            txt = "".join((x.text or "") for x in el.iter() if local(x.tag) == "Text")
            out.append("(*" + txt + "*)")
        elif t == "Text":
            out.append(el.text or "")
        else:
            for c in el:
                emit(c)

    def significant(items):
        return [e for e in items if local(e.tag) not in ("Blank", "NewLine", "LineComment", "Comment")]

    def scan(items):
        sig = significant(items)
        for idx, el in enumerate(sig):
            t = local(el.tag)
            if t == "Access":
                scope = el.get("Scope", "")
                path = symbol_path(el)
                nxt = sig[idx + 1] if idx + 1 < len(sig) else None
                prv = sig[idx - 1] if idx > 0 else None
                rw, how = "R", "expression"
                if nxt is not None and local(nxt.tag) == "Token" and nxt.get("Text") == ":=":
                    rw, how = "W", "assignment"
                elif prv is not None and local(prv.tag) == "Token" and prv.get("Text") == "=>":
                    rw, how = "W", "call_output"
                if path and scope in ("GlobalVariable", "LocalVariable"):
                    refs.append(Ref(scope, path, rw, how))
                # index expressions inside the symbol are reads
                sym = child(el, "Symbol")
                if sym is not None:
                    for comp in sym:
                        inner = [a for a in comp if local(a.tag) == "Access"]
                        if inner:
                            scan(inner)
            elif t not in ("Token",):
                scan(list(el))

    for el in seq:
        emit(el)
    scan(seq)
    return "".join(out).strip("\n"), refs


# --------------------------------------------------------------- STL (AWL)
# Statement List follows the observed TIA Portal V19 Openness XML format.
# Raw XML remains authoritative.
#   <StatementList><StlStatement><StlToken Text="A"/><Access .../></StlStatement>
#   label: <LabelDeclaration><Label Name="M1"/></LabelDeclaration>
#   jump operand: <Access Scope="Label"><Label Name="M1"/></Access>
#   CALL: StlToken Text="CALL" plus a sibling Access Scope="Call" > CallInfo
#   comments: <Comment>/<LineComment> holding <Text> or <MultiLanguageText>
# Observed shape:
#   StlStatement > [LineComment > Text] StlToken[Text] [Access Scope=... > Symbol > Component*]
#   CALL: StlToken[Text=CALL] + sibling <Access Scope="Call"><CallInfo Name BlockType>
#         [Token] [LineComment] <Parameter Name Section Type><Access/></Parameter>...
#   *Attribute elements (IntegerAttribute etc., Informative) are metadata and ignored.
# Label declaration: StlStatement > LabelDeclaration > Label[Name].
#   A direct Label child of StlStatement is only a tolerant fallback.
# Absolute address: Symbol > Address.
STL_WRITE = {"=", "S", "R", "T", "SP", "SE", "SD", "SS", "SF"}
STL_READ = {"A", "AN", "O", "ON", "X", "XN", "L", "OW", "XW", "AW", "A(", "AN(", "O(", "ON(", "X(", "XN("}
STL_KNOWN = STL_WRITE | STL_READ | {
    "FP", "FN", "SET", "CLR", "NOT", "SAVE", "NOP", "BE", "BEC", "BEU", "JU", "JC", "JCN", "JCB", "JNB", "JBI",
    "JNBI", "JO", "JOS", "JZ", "JN", "JP", "JM", "JPZ", "JMZ", "JUO", "JL", "LOOP", "CALL", "UC", "CC",
    "+I", "-I", "*I", "/I", "+D", "-D", "*D", "/D", "MOD", "+R", "-R", "*R", "/R", "+", ")", "==I",
    "<>I", ">I", "<I", ">=I", "<=I", "==D", "<>D", ">D", "<D", ">=D", "<=D", "==R", "<>R", ">R", "<R",
    ">=R", "<=R", "ABS", "SQRT", "LN", "EXP", "SLD", "SRD", "RLD", "RRD", "CAC", "NEG", "INC", "DEC", "TAK", "PUSH", "POP", "OPN", "CDB", "LAR1", "LAR2", "TAR1", "TAR2",
    "ITD", "DTR", "RND", "TRUNC", "INVI", "NEGI", "SLW", "SRW", "SSI", "FR", "CU", "CD", "ITB", "BTI",
    # 0.7.0: floating-point math family (standard STL mnemonics)
    "SIN", "COS", "TAN", "ASIN", "ACOS", "ATAN", "SQR", "SQRT", "EXP", "LN", "ABS",
    "OPN", "OPN DB", "OPN DI"}
# 0.4.2: TIA Portal V19 Openness XML uses internal token names (the set below was observed).
# Display map internal -> standard STL mnemonic. Entries not in the observed set are plausible guesses.
STL_DISPLAY = {
    "NOP_0": "NOP 0", "NOP_1": "NOP 1", "BRACKET": ")",
    "A_BRACK": "A(", "AN_BRACK": "AN(", "O_BRACK": "O(", "ON_BRACK": "ON(",
    "X_BRACK": "X(", "XN_BRACK": "XN(",
    "ABS_R": "ABS",
    "Assign": "=", "Rise": "FP", "Fall": "FN",
    # 0.7.0: S5 timer start instructions exported as words. 'OnDelay' and
    # 'OffDelay' were observed in TIA Portal V19 Openness XML; the other three names
    # are the same pattern guessed from the S5 timer set (SP pulse, SE extended pulse,
    # SD on-delay, SS retentive on-delay, SF off-delay) and are UNVERIFIED.
    "OnDelay": "SD", "OffDelay": "SF", "Pulse": "SP", "ExtendedPulse": "SE", "RetentiveOnDelay": "SS",
    # 0.7.0: open data block. OPEN_DB was observed in TIA Portal V19 Openness XML;
    # OPEN_DI is the guessed twin (UNVERIFIED).
    "OPEN_DB": "OPN", "OPEN_DI": "OPN",
}
for _f in ("SIN", "COS", "TAN", "ASIN", "ACOS", "ATAN", "SQR", "SQRT", "EXP", "LN"):
    STL_DISPLAY.setdefault(_f + "_R", _f)   # by analogy with ABS_R -> ABS (UNVERIFIED)
for _t, _ops in (("I", "I"), ("D", "D"), ("R", "R"), ("DI", "D")):
    for _k, _sym in (("ADD", "+"), ("SUB", "-"), ("MUL", "*"), ("DIV", "/")):
        STL_DISPLAY.setdefault("%s_%s" % (_k, _t), _sym + _ops)
    for _k, _sym in (("EQ", "=="), ("NE", "<>"), ("GT", ">"), ("LT", "<"), ("GE", ">="), ("LE", "<=")):
        STL_DISPLAY.setdefault("%s_%s" % (_k, _t), _sym + _ops)
STL_DISPLAY.setdefault("MOD_D", "MOD")
# tokens observed in TIA Portal V19 Openness XML (all known: no warning)
STL_REAL_TOKENS = {
    "EMPTY_LINE", "COMMENT", "A", "L", "T", "JU", "NOP_0", "CALL", "O", "AN", "JNB", "JC", "BRACKET", "R",
    "MUL_R", "S", "O_BRACK", "DEC", "SLD", "DIV_R", "SUB_R", "ADD_R", "SET", "A_BRACK", "SAVE", "DIV_I",
    "JCN", "GT_I", "LT_I", "LE_I", "JL", "ITB", "OW", "RND", "LT_R", "GT_R", "DTR", "ITD", "CLR", "MUL_I",
    "ADD_I", "SQRT", "ABS_R", "ON", "JN", "GE_R", "LE_R", "NE_R", "CAC", "SRW", "BE", "EQ_R", "JCB", "LN",
    "EQ_I", "NEG", "SLW", "XW", "SUB_I", "EXP", "Assign", "Rise", "Fall",
    "OnDelay", "OffDelay", "COS", "SIN", "ASIN", "OPEN_DB"}   # CAC, NEG: semantics not guessed, rendered as-is
STL_JUMPS = {"JU", "JC", "JCN", "JCB", "JNB", "JBI", "JNBI", "JO", "JOS", "JZ", "JN", "JP", "JM", "JPZ",
             "JMZ", "JUO", "JL", "LOOP"}
STL_META = {"IntegerAttribute", "StringAttribute", "DateAttribute", "BooleanAttribute"}  # Informative metadata
STL_DELIM = {"", ",", "(", ")", ":=", ";", ":"}
STL_AREA = {"Input": "I", "Output": "Q", "Memory": "M", "Timer": "T", "Counter": "C",
            "DB": "DB", "DI": "DI", "Local": "L", "PeripheryInput": "PI", "PeripheryOutput": "PQ"}


def _stl_text(el):
    return " ".join(" ".join((x.text or "").split()) for x in el.iter()
                    if local(x.tag) in ("Text", "MultiLanguageText") and (x.text or "").strip())


STL_SYM_AREA = {"Memory": "M", "Input": "I", "Output": "Q"}
STL_SYM_SIZE = {"Bool": "X", "Byte": "B", "Int": "W", "Word": "W", "DWord": "D", "Time": "D", "Real": "D",
                "DInt": "D", "UInt": "W", "UDInt": "D", "USInt": "B", "SInt": "B", "Char": "B",
                "S5Time": "W", "S5TIME": "W"}
STL_SYM_ADDR_ATTRS = {"Area", "Type", "BlockNumber", "BitOffset", "Informative", "UId"}


STL_PERIPHERY = {"PeripheryInput": "PI", "PeripheryOutput": "PQ"}


def _stl_special_address(area, typ, blk, off):
    """0.7.0: timer/counter numbers, periphery and whole-DB addresses, or None.

    Timer/Counter: BitOffset is taken as the timer/counter NUMBER (real values such as
    326 and 1001 are not byte-aligned, so they are not bit offsets) -> 'T 326' / 'C 12'.
    Periphery: BitOffset/8 is the byte address -> 'PIW 920' (BitOffset 7360). A Bool
    periphery bit renders as 'I 920.1:P' / 'Q 920.1:P' (UNVERIFIED; this Bool form
    was not in the observed exports).
    A DB with a BlockNumber and no BitOffset (OPN operand) -> 'DB 10'.
    """
    off = "" if off is None else str(off)
    if area in ("Timer", "Counter") and off.isdigit():
        return "%s %d" % ("T" if area == "Timer" else "C", int(off))
    if area in STL_PERIPHERY and off.isdigit():
        o = int(off)
        size = {"Byte": "B", "Word": "W", "Int": "W", "DWord": "D", "DInt": "D", "Real": "D"}.get(typ or "")
        if size:
            return "%s%s %d" % (STL_PERIPHERY[area], size, o // 8)
        if (typ or "") == "Bool":
            return "%s %d.%d:P" % ("I" if area == "PeripheryInput" else "Q", o // 8, o % 8)
        return None
    if area in ("DB", "DI", "None") and not off and blk is not None and str(blk).isdigit():
        return "%s %s" % ("DI" if area == "DI" else "DB", blk)
    return None


def _stl_symbol_address(acc, warns):
    """Observed TIA Portal V19 Openness XML format: <Access Scope=GlobalVariable><Symbol><Component/>..<Address Area Type
    [BlockNumber] BitOffset Informative/></Symbol>. Returns ' [M 0.6]' / ' [DB90.DBD18]' or ''."""
    sym = child(acc, "Symbol")
    a = child(sym, "Address") if sym is not None else None
    if a is None:
        return ""
    area, typ, blk, off = a.get("Area"), a.get("Type"), a.get("BlockNumber"), a.get("BitOffset", "")
    extra = set(a.attrib) - STL_SYM_ADDR_ATTRS
    special = _stl_special_address(area, typ, blk, off) if not extra else None
    if special:
        return " [%s]" % special
    size = STL_SYM_SIZE.get(typ or "")
    is_db = (area == "DB" and (blk is None or str(blk).isdigit())) or (
        area == "None" and blk is not None and str(blk).isdigit())
    is_sym_area = area in STL_SYM_AREA
    # Struct / UDT (any type not in the elementary size map): start address from BitOffset, no warning
    structured = (size is None and typ and off.isdigit() and not extra and (is_db or is_sym_area))
    ok = off.isdigit() and not extra and (
        (size is not None and (is_sym_area or is_db)) or structured)
    if not ok:
        raw = " ".join("%s=%s" % (k, a.get(k)) for k in ("Area", "Type", "BlockNumber", "BitOffset") if a.get(k) is not None)
        raw += "".join(" %s=%s" % (k, a.get(k)) for k in sorted(extra))
        warns.append("STL: unmapped absolute address [%s] (rendered raw)" % raw)
        return " [%s]" % raw.replace("BlockNumber=", "Block=")
    o = int(off)
    byte, bit = o // 8, o % 8
    if is_db:
        if size is None:
            loc = "DBX%d.%d" % (byte, bit)
        else:
            loc = "DB%s%d" % (size, byte) + (".%d" % bit if size == "X" else "")
        return " [%s]" % (("DB%s.%s" % (blk, loc)) if blk else loc)
    size_eff = size if size is not None else "X"
    pre = STL_SYM_AREA[area] + ("" if size_eff == "X" else size_eff)
    return " [%s %d%s]" % (pre, byte, ".%d" % bit if size_eff == "X" else "")


def _stl_operand(acc, warns=None):
    """Render an STL operand; absolute addresses as %I1.0 / %MW10 (assumed attrs)."""
    if acc.get("Scope") == "Address" or (symbol_path(acc) is None and child(acc, "Address") is not None):
        a = child(acc, "Address")
        if a is None:
            return "?"
        special = _stl_special_address(a.get("Area"), a.get("Type"), a.get("BlockNumber"), a.get("BitOffset"))
        if special:
            return "%" + special.replace(" ", "", 1)
        area = STL_AREA.get(a.get("Area", ""), a.get("Area", "?"))
        typ = a.get("Type", "")
        try:
            off = int(a.get("BitOffset", "0"))
        except ValueError:
            return "%%%s?" % area
        size = {"Byte": "B", "Word": "W", "Int": "W", "DWord": "D", "DInt": "D", "Real": "D"}.get(typ, "")
        if area in ("T", "C"):
            return "%%%s%d" % (area, off)
        num = a.get("BlockNumber")
        pre = ("%%DB%s." % num) if num and area in ("DB", "DI") else "%"
        if area in ("DB", "DI"):
            area = "DB" + ("X" if not size else size)
            return "%s%s%d%s" % (pre, area, off // 8, "" if size else ".%d" % (off % 8))
        return "%s%s%s%d%s" % (pre, area, size, off // 8, "" if size else ".%d" % (off % 8))
    if acc.get("Scope") == "Indirect":
        return "[" + (_stl_text(acc) or "indirect") + "]"
    return render_access(acc) + _stl_symbol_address(acc, warns if warns is not None else [])


def _stl_param_section(name):
    """Guess Input/Output/InOut from a parameter name when Section is absent."""
    n = (name or "").strip()
    if not n:
        return ""
    u = n.upper()
    if u in ("INOUT", "IN_OUT") or u.startswith("INOUT") or u.startswith("IN_OUT"):
        return "InOut"
    if u in ("OUT", "Q", "ENO", "RET_VAL") or re.match(r"^(OUT|Q)\d*$", u):
        return "Output"
    return "Input"


def parse_statement_list(inner, mapped=None):
    """Return (body_text, refs, warnings) for an STL <StatementList>. Never raises
    for unknown content; undecodable statements become '/* undecoded: ... */'."""
    lines, refs, warns = [], [], []

    def addref(acc, rw, how):
        path = symbol_path(acc)
        scope = acc.get("Scope", "")
        if path and scope in ("GlobalVariable", "LocalVariable"):
            refs.append(Ref(scope, path, rw, how))

    for stmt in inner:
        st = local(stmt.tag)
        if st in ("Comment", "LineComment"):
            lines.append("// " + _stl_text(stmt))
            continue
        if st != "StlStatement":
            lines.append("/* undecoded: %s */" % st)
            warns.append("STL: unknown element <%s>" % st)
            continue
        try:
            label, mnem, ops, comments, unknown = None, None, [], [], []
            orig, is_comment = None, False
            call = None
            for el in stmt:
                t = local(el.tag)
                if t == "LabelDeclaration":
                    lb = child(el, "Label")
                    label = (lb.get("Name") if lb is not None else None) or _stl_text(el) or "?"
                    for c in el:
                        if local(c.tag) in ("Comment", "LineComment"):
                            comments.append(_stl_text(c))
                elif t == "StlToken":
                    raw = el.get("Text") or ""
                    txt = STL_DISPLAY.get(raw, raw)
                    if mapped is not None and txt != raw:
                        mapped[raw] = txt
                    if raw == "EMPTY_LINE":
                        mnem = mnem or ""
                    elif raw == "COMMENT":
                        mnem = mnem or ""
                        is_comment = True
                    elif mnem:
                        ops.append(txt)   # e.g. second token such as a bracket
                    else:
                        mnem, orig = txt, raw
                        if txt and raw not in STL_REAL_TOKENS and txt not in STL_KNOWN:
                            warns.append("STL: unrecognised mnemonic %r (rendered as-is)" % txt)
                    for c in el:     # e.g. <Token Text="..."/> nested in StlToken (assumed)
                        ct = local(c.tag)
                        if ct == "Token" and c.get("Text"):
                            ops.append(c.get("Text"))
                        elif ct == "CallInfo":
                            call = c
                elif t == "Access" and (el.get("Scope") == "Call" or child(el, "CallInfo") is not None
                                        or child(el, "Instruction") is not None):
                    call = child(el, "CallInfo")
                    if call is None:
                        call = child(el, "Instruction")
                    if call is None:
                        unknown.append("Access[Scope=Call] without CallInfo")
                elif t in STL_META:
                    pass
                elif t == "Access" and (el.get("Scope") == "Label" or
                                        (child(el, "Label") is not None and symbol_path(el) is None)):
                    # Observed TIA Portal V19 Openness XML format: jump operand =
                    # <Access Scope="Label"><Label Name=..></Access>; not a tag ref
                    lb = child(el, "Label")
                    ops.append(lb.get("Name") or _stl_text(lb) or "?")
                elif t == "Access":
                    ops.append(_stl_operand(el, warns))
                    m = (mnem or "").upper()
                    how = "stl:" + (m or "?")
                    if orig and orig != mnem:
                        how = "stl:%s (%s)" % (orig, mnem)
                    if m in STL_WRITE:
                        addref(el, "W", how)
                    elif m in ("FP", "FN"):
                        addref(el, "RW", how)
                    else:
                        addref(el, "R", how)
                elif t == "Label":
                    nm = el.get("Name") or _stl_text(el) or "?"
                    if mnem and mnem.upper() in STL_JUMPS:
                        ops.append(nm)          # legacy tolerant form: direct jump target
                    else:
                        label = nm              # tolerant fallback (unverified): direct Label child = declaration
                elif t in ("Comment", "LineComment"):
                    comments.append(_stl_text(el))
                elif t == "CallInfo":
                    call = el
                elif t in ("Blank", "NewLine"):
                    pass
                else:
                    unknown.append(t)
            if call is not None:
                name = call.get("Name", "?")
                inst = child(call, "Instance")
                head = "CALL \"%s\"" % name
                if local(call.tag) == "Instruction" and call.get("Version"):
                    head += ", version %s" % call.get("Version")
                templates = []
                inst_attr = call.get("Instance") or call.get("InstanceName")
                if inst is None and inst_attr:
                    head += ", \"%s\"" % inst_attr.strip('"')
                for c in call:
                    ct = local(c.tag)
                    if ct == "Token" and (c.get("Text") or "").strip() not in STL_DELIM:
                        head += " " + c.get("Text").strip()
                    elif ct in ("LineComment", "Comment"):
                        comments.append(_stl_text(c))
                    elif ct == "TemplateValue":
                        templates.append("%s=%s" % (c.get("Name") or "?", c.get("Type") or _stl_text(c) or ""))
                if templates:
                    head += " [%s]" % ", ".join(templates)
                if inst is not None:
                    comps = [c.get("Name", "") for c in inst.iter() if local(c.tag) == "Component"]
                    if comps:
                        pfx = "#" if inst.get("Scope") == "LocalVariable" else ""
                        head += ", " + (pfx + ".".join(comps) if pfx else "\"%s\"%s" % (
                            comps[0], "".join("." + c for c in comps[1:])))
                lines.append(("%s: " % label if label else "") + head
                             + ("   // " + "; ".join(comments) if comments else ""))
                comments = []
                for prm in call.iter():
                    pt = local(prm.tag)
                    if pt not in ("Parameter", "NamelessParameter"):
                        continue
                    sec = prm.get("Section", "") or _stl_param_section(prm.get("Name"))
                    acc = child(prm, "Access")
                    val = _stl_operand(acc, warns) if acc is not None else (_stl_text(prm) or "")
                    if acc is not None:
                        w = sec in ("Output", "InOut")
                        addref(acc, "RW" if sec == "InOut" else ("W" if w else "R"),
                               "call_%s:%s" % ("output" if w else "input", name))
                    pname = prm.get("Name") if pt == "Parameter" else None
                    lines.append("   %s%s" % (("%s := " % pname) if pname else "", val))
                    if acc is None and pt == "Parameter" and not val:
                        lines[-1] = "   %s := " % pname
                label = None
                if comments:
                    lines.append("   // " + "; ".join(comments))
                if unknown:
                    lines.append("/* undecoded: %s */" % ", ".join(unknown))
                    warns.append("STL: undecoded child element(s) %s in CALL" % ", ".join(unknown))
                continue
            if mnem is None and not ops and not label and not comments:
                names = [local(e.tag) for e in stmt if local(e.tag) not in STL_META] or ["(empty StlStatement)"]
                lines.append("/* undecoded: %s */" % ", ".join(names))
                warns.append("STL: undecoded statement %s" % ", ".join(names))
                continue
            code = " ".join(x for x in [mnem or ""] + [" ".join(ops)] if x).strip()
            if (mnem or "").endswith("(") and ops:
                code = mnem + " ".join(ops)
            s = ("%s: " % label if label else "") + code
            if is_comment and not comments and not code:
                s = "//"
            if comments:
                s = (s + "   " if s.strip() else "") + "// " + "; ".join(comments)
            if unknown:
                s = (s + " " if s else "") + "/* undecoded: %s */" % ", ".join(unknown)
                warns.append("STL: undecoded child element(s) %s" % ", ".join(unknown))
            lines.append(s.rstrip())
        except Exception as e:  # never lose the network
            names = [local(x.tag) for x in stmt]
            lines.append("/* undecoded: %s */" % ", ".join(names))
            warns.append("STL: statement decode error %s" % e)
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines), refs, warns


def parse_block(root, blk_el, doc):
    al = child(blk_el, "AttributeList")
    doc.kind = "block"
    doc.block_type = BLOCK_TAGS[local(blk_el.tag)]
    doc.db_kind = DB_KIND.get(local(blk_el.tag))
    doc.name = text_of(al, "Name", "") or ""
    num = text_of(al, "Number")
    doc.number = int(num) if num and num.isdigit() else num
    doc.language = text_of(al, "ProgrammingLanguage")
    doc.version = text_of(al, "HeaderVersion")
    doc.author = text_of(al, "HeaderAuthor")
    doc.family = text_of(al, "HeaderFamily")
    doc.memory_layout = text_of(al, "MemoryLayout")
    doc.instance_of = text_of(al, "InstanceOfName")
    doc.title = multilingual(blk_el, "Title")
    doc.comment = multilingual(blk_el, "Comment")
    doc.interface = parse_interface(al)
    ol = child(blk_el, "ObjectList")
    n = 0
    for cu in (children(ol, "SW.Blocks.CompileUnit") if ol is not None else []):
        n += 1
        net = Network()
        net.number = n
        cal = child(cu, "AttributeList")
        net.language = text_of(cal, "ProgrammingLanguage", doc.language) or ""
        net.title = multilingual(cu, "Title")
        net.comment = multilingual(cu, "Comment")
        src = child(cal, "NetworkSource")
        if src is None or len(src) == 0:
            net.note = "Empty network (no NetworkSource)."
        else:
            inner = src[0]
            t = local(inner.tag)
            net.calls = _collect_calls(inner)
            net.boxes = _collect_boxes(inner)
            try:
                if t == "FlgNet":
                    net.body, net.refs = parse_flgnet(inner)
                elif t == "StructuredText":
                    net.body, net.refs = parse_structured_text(inner)
                elif t == "StatementList":
                    mapped = {}
                    net.body, net.refs, w = parse_statement_list(inner, mapped)
                    net.stl = "warn" if w else "ok"
                    net.note = ("STL decoded by %s %s (observed TIA Portal V19 Openness XML format; "
                                "indirect/constant operands UNVERIFIED); the source XML is authoritative."
                                % (GENERATOR, GENERATOR_VERSION))
                    if mapped:
                        net.note += " Internal TIA token names shown as standard mnemonics: %s." % ", ".join(
                            "`%s` = `%s`" % kv for kv in sorted(mapped.items()))
                    for x in w:
                        doc.warnings.append("%s network %d: %s" % (doc.name, n, x))
                else:
                    net.note = ("Network source type '%s' is not decoded by %s %s; "
                                "consult the source XML." % (t, GENERATOR, GENERATOR_VERSION))
                    doc.warnings.append("%s network %d: undecoded source type %s" % (doc.name, n, t))
            except Exception as e:  # keep going; report it
                net.note = "Decode error: %s" % e
                doc.warnings.append("%s network %d: decode error %s" % (doc.name, n, e))
        doc.networks.append(net)


def parse_tech_object(root, el, doc):
    """Parse a technology-object instance DB (SimaticML, not SW.Blocks.GlobalDB).

    Public Openness docs describe the same Interface/Sections/Member shape as a
    user DB, plus Name, Number, InstanceOfName, OfSystemLibElement,
    OfSystemLibVersion, and ParameterData. Those attributes may sit in
    AttributeList (like other SimaticML) or as direct children of the TO
    element; both layouts are accepted.
    """
    al = child(el, "AttributeList")
    src = al if al is not None else el
    doc.kind = "block"
    doc.block_type = "DB"
    doc.db_kind = "TechnologicalInstanceDB"
    doc.name = text_of(src, "Name", "") or text_of(el, "Name", "") or ""
    num = text_of(src, "Number") or text_of(el, "Number")
    doc.number = int(num) if num and str(num).lstrip("-").isdigit() else num
    doc.language = text_of(src, "ProgrammingLanguage") or text_of(el, "ProgrammingLanguage")
    doc.version = (text_of(src, "HeaderVersion") or text_of(src, "OfSystemLibVersion")
                   or text_of(el, "OfSystemLibVersion"))
    doc.author = text_of(src, "HeaderAuthor")
    doc.family = text_of(src, "HeaderFamily") or text_of(src, "OfSystemLibElement") or text_of(el, "OfSystemLibElement")
    doc.memory_layout = text_of(src, "MemoryLayout") or text_of(el, "MemoryLayout")
    doc.instance_of = text_of(src, "InstanceOfName") or text_of(el, "InstanceOfName")
    doc.to_type = text_of(src, "OfSystemLibElement") or text_of(el, "OfSystemLibElement") or doc.instance_of
    doc.to_version = text_of(src, "OfSystemLibVersion") or text_of(el, "OfSystemLibVersion")
    doc.title = multilingual(el, "Title")
    doc.comment = multilingual(el, "Comment")
    doc.interface = parse_interface(src)
    if not doc.interface:
        doc.interface = parse_interface(el)


def parse_udt(el, doc):
    al = child(el, "AttributeList")
    doc.kind = "udt"
    doc.block_type = "UDT"
    doc.name = text_of(al, "Name", "") or ""
    doc.version = text_of(al, "HeaderVersion")      # often absent for PLC data types
    doc.author = text_of(al, "HeaderAuthor")
    doc.family = text_of(al, "HeaderFamily")
    doc.title = multilingual(el, "Title")
    doc.comment = multilingual(el, "Comment")
    doc.interface = parse_interface(al)


def udt_ref(dtype):
    """'"UDT_X"' -> 'UDT_X'; 'Array[0..3] of "UDT_X"' -> 'UDT_X'; else None."""
    m = re.search(r'"([^"]+)"\s*$', dtype or "")
    return m.group(1) if m else None


def parse_tag_table(tt_el, doc):
    al = child(tt_el, "AttributeList")
    doc.kind = "tag_table"
    doc.name = text_of(al, "Name", "") or ""
    ol = child(tt_el, "ObjectList")
    for t in (children(ol, "SW.Tags.PlcTag") if ol is not None else []):
        tal = child(t, "AttributeList")
        doc.tags.append({
            "name": text_of(tal, "Name", ""),
            "datatype": text_of(tal, "DataTypeName", ""),
            "address": text_of(tal, "LogicalAddress", ""),
            "comment": multilingual(t, "Comment"),
        })
    for t in (children(ol, "SW.Tags.PlcUserConstant") if ol is not None else []):
        tal = child(t, "AttributeList")
        doc.tags.append({
            "name": text_of(tal, "Name", ""),
            "datatype": text_of(tal, "DataTypeName", ""),
            "address": "constant=%s" % (text_of(tal, "Value", "") or ""),
            "comment": multilingual(t, "Comment"),
            "constant": True,
        })


def parse_file(path, rel, cpu):
    with open(path, "rb") as f:
        raw = f.read()
    doc = SourceDoc()
    doc.cpu = cpu
    doc.source_rel = rel.replace(os.sep, "/")
    doc.source_sha = sha256_bytes(raw)
    doc.content_sha = content_sha256(raw)
    root = ET.fromstring(raw)
    if local(root.tag) != "Document":
        return None
    eng = child(root, "Engineering")
    doc.tia_version = eng.get("version") if eng is not None else None
    di = child(root, "DocumentInfo")
    created = text_of(di, "Created") if di is not None else None
    if created:
        doc.export_ts, doc.export_ts_source = created, "xml:DocumentInfo/Created"
    else:
        mt = _dt.datetime.fromtimestamp(os.path.getmtime(path), _dt.timezone.utc)
        doc.export_ts = mt.replace(microsecond=0).isoformat().replace("+00:00", "Z")
        doc.export_ts_source = "file_mtime"
    for el in root:
        t = local(el.tag)
        if t in BLOCK_TAGS:
            parse_block(root, el, doc)
            return doc
        if t in TO_TAGS:
            parse_tech_object(root, el, doc)
            return doc
        if t == "SW.Tags.PlcTagTable":
            parse_tag_table(el, doc)
            return doc
        if t == "SW.Types.PlcStruct":
            parse_udt(el, doc)
            return doc
    return None


# --------------------------------------------------------- catalog / xref
class Catalog(object):
    def __init__(self):
        self.entries = {}   # key (cpu, name) -> dict

    def add(self, cpu, kind, name, container, address, dtype, comment, start, src_doc):
        key = (cpu, name)
        self.entries[key] = {
            "tag_id": "%s:%s" % (cpu, name), "cpu": cpu, "kind": kind, "name": name,
            "container": container, "address": address, "datatype": dtype,
            "comment": comment, "start_value": start,
            "defined_in_doc": src_doc.doc_id, "source_path": src_doc.source_rel,
            "source_sha256": src_doc.source_sha,
            "readers": set(), "writers": set(), "access_methods": set(), "note": None,
        }
        return self.entries[key]

    def lookup(self, cpu, path):
        """Resolve a global symbol path to a catalog entry (longest prefix).

        A kind=='db' container row matches only the bare DB name, not a
        DB.Member path: missing members stay unresolved rather than
        collapsing to the DB itself. Member/tag prefixes still match so
        a UDT field like DB.Timeouts.Home can resolve to DB.Timeouts
        when the leaf was not indexed.
        """
        parts = path.split(".")
        for i in range(len(parts), 0, -1):
            key = (cpu, ".".join(parts[:i]))
            e = self.entries.get(key)
            if e is None:
                continue
            if e.get("kind") == "db" and i < len(parts):
                continue
            return e
        # array element: 'Arr[]' -> try without []
        stripped = ".".join(p.replace("[]", "") for p in parts)
        if stripped != path:
            return self.lookup(cpu, stripped)
        return None


def build_catalog(docs):
    cat = Catalog()
    udts = {(d.cpu, d.name): d for d in docs if d.kind == "udt"}

    def expand(d, full, opt, udt_name, depth):
        """DB member typed by a UDT but exported without its sub-members: expand from the UDT doc.
        u.interface is already flattened (Struct children appear as 'A.B'); nested UDTs recurse."""
        u = udts.get((d.cpu, udt_name))
        if u is None or depth > 8:
            return
        for (_sec, mname, mdt, mcm, msv) in u.interface:
            sub_full = "%s.%s" % (full, mname)
            if (d.cpu, sub_full) in cat.entries:
                continue
            addr = ("\"%s\".%s (optimized, symbolic only)" % (d.name, sub_full.split(".", 1)[1])) if opt \
                else ("\"%s\".%s (DB%s, standard access; offset not in export)" % (d.name, sub_full.split(".", 1)[1], d.number))
            e = cat.add(d.cpu, "db_member", sub_full, d.name, addr, mdt, mcm, msv, d)
            e["note"] = "expanded from UDT %s (%s)" % (udt_name, u.doc_id)
            inner = udt_ref(mdt)
            if inner and not any(n.startswith(mname + ".") for (_s, n, _t, _c, _v) in u.interface):
                expand(d, sub_full, opt, inner, depth + 1)
    for d in docs:
        if d.kind == "tag_table":
            for t in d.tags:
                cat.add(d.cpu, "global_constant" if t.get("constant") else "global_tag",
                        t["name"], d.name, t["address"], t["datatype"], t["comment"], None, d)
        elif d.kind == "block" and d.block_type == "DB":
            opt = (d.memory_layout or "").lower() == "optimized"
            for (section, name, dtype, comment, start) in d.interface:
                if section in ("Static", "Input", "Output", "InOut", "None", ""):
                    full = "%s.%s" % (d.name, name)
                    addr = ("\"%s\".%s (optimized, symbolic only)" % (d.name, name)) if opt \
                        else ("\"%s\".%s (DB%s, standard access; offset not in export)"
                              % (d.name, name, d.number))
                    cat.add(d.cpu, "db_member", full, d.name, addr, dtype, comment, start, d)
            names = [n for (_s, n, _t, _c, _v) in d.interface]
            for (section, name, dtype, comment, start) in d.interface:
                u = udt_ref(dtype)
                if u and not any(n.startswith(name + ".") for n in names):
                    expand(d, "%s.%s" % (d.name, name), opt, u, 0)
            # A reference to the DB itself (no member) should resolve.
            # Members are keyed as 'DB.Member'; without a container row,
            # lookup of the bare DB name misses even when the DB was exported.
            if (d.cpu, d.name) not in cat.entries:
                addr = ("\"%s\" (optimized, symbolic only)" % d.name) if opt \
                    else ("\"%s\" (DB%s, standard access; offset not in export)"
                          % (d.name, d.number))
                cat.add(d.cpu, "db", d.name, d.name, addr, "DB", d.comment or "", None, d)
    # UDT usage (any block/UDT interface member typed by the UDT)
    for d in docs:
        if d.kind not in ("block", "udt"):
            continue
        for (section, name, dtype, _c, _v) in d.interface:
            u = udt_ref(dtype)
            if u and (d.cpu, u) in udts:
                udts[(d.cpu, u)].udt_used_by.append((d, name, section))
    return cat


def cross_reference(docs, cat):
    unresolved = {}
    for d in docs:
        if d.kind != "block":
            continue
        for net in d.networks:
            net.resolved = []
            for r in net.refs:
                if r.scope != "GlobalVariable":
                    net.resolved.append((r, None))
                    continue
                e = cat.lookup(d.cpu, r.path)
                net.resolved.append((r, e))
                nid = "%s#N%d" % (d.name, net.number)
                if e is None:
                    unresolved.setdefault((d.cpu, r.path), set()).add(nid)
                    continue
                if "R" in r.rw:
                    e["readers"].add(nid)
                if "W" in r.rw:
                    e["writers"].add(nid)
                e["access_methods"].add(r.how.split(":")[0])
    return unresolved


def load_export_skip_reasons(in_root):
    """Map skipped export items to a reason code from export_log.json, if present.

    Keys are (cpu, name) when the log entry has a cpu, plus (None, name) as a
    fallback. Values are 'know_how_protected' or 'export_skipped'. Missing or
    unreadable logs yield an empty map; convert still works without them.
    """
    reasons = {}
    path = os.path.join(in_root, "export_log.json")
    if not in_root or not os.path.isfile(path):
        return reasons
    try:
        with open(path, encoding="utf-8-sig") as f:
            log = json.load(f)
    except (OSError, ValueError, TypeError):
        return reasons
    if not isinstance(log, dict):
        return reasons
    for e in log.get("entries") or []:
        if not isinstance(e, dict):
            continue
        if (e.get("status") or "").strip().lower() not in ("skip", "skipped"):
            continue
        item = e.get("item")
        if not item:
            continue
        msg = (e.get("message") or "").lower()
        reason = "know_how_protected" if ("know-how" in msg or "knowhow" in msg) else "export_skipped"
        cpu = e.get("cpu") or None
        reasons[(None, item)] = reason
        if cpu:
            reasons[(cpu, item)] = reason
    return reasons


def unresolved_reason(cpu, symbol, cat, skip_reasons):
    """Why catalog lookup missed this global-symbol path."""
    first = symbol.split(".")[0]
    skip = (skip_reasons or {}).get((cpu, first)) or (skip_reasons or {}).get((None, first))
    if skip:
        return skip
    if cat.lookup(cpu, first) is not None:
        return "member_not_in_export"
    return "container_not_in_export" if "." in symbol else "not_in_export"


# ------------------------------------------------- catalog write (0.5.0)
ARRAY_DTYPE_RE = re.compile(r"^Array\[(.+?)\]\s+of\s+(.+)$", re.I)
ARRAY_INDEX_RE = re.compile(r"\[(\d+)\]")


def catalog_options(args):
    """Return (mode, depth, max_rows). mode is 'full' or 'compact'."""
    full = bool(getattr(args, "catalog_full", False))
    depth = getattr(args, "catalog_depth", DEFAULT_CATALOG_DEPTH)
    if depth is None:
        depth = DEFAULT_CATALOG_DEPTH
    max_rows = getattr(args, "catalog_max_rows", DEFAULT_CATALOG_MAX_ROWS)
    if max_rows is None:
        max_rows = DEFAULT_CATALOG_MAX_ROWS
    if full:
        return "full", None, max_rows
    if depth < 0:
        depth = 0
    return "compact", depth, max_rows


def member_rel(name, container):
    """'DB_X.Foo.Bar' with container 'DB_X' -> 'Foo.Bar'."""
    if container and (name == container or name.startswith(container + ".")):
        return name[len(container) + 1:] if name != container else ""
    return name


def member_depth(name, container=None):
    rel = member_rel(name, container) if container else name
    if not rel:
        return 0
    return len(rel.split("."))


def is_array_element(name, container=None):
    rel = member_rel(name, container) if container else name
    return bool(ARRAY_INDEX_RE.search(rel or ""))


def array_root_name(name):
    """'DB.Motors[0].Speed' -> 'DB.Motors'; no index -> None."""
    m = re.match(r"^(.*)\[\d+\].*$", name or "")
    return m.group(1) if m and m.group(1) else None


def parse_array_dtype(dtype):
    """'Array[0..3] of Int' -> ('0..3', 'Int'); else (None, None)."""
    m = ARRAY_DTYPE_RE.match((dtype or "").strip())
    if not m:
        return None, None
    return m.group(1).replace(" ", ""), m.group(2).strip()


def bounds_element_count(bounds):
    m = re.match(r"^(-?\d+)\.\.(-?\d+)$", bounds or "")
    if not m:
        return None
    lo, hi = int(m.group(1)), int(m.group(2))
    return hi - lo + 1 if hi >= lo else None


def build_immediate_child_counts(cat):
    """Map (cpu, parent name) -> number of distinct immediate child segments.

    Built in one pass so annotate_structure is O(entries) instead of
    O(candidates * entries). Matches immediate_child_count() exactly:
    children of N are the first dotted segments of names that start with N + '.'.
    """
    kids = {}
    for (cpu, name) in cat.entries:
        start = 0
        while True:
            dot = name.find(".", start)
            if dot < 0:
                break
            parent = name[:dot]
            first = name[dot + 1:].split(".", 1)[0]
            if first:
                kids.setdefault((cpu, parent), set()).add(first)
            start = dot + 1
    return {key: len(seg) for key, seg in kids.items()}


def immediate_child_count(cat, cpu, name, counts=None):
    if counts is not None:
        return counts.get((cpu, name), 0)
    prefix = name + "."
    kids = set()
    for (c, n) in cat.entries:
        if c == cpu and n.startswith(prefix):
            first = n[len(prefix):].split(".", 1)[0]
            if first:
                kids.add(first)
    return len(kids)


def copy_entry(e, **extra):
    row = {
        "tag_id": e["tag_id"], "cpu": e["cpu"], "kind": e["kind"], "name": e["name"],
        "container": e["container"], "address": e["address"], "datatype": e["datatype"],
        "comment": e["comment"], "start_value": e["start_value"],
        "defined_in_doc": e["defined_in_doc"], "source_path": e["source_path"],
        "source_sha256": e["source_sha256"],
        "readers": set(e["readers"]), "writers": set(e["writers"]),
        "access_methods": set(e["access_methods"]), "note": e.get("note"),
        "member_count": extra.get("member_count", e.get("member_count", 0)),
        "array_bounds": extra.get("array_bounds", e.get("array_bounds")),
    }
    for k, v in extra.items():
        row[k] = v
    return row


def annotate_structure(row, cat, child_counts=None):
    """Set member_count and array_bounds on a catalog row (in place)."""
    if row.get("_synth"):
        return row
    bounds, _of = parse_array_dtype(row.get("datatype"))
    if bounds:
        row["array_bounds"] = bounds
        n = bounds_element_count(bounds)
        row["member_count"] = n if n is not None else immediate_child_count(
            cat, row["cpu"], row["name"], child_counts)
        return row
    row["array_bounds"] = row.get("array_bounds")
    row["member_count"] = immediate_child_count(cat, row["cpu"], row["name"], child_counts)
    return row


def synthesize_array_parents(cat, included, depth):
    """If compact mode skipped Arr[0], Arr[1] and no Arr parent exists, add one row."""
    included_keys = {(e["cpu"], e["name"]) for e in included}
    groups = {}
    for e in cat.entries.values():
        if e["kind"] != "db_member" or not is_array_element(e["name"], e.get("container")):
            continue
        root = array_root_name(e["name"])
        if not root:
            continue
        if (e["cpu"], root) in cat.entries or (e["cpu"], root) in included_keys:
            continue
        if depth is not None and member_depth(root, e.get("container")) > depth:
            continue
        groups.setdefault((e["cpu"], root), []).append(e)
    new = []
    for (cpu, root), elems in groups.items():
        if (cpu, root) in included_keys:
            continue
        indices = []
        for e in elems:
            rest = e["name"][len(root):]
            m = re.match(r"\[(\d+)\]", rest)
            if m:
                indices.append(int(m.group(1)))
        lo, hi = (min(indices), max(indices)) if indices else (None, None)
        bounds = "%s..%s" % (lo, hi) if lo is not None else None
        proto = elems[0]
        elem_dt = proto["datatype"]
        # if the element is a nested path (root[i].Field), the array element type is unknown/struct
        if any(("." in e["name"][len(root):]) for e in elems if e["name"].startswith(root)):
            # root[0].Field -> struct/UDT elements
            dtype = "Array[%s] of Struct" % bounds if bounds else proto["datatype"]
        else:
            dtype = "Array[%s] of %s" % (bounds, elem_dt) if bounds else ("Array of %s" % elem_dt)
        n_elem = (hi - lo + 1) if lo is not None else len({i for i in indices})
        addr = proto["address"]
        # keep a symbolic address on the array itself
        if proto["container"] and root.startswith(proto["container"] + "."):
            rel = root[len(proto["container"]) + 1:]
            if "(optimized" in (addr or ""):
                addr = "\"%s\".%s (optimized, symbolic only)" % (proto["container"], rel)
            elif addr:
                addr = re.sub(r"(\.[A-Za-z_][\w.]*)", "." + rel, addr, count=1) if False else (
                    "\"%s\".%s (DB address; array not expanded)" % (proto["container"], rel)
                )
        row = {
            "tag_id": "%s:%s" % (cpu, root), "cpu": cpu, "kind": "db_member", "name": root,
            "container": proto["container"], "address": addr, "datatype": dtype,
            "comment": proto.get("comment") or "", "start_value": None,
            "defined_in_doc": proto["defined_in_doc"], "source_path": proto["source_path"],
            "source_sha256": proto["source_sha256"],
            "readers": set(), "writers": set(), "access_methods": set(),
            "note": "array elements collapsed (not expanded)",
            "member_count": n_elem, "array_bounds": bounds, "_synth": True,
        }
        new.append(row)
        included_keys.add((cpu, root))
    return new


def index_db_members(cat):
    """Group db_member entries by (cpu, container) and (cpu, first name segment)."""
    by_container = {}
    by_top = {}
    for e in cat.entries.values():
        if e["kind"] != "db_member":
            continue
        cpu = e["cpu"]
        cont = e.get("container")
        if cont:
            by_container.setdefault((cpu, cont), []).append(e)
        if e["name"]:
            by_top.setdefault((cpu, e["name"].split(".", 1)[0]), []).append(e)
    return by_container, by_top


def _iter_db_members(d, cat, member_index=None):
    """Entries that may belong to DB d, with the same filters as the old full scan."""
    if member_index is None:
        members = cat.entries.values()
    else:
        by_container, by_top = member_index
        seen = set()
        members = []
        for e in by_container.get((d.cpu, d.name), []):
            i = id(e)
            if i not in seen:
                seen.add(i)
                members.append(e)
        for e in by_top.get((d.cpu, d.name), []):
            i = id(e)
            if i not in seen:
                seen.add(i)
                members.append(e)
    for e in members:
        if e["cpu"] != d.cpu or e["kind"] != "db_member":
            continue
        if e["container"] != d.name and not (e["name"] == d.name or e["name"].startswith(d.name + ".")):
            continue
        if not (e["name"] == d.name or e["name"].startswith(d.name + ".")):
            continue
        if e.get("container") != d.name and not e["name"].startswith(d.name + "."):
            continue
        if e["name"].startswith(d.name + ".") or e["name"] == d.name:
            yield e


def make_db_row(d, cat, member_index=None):
    opt = (d.memory_layout or "").lower() == "optimized"
    addr = ("\"%s\" (optimized, symbolic only)" % d.name) if opt \
        else ("\"%s\" (DB%s, standard access; offset not in export)" % (d.name, d.number))
    row = {
        "tag_id": "%s:%s" % (d.cpu, d.name), "cpu": d.cpu, "kind": "db", "name": d.name,
        "container": d.name, "address": addr, "datatype": "DB",
        "comment": d.comment or "", "start_value": None,
        "defined_in_doc": d.doc_id, "source_path": d.source_rel, "source_sha256": d.source_sha,
        "readers": set(), "writers": set(), "access_methods": set(), "note": None,
        "member_count": 0, "array_bounds": None,
    }
    tops = set()
    for e in _iter_db_members(d, cat, member_index):
        rel = member_rel(e["name"], d.name)
        if rel:
            top = rel.split(".", 1)[0]
            # collapse array elements into the array name
            top = ARRAY_INDEX_RE.sub("", top) or top
            if top:
                tops.add(top)
        row["readers"] |= e["readers"]
        row["writers"] |= e["writers"]
        row["access_methods"] |= e["access_methods"]
    row["member_count"] = len(tops)
    # Bare-DB references attach to the catalog container row, not a member.
    existing = cat.entries.get((d.cpu, d.name))
    if existing is not None and existing.get("kind") == "db":
        row["readers"] |= existing["readers"]
        row["writers"] |= existing["writers"]
        row["access_methods"] |= existing["access_methods"]
    return row


def rollup_descendant_access(cat, candidates, written_keys):
    """Union readers/writers/access_methods from omitted descendants onto each row.

    Same result as scanning every catalog entry for each candidate, but one
    pass over the catalog: each omitted entry is rolled up to every written
    ancestor whose name is a dotted prefix of the entry name.
    """
    row_by_key = {(row["cpu"], row["name"]): row for row in candidates}
    for e in cat.entries.values():
        if (e["cpu"], e["name"]) in written_keys:
            continue
        name = e["name"]
        cpu = e["cpu"]
        start = 0
        while True:
            dot = name.find(".", start)
            if dot < 0:
                break
            row = row_by_key.get((cpu, name[:dot]))
            if row is not None:
                row["readers"] |= e["readers"]
                row["writers"] |= e["writers"]
                row["access_methods"] |= e["access_methods"]
            start = dot + 1


def select_catalog_entries(cat, docs, mode, depth, max_rows, warnings):
    """Pick the rows that go into tags_catalog.* (copies). Block Markdown still uses `cat`."""
    child_counts = build_immediate_child_counts(cat)
    globals_ = [copy_entry(e) for e in cat.entries.values()
                if e["kind"] in ("global_tag", "global_constant")]
    if mode == "full":
        members = [copy_entry(e) for e in cat.entries.values() if e["kind"] == "db_member"]
        candidates = globals_ + members
        for row in candidates:
            annotate_structure(row, cat, child_counts)
    elif depth == 0:
        member_index = index_db_members(cat)
        dbs = [make_db_row(d, cat, member_index) for d in docs if d.kind == "block" and d.block_type == "DB"]
        candidates = globals_ + dbs
        for row in candidates:
            if row["kind"] != "db":
                annotate_structure(row, cat, child_counts)
    else:
        members = []
        for e in cat.entries.values():
            if e["kind"] != "db_member":
                continue
            if is_array_element(e["name"], e.get("container")):
                continue
            if member_depth(e["name"], e.get("container")) <= depth:
                members.append(copy_entry(e))
        members.extend(synthesize_array_parents(cat, members, depth))
        candidates = globals_ + members
        for row in candidates:
            annotate_structure(row, cat, child_counts)

    candidates.sort(key=lambda x: (x["cpu"], x["kind"], x["name"]))
    truncated = False
    if max_rows is not None and max_rows >= 0 and len(candidates) > max_rows:
        truncated = True
        warnings.append("tag catalog truncated at %d rows (--catalog-max-rows); remaining members omitted"
                        % max_rows)
        candidates = candidates[:max_rows]

    written_keys = {(e["cpu"], e["name"]) for e in candidates}
    if mode != "full":
        rollup_descendant_access(cat, candidates, written_keys)
    return candidates, truncated


class _HashWriter(object):
    """Text file writer that tracks a UTF-8 SHA-256 as it goes (bounded memory)."""
    def __init__(self, path):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self._f = open(path, "w", encoding="utf-8", newline="")
        self._h = hashlib.sha256()

    def write(self, s):
        if not s:
            return
        self._f.write(s)
        self._h.update(s.encode("utf-8"))

    def close(self):
        self._f.close()
        return self._h.hexdigest()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self._f.close()


def catalog_row_out(e):
    return {
        "tag_id": e["tag_id"], "cpu": e["cpu"], "kind": e["kind"], "name": e["name"],
        "container": e["container"], "address": e["address"], "datatype": e["datatype"],
        "comment": e["comment"], "start_value": e["start_value"],
        "read_by_networks": sorted(e["readers"]),
        "written_by_networks": sorted(e["writers"]),
        "read_by_blocks": sorted({n.split("#")[0] for n in e["readers"]}),
        "written_by_blocks": sorted({n.split("#")[0] for n in e["writers"]}),
        "access_methods": sorted(e["access_methods"]), "note": e.get("note"),
        "member_count": e.get("member_count") if e.get("member_count") is not None else 0,
        "array_bounds": e.get("array_bounds"),
        "defined_in_doc": e["defined_in_doc"], "source_path": e["source_path"],
        "source_sha256": e["source_sha256"],
    }


def write_catalog_files(out, rows, mode, depth, truncated):
    """Stream-write tags_catalog.csv and tags_catalog.json. Returns (csv_sha, json_sha)."""
    out_rows = [catalog_row_out(e) for e in rows]
    cols = ["tag_id", "cpu", "kind", "name", "container", "address", "datatype", "comment",
            "start_value", "read_by_blocks", "written_by_blocks", "read_by_networks",
            "written_by_networks", "access_methods", "note", "member_count", "array_bounds",
            "defined_in_doc", "source_path", "source_sha256"]
    csv_path = os.path.join(out, "tags_catalog.csv")
    with _HashWriter(csv_path) as hw:
        w = csv.writer(hw, lineterminator="\n")
        # csv.writer calls write() with complete lines; HashWriter.write is compatible
        w.writerow(cols)
        for r in out_rows:
            w.writerow([";".join(r[c]) if isinstance(r[c], list) else ("" if r[c] is None else r[c]) for c in cols])
        csv_sha = hw.close()

    json_path = os.path.join(out, "tags_catalog.json")
    meta = {
        "schema": CATALOG_SCHEMA,
        "count": len(out_rows),
        "catalog_mode": mode,
        "catalog_depth": depth,
        "truncated": bool(truncated),
    }
    with _HashWriter(json_path) as hw:
        hw.write("{\n")
        hw.write('  "schema": %s,\n' % json.dumps(meta["schema"]))
        hw.write('  "count": %d,\n' % meta["count"])
        hw.write('  "catalog_mode": %s,\n' % json.dumps(meta["catalog_mode"]))
        hw.write('  "catalog_depth": %s,\n' % json.dumps(meta["catalog_depth"]))
        hw.write('  "truncated": %s,\n' % ("true" if meta["truncated"] else "false"))
        hw.write('  "tags": [')
        if out_rows:
            hw.write("\n")
            for i, r in enumerate(out_rows):
                chunk = json.dumps(r, indent=2, ensure_ascii=False)
                chunk = "\n".join(("    " + line) for line in chunk.split("\n"))
                if i:
                    hw.write(",\n")
                hw.write(chunk)
            hw.write("\n  ")
        hw.write("]\n}\n")
        json_sha = hw.close()
    return csv_sha, json_sha, out_rows


# ------------------------------------------------------------- rendering
DOC_KIND_FOLDER = {"block": "blocks", "tag_table": "tags", "udt": "types"}
DOC_KIND_ID = {"block": "block", "tag_table": "tagtable", "udt": "udt"}


def doc_paths(d):
    if getattr(d, "db_kind", None) == "TechnologicalInstanceDB":
        folder = "technology_objects"
    else:
        folder = DOC_KIND_FOLDER[d.kind]
    return "cpus/%s/%s/%s.md" % (slug(d.cpu), folder, slug(d.name))


def common_fm(d, ctx):
    return {
        "doc_id": d.doc_id,
        "doc_type": d.kind,
        "title": (("Technology object %s" % d.name)
                  if getattr(d, "db_kind", None) == "TechnologicalInstanceDB"
                  else (("%s %s%s" % (d.name, d.block_type or "", d.number if d.number is not None else "")).strip()
                        if d.kind == "block" else ("PLC data type %s" % d.name if d.kind == "udt"
                                                   else "PLC tag table %s" % d.name))),
        "cpu": d.cpu,
        "cpu_model": ctx["cpu_models"].get(d.cpu),
        "tia_project": ctx["project"],
        "project_version": ctx["project_version"],
        "project_last_modified": ctx.get("project_last_modified"),
        "project_export_time": ctx.get("project_export_time"),
        "tia_version": d.tia_version,
        "block_name": d.name if d.kind in ("block", "udt") else None,
        "block_number": d.number if d.kind == "block" else None,
        "block_type": d.block_type,
        "block_language": d.language,
        "block_version": d.version,
        "tag_table": d.name if d.kind == "tag_table" else None,
        "export_timestamp": d.export_ts,
        "export_timestamp_source": d.export_ts_source,
        "source_path": d.source_rel,
        "source_sha256": d.source_sha,
        "source_content_sha256": d.content_sha,
        "generator": "%s %s" % (GENERATOR, GENERATOR_VERSION),
        "knowledge_class": "Retrieved",
        "provenance_note": "Static offline TIA export; not live plant state.",
    }


def cite_line(d, extra=None):
    s = "doc_id `%s`" % d.doc_id
    if extra:
        s += ", %s" % extra
    s += ", source `%s` content-sha256 `%s`" % (d.source_rel, d.content_sha[:12])
    if d.version:
        s += ", block version %s" % d.version
    if d.export_ts:
        s += ", exported %s" % d.export_ts
    return "> Cite: " + s


def render_block(d, ctx, cat):
    fm = common_fm(d, ctx)
    if d.db_kind:
        fm["db_kind"] = d.db_kind
    if d.instance_of:
        fm["instance_of"] = d.instance_of
    if getattr(d, "to_type", None):
        fm["to_type"] = d.to_type
    if getattr(d, "to_version", None):
        fm["to_version"] = d.to_version
    fm["memory_layout"] = d.memory_layout
    fm["network_ids"] = ["%s#N%d" % (d.name, n.number) for n in d.networks]
    o = io.StringIO()
    o.write(front_matter(fm))
    if getattr(d, "db_kind", None) == "TechnologicalInstanceDB":
        hdr = "Technology object %s" % (d.number if d.number is not None else "")
        lang = d.to_type or d.language or "TO"
    else:
        hdr = "%s %s%s" % (d.block_type, d.number if d.number is not None else "", "")
        lang = d.language or "?"
    o.write("\n# %s \"%s\" (%s) - CPU %s\n\n" % (hdr.strip(), d.name, lang, d.cpu))
    o.write("<a id=\"%s\"></a>\n\n" % html_anchor(d.name))
    o.write("- **Block:** %s %s `%s`  \n" % (d.block_type, d.number, d.name))
    o.write("- **CPU:** %s%s  \n" % (d.cpu, (" (%s)" % ctx["cpu_models"][d.cpu]) if ctx["cpu_models"].get(d.cpu) else ""))
    o.write("- **Language:** %s; **Version:** %s; **Author:** %s; **Family:** %s  \n"
            % (d.language or "n/a", d.version or "n/a", d.author or "n/a", d.family or "n/a"))
    if d.instance_of:
        o.write("- **Instance of:** %s  \n" % d.instance_of)
    if getattr(d, "db_kind", None) == "TechnologicalInstanceDB":
        o.write("- **Technology object type:** %s  \n" % (d.to_type or d.instance_of or "n/a"))
        if d.to_version:
            o.write("- **Technology object version:** %s  \n" % d.to_version)
    o.write("- **Memory layout:** %s  \n" % (d.memory_layout or "n/a"))
    o.write("- **TIA project:** %s (project version %s, TIA %s)  \n"
            % (ctx["project"] or "unknown", ctx["project_version"] or "unknown", d.tia_version or "unknown"))
    if d.title:
        o.write("- **Title:** %s  \n" % d.title)
    o.write("\n%s\n" % cite_line(d))
    if d.comment:
        o.write("\n**Block comment:** %s\n" % d.comment)

    if d.interface:
        o.write("\n## %s %s \"%s\" @ CPU %s - Interface\n\n" % (d.block_type, d.number, d.name, d.cpu))
        o.write("<a id=\"%s-interface\"></a>\n\n" % html_anchor(d.name))
        if d.block_type == "DB":
            o.write("| Section | Member | Datatype | Start value | Comment | Read in | Written in |\n"
                    "|---|---|---|---|---|---|---|\n")
            for (sec, name, dt, cm, sv) in d.interface:
                e = cat.entries.get((d.cpu, "%s.%s" % (d.name, name)), {})
                o.write("| %s | %s | %s | %s | %s | %s | %s |\n" % tuple(md_escape_cell(x) for x in (
                    sec, name, dt, sv, cm, ", ".join(sorted(e.get("readers", []))) or "-",
                    ", ".join(sorted(e.get("writers", []))) or "-")))
        else:
            o.write("| Section | Name | Datatype | Start value | Comment |\n|---|---|---|---|---|\n")
            for (sec, name, dt, cm, sv) in d.interface:
                o.write("| %s | %s | %s | %s | %s |\n" % tuple(md_escape_cell(x) for x in (sec, name, dt, sv, cm)))
        o.write("\n%s\n" % cite_line(d, "section `interface`"))

    for net in d.networks:
        nid = "%s#N%d" % (d.name, net.number)
        title = net.title or "(untitled)"
        o.write("\n## %s %s \"%s\" @ CPU %s - Network %d: %s\n\n"
                % (d.block_type, d.number, d.name, d.cpu, net.number, title))
        o.write("<a id=\"%s\"></a>\n\n" % html_anchor(nid))
        o.write("- **Network ID:** `%s` (full: `%s#N%d`)  \n" % (nid, d.doc_id, net.number))
        o.write("- **Block:** %s %s `%s`, CPU `%s`, language %s  \n"
                % (d.block_type, d.number, d.name, d.cpu, net.language or "?"))
        o.write("- **Network title:** %s  \n" % title)
        o.write("- **Network comment:** %s\n" % (net.comment or "(none)"))
        if net.note:
            o.write("\n_Note:_ %s\n" % net.note)
        if net.body:
            fence = {"SCL": "scl", "STL": "stl"}.get(net.language, "text")
            if net.language in ("LAD", "FBD"):
                o.write("\nLogic (decoded %s parts; pin = connected operands):\n" % net.language)
            o.write("\n```%s\n%s\n```\n" % (fence, net.body))
        res = getattr(net, "resolved", [])
        if res:
            o.write("\nOperands in this network:\n\n")
            o.write("| Operand | Access | How | Address | Datatype | Comment |\n|---|---|---|---|---|---|\n")
            merged = {}
            for r, e in res:
                k = (r.scope, r.path)
                m = merged.setdefault(k, {"r": r, "e": e, "rw": set(), "how": []})
                m["rw"].update(r.rw)
                if r.how not in m["how"]:
                    m["how"].append(r.how)
            for (scope, path), m in merged.items():
                rw = ("R" if "R" in m["rw"] else "") + ("W" if "W" in m["rw"] else "")
                how = md_escape_cell(", ".join(m["how"]))
                e = m["e"]
                if scope == "LocalVariable":
                    o.write("| #%s | %s | %s | local | | |\n" % (md_escape_cell(path), rw, how))
                elif e is None:
                    o.write("| \"%s\" | %s | %s | unresolved (not in export) | | |\n"
                            % (md_escape_cell(path), rw, how))
                else:
                    o.write("| %s | %s | %s | %s | %s | %s |\n" % (
                        md_escape_cell(e["name"]), rw, how, md_escape_cell(e["address"]),
                        md_escape_cell(e["datatype"]), md_escape_cell(e["comment"])))
        o.write("\n%s\n" % cite_line(d, "network `%s`" % nid))
    return o.getvalue()


def render_udt(d, ctx, cat):
    fm = common_fm(d, ctx)
    fm["member_count"] = len(d.interface)
    fm["used_by"] = sorted({u.doc_id for (u, _m, _s) in d.udt_used_by})
    o = io.StringIO()
    o.write(front_matter(fm))
    o.write("\n# PLC data type (UDT) \"%s\" - CPU %s\n\n" % (d.name, d.cpu))
    o.write("<a id=\"%s\"></a>\n\n" % html_anchor(d.name))
    o.write("- **UDT:** `%s`  \n- **CPU:** %s  \n- **Version:** %s; **Author:** %s; **Family:** %s  \n"
            % (d.name, d.cpu, d.version or "n/a", d.author or "n/a", d.family or "n/a"))
    o.write("- **TIA project:** %s (project version %s, TIA %s)  \n"
            % (ctx["project"] or "unknown", ctx["project_version"] or "unknown", d.tia_version or "unknown"))
    if d.title:
        o.write("- **Title:** %s  \n" % d.title)
    o.write("\n%s\n" % cite_line(d))
    if d.comment:
        o.write("\n**UDT comment:** %s\n" % d.comment)
    o.write("\n## UDT \"%s\" @ CPU %s - Members\n\n" % (d.name, d.cpu))
    o.write("| Member | Datatype | Start value | Comment |\n|---|---|---|---|\n")
    for (_sec, name, dt, cm, sv) in d.interface:
        o.write("| %s | %s | %s | %s |\n" % tuple(md_escape_cell(x) for x in (name, dt, sv, cm)))
    o.write("\n%s\n" % cite_line(d, "section `members`"))
    o.write("\n## UDT \"%s\" @ CPU %s - Used by\n\n" % (d.name, d.cpu))
    if not d.udt_used_by:
        o.write("_Not used by any exported block, DB or UDT interface on this CPU._\n")
    else:
        o.write("| Used in | Kind | Member | Section |\n|---|---|---|---|\n")
        for (u, m, sec) in sorted(d.udt_used_by, key=lambda x: (x[0].doc_id, x[1])):
            kind = "%s %s" % (u.block_type, u.number) if u.kind == "block" else "UDT"
            o.write("| [%s](%s) | %s | %s | %s |\n" % (u.name, rel_link(d.out_path, u.out_path), kind,
                                                      md_escape_cell(m), sec))
    o.write("\n%s\n" % cite_line(d, "section `used_by`"))
    return o.getvalue()


# --------------------------------------------------------------- hardware
def _hw_nodes(dev):
    for it in dev.get("items") or []:
        for n in it.get("nodes") or []:
            yield it, n


def _hw_io_systems(dev, role):
    out = set()
    for it in dev.get("items") or []:
        for s in it.get("io_systems") or []:
            if s.get("role") == role and s.get("io_system"):
                out.add(s["io_system"])
    return out


def render_hw(cpu, hw, ctx):
    """Return (text, front matter) for cpus/<CPU>/hw.md, or None if the CPU is not in hardware.json."""
    plc = next((p for p in hw.get("plcs") or [] if p.get("cpu") == cpu), None)
    if plc is None:
        return None
    devices = hw.get("devices") or []
    dev = next((d for d in devices if d.get("name") == plc.get("device")), None)
    if dev is None:
        return None
    ctrl_sys = _hw_io_systems(dev, "controller")
    subnets = {n.get("subnet") for _i, n in _hw_nodes(dev) if n.get("subnet")}
    io_devs = [d for d in devices if d is not dev and _hw_io_systems(d, "device") & ctrl_sys]
    io_names = {d.get("name") for d in io_devs}
    peers = [d for d in devices if d is not dev and d.get("name") not in io_names
             and {n.get("subnet") for _i, n in _hw_nodes(d)} & subnets]
    doc_id = "%s/hw" % slug(cpu)
    fm = {
        "doc_id": doc_id, "doc_type": "hardware", "title": "Hardware %s" % cpu, "cpu": cpu,
        "cpu_model": ctx["cpu_models"].get(cpu) or plc.get("order_number"),
        "tia_project": ctx["project"], "project_version": ctx["project_version"],
        "project_last_modified": ctx.get("project_last_modified"),
        "project_export_time": ctx.get("project_export_time"),
        "device": plc.get("device"), "device_item": plc.get("device_item"),
        "firmware_version": plc.get("firmware_version"),
        "io_systems": sorted(ctrl_sys), "subnets": sorted(subnets),
        "io_devices": sorted(io_names),
        "peer_devices": sorted(d.get("name") for d in peers),
        "export_timestamp": hw.get("exported_utc"), "export_timestamp_source": "hardware.json:exported_utc",
        "source_path": ctx["hw_rel"], "source_sha256": ctx["hw_sha"],
        "source_content_sha256": ctx["hw_content_sha"],
        "generator": "%s %s" % (GENERATOR, GENERATOR_VERSION),
        "knowledge_class": "Retrieved",
        "provenance_note": "Configured hardware from the offline TIA project; not live network state.",
    }
    cite = "> Cite: doc_id `%s`, source `%s` content-sha256 `%s`, exported %s" % (
        doc_id, ctx["hw_rel"], (ctx["hw_content_sha"] or "")[:12], hw.get("exported_utc"))
    o = io.StringIO()
    o.write(front_matter(fm))
    o.write("\n# Hardware - CPU %s (device %s)\n\n" % (cpu, plc.get("device")))
    o.write("%s\n" % cite)

    def iface_table(title, devs):
        o.write("\n## Hardware %s - %s\n\n" % (cpu, title))
        rows = [(d, it, n) for d in devs for it, n in _hw_nodes(d)]
        if not rows:
            o.write("_None configured._\n")
        else:
            o.write("| Device | Item | Interface | IP address | Subnet mask | PROFINET name | Subnet | IO system |\n"
                    "|---|---|---|---|---|---|---|---|\n")
            for d, it, n in rows:
                ios = ", ".join("%s (%s)" % (s.get("io_system"), s.get("role")) for s in it.get("io_systems") or [])
                pn = n.get("pn_device_name") or ""
                if str(n.get("pn_device_name_auto")).lower() == "true":
                    pn += " (auto)"
                o.write("| %s | %s | %s | %s | %s | %s | %s | %s |\n" % tuple(md_escape_cell(x) for x in (
                    d.get("name"), it.get("name"), it.get("interface_type") or "", n.get("ip") or "",
                    n.get("subnet_mask") or "", pn, n.get("subnet") or "", ios)))
        o.write("\n%s, section `%s`\n" % (cite, title.lower()))

    o.write("\n## Hardware %s - CPU\n\n" % cpu)
    o.write("| Field | Value |\n|---|---|\n")
    for k, v in (("CPU (PLC software)", plc.get("plc_software") or cpu), ("Device", plc.get("device")),
                 ("Device item", plc.get("device_item")), ("Order number", plc.get("order_number")),
                 ("Firmware", plc.get("firmware_version")), ("Device type", dev.get("type_identifier")),
                 ("IO systems (controller)", ", ".join(sorted(ctrl_sys)) or "-"),
                 ("Subnets", ", ".join(sorted(subnets)) or "-")):
        o.write("| %s | %s |\n" % (k, md_escape_cell(v)))
    o.write("\n%s, section `cpu`\n" % cite)
    iface_table("Network interfaces", [dev])

    def modules(title, devs):
        o.write("\n## Hardware %s - %s\n\n" % (cpu, title))
        if not devs:
            o.write("_None configured._\n")
        else:
            o.write("| Device | Item | Position | Order number | Firmware | Classification |\n"
                    "|---|---|---|---|---|---|\n")
            for d in devs:
                for it in d.get("items") or []:
                    if not (it.get("order_number") or it.get("classification") == "CPU"):
                        continue   # skip ports/interfaces without an order number
                    o.write("| %s | %s | %s | %s | %s | %s |\n" % tuple(md_escape_cell(x) for x in (
                        d.get("name"), it.get("name"), it.get("position_number"), it.get("order_number") or "",
                        it.get("firmware_version") or "", it.get("classification") or "")))
        o.write("\n%s, section `%s`\n" % (cite, title.lower()))

    modules("Modules", [dev])
    iface_table("IO devices (on this CPU's IO systems)", io_devs)
    modules("IO device modules", io_devs)
    iface_table("Other devices on the same subnets", peers)
    return o.getvalue(), fm


def render_tag_table(d, ctx, cat):
    fm = common_fm(d, ctx)
    fm["tag_count"] = len(d.tags)
    o = io.StringIO()
    o.write(front_matter(fm))
    o.write("\n# PLC tag table \"%s\" - CPU %s\n\n" % (d.name, d.cpu))
    o.write("%s\n\n" % cite_line(d))
    o.write("| Tag | Address | Datatype | Comment | Read in | Written in |\n|---|---|---|---|---|---|\n")
    for t in d.tags:
        e = cat.entries.get((d.cpu, t["name"]), {})
        o.write("| %s | %s | %s | %s | %s | %s |\n" % (
            md_escape_cell(t["name"]), md_escape_cell(t["address"]), md_escape_cell(t["datatype"]),
            md_escape_cell(t["comment"]), ", ".join(sorted(e.get("readers", []))) or "-",
            ", ".join(sorted(e.get("writers", []))) or "-"))
    return o.getvalue()


def rel_link(from_path, to_path):
    return os.path.relpath(to_path, os.path.dirname(from_path) or ".").replace(os.sep, "/")


def render_asset(asset, docs, cat, ctx, by_name):
    name = asset.get("name") or asset.get("id")
    aid = asset.get("id") or slug(name).lower()
    path = "assets/%s.md" % slug(aid)
    cpus = asset.get("cpus") or []
    bpat = asset.get("blocks") or []
    tpat = asset.get("tags") or []
    def cpu_ok(c):
        return not cpus or c in cpus
    blocks = [d for d in docs if d.kind == "block" and cpu_ok(d.cpu)
              and any(fnmatch.fnmatchcase(d.name, p) for p in bpat)]
    tags = [e for e in cat.entries.values() if cpu_ok(e["cpu"])
            and any(fnmatch.fnmatchcase(e["name"], p) for p in tpat)]
    tag_nets = set()
    for e in tags:
        tag_nets |= e["readers"] | e["writers"]
    block_names = {(d.cpu, d.name) for d in blocks}
    other_nets = sorted(n for n in tag_nets if (n.split("#")[0]) not in {b.name for b in blocks})
    fm = {
        "doc_id": "asset/%s" % slug(aid), "doc_type": "asset", "title": name,
        "asset_id": aid, "asset_name": name, "line": asset.get("line"),
        "cpus": cpus or sorted({d.cpu for d in blocks}),
        "tia_project": ctx["project"], "project_version": ctx["project_version"],
        "block_patterns": bpat, "tag_patterns": tpat,
        "source_path": ctx["asset_map_rel"], "source_sha256": ctx["asset_map_sha"],
        "generator": "%s %s" % (GENERATOR, GENERATOR_VERSION),
        "knowledge_class": "Retrieved",
        "provenance_note": "Asset mapping is user-maintained (asset_map.yaml); links are static export cross-references.",
    }
    o = io.StringIO()
    o.write(front_matter(fm))
    o.write("\n# Asset: %s\n\n" % name)
    if asset.get("description"):
        o.write("%s\n\n" % asset["description"])
    o.write("- **Asset ID:** `%s`  \n- **Line:** %s  \n- **CPUs:** %s\n\n"
            % (aid, asset.get("line") or "n/a", ", ".join(fm["cpus"]) or "n/a"))
    o.write("> Mapping source: `%s` sha256 `%s` (user-maintained).\n\n"
            % (ctx["asset_map_rel"], (ctx["asset_map_sha"] or "")[:12]))
    o.write("## %s - Blocks\n\n" % name)
    if not blocks:
        o.write("_No exported blocks matched the patterns: %s_\n" % ", ".join(bpat))
    for d in sorted(blocks, key=lambda x: (x.cpu, x.name)):
        o.write("- [%s %s `%s` @ %s](%s) - %s (doc_id `%s`)\n" % (
            d.block_type, d.number, d.name, d.cpu, rel_link(path, d.out_path),
            d.title or d.comment.split("\n")[0][:100] or d.language, d.doc_id))
    o.write("\n## %s - Networks\n\n" % name)
    for d in sorted(blocks, key=lambda x: (x.cpu, x.name)):
        for n in d.networks:
            nid = "%s#N%d" % (d.name, n.number)
            o.write("- [`%s`](%s#%s) %s\n" % (nid, rel_link(path, d.out_path), html_anchor(nid),
                                             n.title or "(untitled)"))
    if other_nets:
        o.write("\nOther networks that read/write this asset's tags:\n\n")
        for nid in other_nets:
            bname, _, _ = nid.partition("#")
            dd = by_name.get(bname)
            if dd:
                o.write("- [`%s`](%s#%s) in %s %s @ %s\n" % (nid, rel_link(path, dd.out_path),
                                                            html_anchor(nid), dd.block_type, dd.name, dd.cpu))
            else:
                o.write("- `%s`\n" % nid)
    o.write("\n## %s - Tags\n\n" % name)
    if not tags:
        o.write("_No catalog tags matched the patterns: %s_\n" % ", ".join(tpat))
    else:
        o.write("| Tag | CPU | Kind | Address | Datatype | Comment | Read in | Written in |\n"
                "|---|---|---|---|---|---|---|---|\n")
        for e in sorted(tags, key=lambda x: (x["cpu"], x["name"])):
            o.write("| %s | %s | %s | %s | %s | %s | %s | %s |\n" % tuple(md_escape_cell(x) for x in (
                e["name"], e["cpu"], e["kind"], e["address"], e["datatype"], e["comment"],
                ", ".join(sorted(e["readers"])) or "-", ", ".join(sorted(e["writers"])) or "-")))
    if asset.get("notes"):
        o.write("\n## %s - Notes\n\n" % name)
        notes = asset["notes"] if isinstance(asset["notes"], list) else [asset["notes"]]
        for n in notes:
            o.write("- %s\n" % n)
    return path, fm, o.getvalue(), {"blocks": [d.doc_id for d in blocks], "tags": [e["tag_id"] for e in tags]}


# ------------------------------------------------------------------ main
# ---------------------------------------------------------- sqlite export
SQLITE_SCHEMA = "tia2md.sqlite/2"
SQLITE_USER_VERSION = 2
SQLITE_FILENAME = "tia2md.db"

SQLITE_DDL = (
    """CREATE TABLE meta (
        key   TEXT PRIMARY KEY,
        value TEXT
    )""",
    """CREATE TABLE blocks (
        block_id          TEXT PRIMARY KEY,
        plc               TEXT NOT NULL,
        name              TEXT NOT NULL,
        type              TEXT,
        db_kind           TEXT,
        number            INTEGER,
        language          TEXT,
        version           TEXT,
        title             TEXT,
        comment           TEXT,
        instance_of       TEXT,
        memory_layout     TEXT,
        interface_summary TEXT,
        member_count      INTEGER,
        network_count     INTEGER,
        folder            TEXT,
        source_path       TEXT,
        md_path           TEXT,
        content_sha256    TEXT,
        instance_of_id    TEXT,
        row_hash          TEXT NOT NULL
    )""",
    """CREATE TABLE interface (
        block_id    TEXT NOT NULL,
        plc         TEXT NOT NULL,
        block_name  TEXT NOT NULL,
        position    INTEGER NOT NULL,
        section     TEXT,
        name        TEXT NOT NULL,
        datatype    TEXT,
        start_value TEXT,
        comment     TEXT,
        row_hash    TEXT NOT NULL,
        PRIMARY KEY (block_id, position)
    )""",
    """CREATE TABLE tags (
        tag_id      TEXT PRIMARY KEY,
        plc         TEXT NOT NULL,
        name        TEXT NOT NULL,
        kind        TEXT NOT NULL,
        datatype    TEXT,
        address     TEXT,
        comment     TEXT,
        start_value TEXT,
        tag_table   TEXT,
        db_name     TEXT,
        defined_in  TEXT,
        source_path TEXT,
        note        TEXT,
        row_hash    TEXT NOT NULL
    )""",
    """CREATE TABLE xrefs (
        xref_id         INTEGER PRIMARY KEY,
        plc             TEXT NOT NULL,
        source_block    TEXT NOT NULL,
        source_block_id TEXT NOT NULL,
        network         INTEGER,
        location        TEXT,
        target          TEXT NOT NULL,
        target_kind     TEXT NOT NULL,
        access          TEXT NOT NULL,
        how             TEXT,
        instance        TEXT,
        resolved        INTEGER NOT NULL,
        resolved_id     TEXT,
        row_hash        TEXT NOT NULL
    )""",
    "CREATE INDEX ix_blocks_name ON blocks (name, plc)",
    "CREATE INDEX ix_blocks_type ON blocks (type)",
    "CREATE INDEX ix_interface_block ON interface (plc, block_name)",
    "CREATE INDEX ix_interface_name ON interface (name)",
    "CREATE INDEX ix_interface_member ON interface (block_id, name)",
    "CREATE INDEX ix_blocks_instance ON blocks (instance_of_id)",
    "CREATE INDEX ix_tags_name ON tags (name, plc)",
    "CREATE INDEX ix_tags_table ON tags (tag_table)",
    "CREATE INDEX ix_tags_db ON tags (db_name)",
    "CREATE INDEX ix_xrefs_target ON xrefs (target, plc)",
    "CREATE INDEX ix_xrefs_resolved ON xrefs (resolved_id)",
    "CREATE INDEX ix_xrefs_source ON xrefs (source_block, plc)",
    "CREATE INDEX ix_xrefs_access ON xrefs (access)",
    # Slim storage (schema 2): instance DBs whose FB is in the export store only the members
    # that differ from the FB interface. These views give the full, expanded picture.
    """CREATE VIEW v_interface AS
    SELECT block_id, plc, block_name, position, section, name, datatype, start_value, comment,
           row_hash, 'own' AS origin
    FROM interface
    UNION ALL
    SELECT b.block_id, b.plc, b.name, i.position, i.section, i.name, i.datatype, i.start_value,
           i.comment, i.row_hash || ':' || b.row_hash, 'fb'
    FROM blocks b JOIN interface i ON i.block_id = b.instance_of_id
    WHERE i.section IN ('Static', 'Input', 'Output', 'InOut', 'None', '')
      AND NOT EXISTS (SELECT 1 FROM interface o WHERE o.block_id = b.block_id AND o.name = i.name)""",
    """CREATE VIEW v_tags AS
    SELECT tag_id, plc, name, kind, datatype, address, comment, start_value, tag_table, db_name,
           defined_in, source_path, note, row_hash, 'own' AS origin
    FROM tags
    UNION ALL
    SELECT b.plc || ':' || b.name || '.' || i.name, b.plc, b.name || '.' || i.name, 'db_member',
           i.datatype,
           '"' || b.name || '".' || i.name || CASE WHEN lower(b.memory_layout) = 'optimized'
               THEN ' (optimized, symbolic only)'
               ELSE ' (DB' || ifnull(b.number, 'None') || ', standard access; offset not in export)' END,
           i.comment, i.start_value, NULL, b.name, b.block_id, b.source_path, NULL,
           i.row_hash || ':' || b.row_hash, 'fb'
    FROM blocks b JOIN interface i ON i.block_id = b.instance_of_id
    WHERE i.section IN ('Static', 'Input', 'Output', 'InOut', 'None', '')
      AND NOT EXISTS (SELECT 1 FROM tags o WHERE o.tag_id = b.plc || ':' || b.name || '.' || i.name)""",
)

SQLITE_MEMBER_SECTIONS = ("Static", "Input", "Output", "InOut", "None", "")
# LAD/FBD parts that are operand elements, not instructions (their operands are already refs)
BOX_SKIP = {"Contact", "Coil", "SCoil", "RCoil", "NCoil", "PCoil", "NBCoil", "PBCoil", "PContact",
            "NContact", "A", "O", "X", "Not", "NOT", "Powerrail", "OpenBranch", "Openbranch"}

SQLITE_ACCESS = (("R", "read"), ("W", "write"))


def _row_hash(values):
    """sha256 over a row's content columns (canonical JSON); stable across runs."""
    data = json.dumps(list(values), ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _sort_key(row):
    return tuple("" if v is None else ("%010d" % v if isinstance(v, int) else v) for v in row)


def _collect_calls(inner):
    """[(name, block_type, instance)] for every CallInfo in a network source, in order, deduplicated."""
    seen, out = set(), []
    for el in inner.iter():
        if local(el.tag) != "CallInfo":
            continue
        name = el.get("Name") or ""
        if not name:
            continue
        inst = None
        ie = child(el, "Instance")
        if ie is not None:
            comps = [c.get("Name", "") for c in ie.iter() if local(c.tag) == "Component"]
            inst = ".".join(comps) or None
        key = (name, el.get("BlockType") or "", inst)
        if key not in seen:
            seen.add(key)
            out.append(key)
    return out


def _collect_boxes(inner):
    """[(instruction, instance)] for LAD/FBD box parts (TON, MOVE, CTU, CMP, ...) and for
    <Instruction> elements (system instruction calls in SCL/STL), in order, deduplicated."""
    seen, out = set(), []

    def add(name, inst):
        key = (name, inst)
        if name and key not in seen:
            seen.add(key)
            out.append(key)
    if local(inner.tag) == "FlgNet":
        parts = child(inner, "Parts")
        for p in (parts if parts is not None else []):
            if local(p.tag) != "Part" or p.get("Name") in BOX_SKIP:
                continue
            inst = None
            ie = child(p, "Instance")
            if ie is not None:
                comps = [c.get("Name", "") for c in ie.iter() if local(c.tag) == "Component"]
                inst = (("#" if ie.get("Scope") == "LocalVariable" else "") + ".".join(comps)) or None
            add(p.get("Name"), inst)
    for el in inner.iter():
        if local(el.tag) == "Instruction":
            add(el.get("Name") or "", None)
    return out


def interface_summary(interface):
    """Top-level interface members grouped by section: 'Input: Start (Bool), ...; Output: ...'."""
    groups, order = {}, []
    for (sec, name, dtype, _cm, _sv) in interface:
        if "." in name:
            continue
        sec = sec or "None"
        if sec not in groups:
            groups[sec] = []
            order.append(sec)
        groups[sec].append("%s (%s)" % (name, dtype) if dtype else name)
    return "; ".join("%s: %s" % (s, ", ".join(groups[s])) for s in order) or None


def _source_folder(d):
    folder = os.path.dirname(d.source_rel).replace("\\", "/")
    prefix = (d.cpu or "") + "/"
    if folder == d.cpu:
        return ""
    if folder.startswith(prefix):
        return folder[len(prefix):]
    return folder


def _sqlite_created_utc():
    """UTC creation time; honors SOURCE_DATE_EPOCH for reproducible builds."""
    sde = os.environ.get("SOURCE_DATE_EPOCH")
    if sde and sde.strip().isdigit():
        t = _dt.datetime.fromtimestamp(int(sde.strip()), _dt.timezone.utc)
    else:
        t = _dt.datetime.now(_dt.timezone.utc)
    return t.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def slim_instance_map(docs):
    """{instance DB doc_id: FB doc} for instance DBs whose FB is in the export and whose
    member list covers every FB member (so the FB interface can stand in for them)."""
    by_cpu_block = {(d.cpu, d.name): d for d in docs if d.kind == "block"}
    out = {}
    for d in docs:
        if d.kind != "block" or d.block_type != "DB" or d.db_kind != "InstanceDB" or not d.instance_of:
            continue
        fb = by_cpu_block.get((d.cpu, d.instance_of))
        if fb is None or fb.block_type != "FB":
            continue
        fb_names = {n for (sec, n, _t, _c, _v) in fb.interface if sec in SQLITE_MEMBER_SECTIONS}
        own = {n for (sec, n, _t, _c, _v) in d.interface if sec in SQLITE_MEMBER_SECTIONS}
        if fb_names and fb_names <= own:
            out[d.doc_id] = fb
    return out


def _fb_member_map(fb):
    return {n: (sec, t, v, c or None) for (sec, n, t, c, v) in fb.interface if sec in SQLITE_MEMBER_SECTIONS}


def sqlite_rows(docs, cat, ctx, info, revision_id, slim=True):
    """Build every table's rows (sorted, hashed) from parsed docs and the full catalog.

    slim (schema 2 default): an instance DB whose FB is exported stores only the interface
    and tag rows that differ from the FB's interface; v_interface / v_tags expand the rest.
    """
    blocks, interface, tags, xrefs = [], [], [], []
    by_cpu_block = {(d.cpu, d.name): d for d in docs if d.kind in ("block", "udt")}
    inst_fb = slim_instance_map(docs) if slim else {}
    fb_maps = {k: _fb_member_map(fb) for k, fb in inst_fb.items()}
    for d in docs:
        if d.kind not in ("block", "udt"):
            continue
        fb = inst_fb.get(d.doc_id)
        vals = [d.doc_id, d.cpu, d.name, d.block_type, d.db_kind, d.number, d.language, d.version,
                d.title or None, d.comment or None, d.instance_of, d.memory_layout,
                interface_summary(d.interface), len(d.interface), len(d.networks),
                _source_folder(d), d.source_rel, d.out_path, d.content_sha,
                fb.doc_id if fb is not None else None]
        blocks.append(tuple(vals) + (_row_hash(vals),))
        fmap = fb_maps.get(d.doc_id)
        for pos, (sec, name, dtype, cm, sv) in enumerate(d.interface, 1):
            if fmap is not None and fmap.get(name) == (sec, dtype, sv, cm or None):
                continue          # same as the FB member: served by v_interface
            iv = [d.doc_id, d.cpu, d.name, pos, sec, name, dtype, sv, cm or None]
            interface.append(tuple(iv) + (_row_hash(iv),))
    for key in sorted(cat.entries):
        e = cat.entries[key]
        kind = e["kind"]
        fmap = fb_maps.get(e["defined_in_doc"]) if kind == "db_member" else None
        if fmap is not None and e["note"] is None and e["container"] and e["name"].startswith(e["container"] + "."):
            rel = e["name"][len(e["container"]) + 1:]
            f = fmap.get(rel)
            if f is not None and (f[1], f[2], f[3]) == (e["datatype"], e["start_value"], e["comment"] or None):
                continue      # same as the FB member: served by v_tags
        tv = [e["tag_id"], e["cpu"], e["name"], kind, e["datatype"], e["address"], e["comment"] or None,
              e["start_value"],
              e["container"] if kind.startswith("global_") else None,
              e["container"] if kind in ("db", "db_member") else None,
              e["defined_in_doc"], e["source_path"], e["note"]]
        tags.append(tuple(tv) + (_row_hash(tv),))
    xr = set()
    for d in docs:
        if d.kind != "block":
            continue
        for net in d.networks:
            loc = "%s#N%d" % (d.name, net.number)
            for r, e in getattr(net, "resolved", []):
                if r.scope != "GlobalVariable":
                    continue
                for flag, access in SQLITE_ACCESS:
                    if flag in r.rw:
                        xr.add((d.cpu, d.name, d.doc_id, net.number, loc, r.path, "tag", access, r.how,
                                None, 1 if e is not None else 0, e["tag_id"] if e is not None else None))
            for (name, btype, inst) in getattr(net, "calls", []):
                callee = by_cpu_block.get((d.cpu, name))
                xr.add((d.cpu, d.name, d.doc_id, net.number, loc, name, "block", "call",
                        ("call:%s" % btype) if btype else "call", inst,
                        1 if callee is not None else 0, callee.doc_id if callee is not None else None))
            for (name, inst) in getattr(net, "boxes", []):
                xr.add((d.cpu, d.name, d.doc_id, net.number, loc, name, "instruction", "call",
                        "box:%s" % name, inst, 0, None))
    for d in docs:
        if d.kind not in ("block", "udt") or d.doc_id in inst_fb:
            continue      # a slim instance DB's type uses are its FB's
        for (sec, name, dtype, _cm, _sv) in d.interface:
            u = udt_ref(dtype)
            if not u:
                continue
            ud = by_cpu_block.get((d.cpu, u))
            ud = ud if ud is not None and ud.kind == "udt" else None
            xr.add((d.cpu, d.name, d.doc_id, None, "%s.%s" % (d.name, name), u, "type", "uses_type",
                    "member:%s" % (sec or "None"), None, 1 if ud is not None else 0,
                    ud.doc_id if ud is not None else None))
    for i, row in enumerate(sorted(xr, key=_sort_key), 1):
        xrefs.append((i,) + row + (_row_hash(row),))
    meta = [
        ("schema", SQLITE_SCHEMA),
        ("schema_version", str(SQLITE_USER_VERSION)),
        ("generator", GENERATOR),
        ("generator_version", GENERATOR_VERSION),
        ("revision_id", revision_id),
        ("tia_project", ctx.get("project")),
        ("project_version", ctx.get("project_version")),
        ("project_last_modified", ctx.get("project_last_modified")),
        ("project_export_time", ctx.get("project_export_time")),
        ("cpus", json.dumps(sorted({d.cpu for d in docs}))),
        ("cpu_models", json.dumps(ctx.get("cpu_models") or {}, sort_keys=True)),
        ("export_info", json.dumps({k: info.get(k) for k in (
            "project_path", "project_last_modified", "tia_version", "openness_assembly_version",
            "export_time", "exporter") if info.get(k) is not None}, sort_keys=True, ensure_ascii=False)),
        ("tags_source", "full in-memory catalog (all PLC tags, constants, DBs and DB members; "
                        "independent of --catalog-depth)"),
        ("xrefs_note", "access read/write from global operands per network; call from CallInfo "
                       "(target_kind block) and from box/Instruction elements (target_kind instruction); "
                       "uses_type from interface members typed by a UDT (target_kind type); resolved_id is "
                       "v_tags.tag_id or blocks.block_id"),
        ("slim", "1" if slim else "0"),
        ("slim_note", "instance DBs with blocks.instance_of_id store only members that differ from the FB; "
                      "query v_tags / v_interface for the full set"),
    ]
    return {"blocks": blocks, "interface": interface, "tags": tags, "xrefs": xrefs, "meta": meta}


def write_sqlite(path, docs, cat, ctx, info, revision_id, slim=True):
    """Write tia2md.db atomically (temp file + replace) in one transaction. Returns a manifest summary."""
    import sqlite3
    t = sqlite_rows(docs, cat, ctx, info, revision_id, slim=slim)
    h = hashlib.sha256()
    for k, v in t["meta"]:
        h.update(("meta %s=%s\n" % (k, v)).encode("utf-8"))
    for name in ("blocks", "interface", "tags", "xrefs"):
        h.update(("table %s %d\n" % (name, len(t[name]))).encode("utf-8"))
        for row in t[name]:
            h.update((row[-1] + "\n").encode("ascii"))
    content_sha = h.hexdigest()
    meta = list(t["meta"]) + [("content_sha256", content_sha), ("created_utc", _sqlite_created_utc())]
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    for stale in (tmp, tmp + "-journal"):
        if os.path.exists(stale):
            os.remove(stale)
    con = sqlite3.connect(tmp, isolation_level=None)
    try:
        con.execute("PRAGMA journal_mode=DELETE")
        con.execute("BEGIN")
        for stmt in SQLITE_DDL:
            con.execute(stmt)
        con.executemany("INSERT INTO meta VALUES (?,?)", meta)
        con.executemany("INSERT INTO blocks VALUES (%s)" % ",".join("?" * 21), t["blocks"])
        con.executemany("INSERT INTO interface VALUES (%s)" % ",".join("?" * 10), t["interface"])
        con.executemany("INSERT INTO tags VALUES (%s)" % ",".join("?" * 14), t["tags"])
        con.executemany("INSERT INTO xrefs VALUES (%s)" % ",".join("?" * 14), t["xrefs"])
        con.execute("PRAGMA user_version=%d" % SQLITE_USER_VERSION)
        con.execute("COMMIT")
    except Exception:
        try:
            con.execute("ROLLBACK")
        except Exception:
            pass
        con.close()
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    con.close()
    for stale in (path + "-journal", path + "-wal", path + "-shm"):
        if os.path.exists(stale):
            os.remove(stale)
    os.replace(tmp, path)
    return {
        "path": os.path.basename(path), "schema": SQLITE_SCHEMA, "content_sha256": content_sha,
        "rows": {k: len(t[k]) for k in ("blocks", "interface", "tags", "xrefs")},
    }


# ------------------------------------------------------------ lean Markdown (0.7.0)
LEAN_MAX_ROWS = 50
LEAN_POINTER = ("_%d more rows omitted (lean mode). Full detail: tia2md.db (`--sqlite`) "
                "or a run without `--lean`._\n")


def lean_fm(d, ctx):
    fm = {
        "doc_id": d.doc_id,
        "doc_type": d.kind,
        "title": common_fm(d, ctx)["title"],
        "cpu": d.cpu,
    }
    if d.kind in ("block", "udt"):
        fm["block_name"] = d.name
        fm["block_type"] = d.block_type
        if d.kind == "block":
            fm["block_number"] = d.number
            fm["block_language"] = d.language
    else:
        fm["tag_table"] = d.name
    fm["source_path"] = d.source_rel
    fm["source_content_sha256"] = d.content_sha
    fm["generator"] = "%s %s" % (GENERATOR, GENERATOR_VERSION)
    fm["markdown_mode"] = "lean"
    return fm


def lean_purpose(d):
    for text in (d.comment, d.title):
        for line in (text or "").splitlines():
            line = line.strip()
            if line:
                return line if len(line) <= 200 else line[:197] + "..."
    return None


def lean_links(docs):
    """callers[(cpu, block)] -> sorted network ids; instances[(cpu, fb)] -> instance DB names."""
    callers, instances = {}, {}
    for d in docs:
        if d.kind != "block":
            continue
        if d.block_type == "DB" and d.instance_of:
            instances.setdefault((d.cpu, d.instance_of), set()).add(d.name)
        for net in d.networks:
            for (name, _bt, _inst) in getattr(net, "calls", []):
                callers.setdefault((d.cpu, name), set()).add("%s#N%d" % (d.name, net.number))
    return ({k: sorted(v) for k, v in callers.items()}, {k: sorted(v) for k, v in instances.items()})


def _lean_members(itf, section):
    return ", ".join("%s (%s)" % (n, t) if t else n for (s, n, t, _c, _v) in itf if s == section and "." not in n)


def _lean_capped(o, rows, header, max_rows):
    o.write(header)
    for r in rows[:max_rows]:
        o.write(r)
    if len(rows) > max_rows:
        o.write("\n" + LEAN_POINTER % (len(rows) - max_rows))


def render_block_lean(d, ctx, cat, links, max_rows=LEAN_MAX_ROWS):
    callers, instances = links
    o = io.StringIO()
    o.write(front_matter(lean_fm(d, ctx)))
    is_to = getattr(d, "db_kind", None) == "TechnologicalInstanceDB"
    hdr = ("Technology object %s" % (d.number if d.number is not None else "")) if is_to \
        else "%s %s" % (d.block_type, d.number if d.number is not None else "")
    lang = (d.to_type or d.language or "TO") if is_to else (d.language or "?")
    o.write("\n# %s \"%s\" (%s) - CPU %s\n\n" % (hdr.strip(), d.name, lang, d.cpu))
    o.write("<a id=\"%s\"></a>\n\n" % html_anchor(d.name))
    purpose = lean_purpose(d)
    if purpose:
        o.write("- **Purpose:** %s\n" % purpose)
    kind = d.db_kind or d.block_type
    o.write("- **Block:** %s %s `%s`, %s%s\n" % (
        d.block_type, d.number if d.number is not None else "", d.name, lang,
        (", %s" % kind) if d.db_kind else ""))
    if d.instance_of:
        o.write("- **Instance of:** %s\n" % d.instance_of)
    if d.block_type != "DB":
        for sec, lab in (("Input", "Inputs"), ("Output", "Outputs"), ("InOut", "InOut")):
            m = _lean_members(d.interface, sec)
            if m:
                o.write("- **%s:** %s\n" % (lab, m))
        counts = []
        for sec in ("Static", "Temp", "Constant"):
            n = sum(1 for (s, nm, _t, _c, _v) in d.interface if s == sec and "." not in nm)
            if n:
                counts.append("%s %d" % (sec.lower(), n))
        if counts:
            o.write("- **Other members:** %s\n" % ", ".join(counts))
    else:
        o.write("- **Members:** %d\n" % len(d.interface))
    calls = []
    for net in d.networks:
        for (name, _bt, _i) in getattr(net, "calls", []):
            if name not in calls:
                calls.append(name)
    boxes = []
    for net in d.networks:
        for (name, _i) in getattr(net, "boxes", []):
            if name not in boxes:
                boxes.append(name)
    if calls:
        o.write("- **Calls:** %s\n" % ", ".join(calls))
    if boxes:
        o.write("- **Instructions:** %s\n" % ", ".join(boxes))
    cb = callers.get((d.cpu, d.name))
    if cb:
        o.write("- **Called by:** %s\n" % ", ".join(cb))
    inst = instances.get((d.cpu, d.name))
    if inst:
        o.write("- **Instances:** %s\n" % ", ".join(inst))
    if any(n.stl for n in d.networks):
        o.write("- **Note:** STL follows the observed TIA Portal V19 Openness XML format; "
                "indirect/constant operands are UNVERIFIED and the source XML is authoritative.\n")
    o.write("\n%s\n" % cite_line(d))

    if d.block_type == "DB" and d.interface:
        o.write("\n## %s \"%s\" @ CPU %s - Members\n\n" % (d.block_type, d.name, d.cpu))
        rows = []
        for (sec, name, dt, cm, sv) in d.interface:
            e = cat.entries.get((d.cpu, "%s.%s" % (d.name, name)), {})
            rows.append("| %s | %s | %s | %s | %s | %s |\n" % tuple(md_escape_cell(x) for x in (
                name, dt, sv, cm, ", ".join(sorted(e.get("readers", []))) or "-",
                ", ".join(sorted(e.get("writers", []))) or "-")))
        _lean_capped(o, rows, "| Member | Datatype | Start | Comment | Read in | Written in |\n"
                              "|---|---|---|---|---|---|\n", max_rows)

    for net in d.networks:
        res = getattr(net, "resolved", [])
        if not net.body and not res and (not net.note or net.note.startswith("Empty network")):
            continue          # empty network
        title = net.title or "(untitled)"
        nid = "%s#N%d" % (d.name, net.number)
        o.write("\n## %s - Network %d: %s\n\n" % (d.name, net.number, title))
        o.write("<a id=\"%s\"></a>\n\n" % html_anchor(nid))
        o.write("`%s` %s\n" % (nid, net.language or "?"))
        if net.comment:
            o.write("\n%s\n" % net.comment)
        if net.note and not net.stl:
            o.write("\n_Note:_ %s\n" % net.note)
        elif net.note and " Internal TIA token names shown as standard mnemonics: " in net.note:
            o.write("\n_Token map:_ %s\n" % net.note.split(" Internal TIA token names shown as standard mnemonics: ", 1)[1])
        if net.body:
            fence = {"SCL": "scl", "STL": "stl"}.get(net.language, "text")
            o.write("\n```%s\n%s\n```\n" % (fence, net.body))
        if res:
            merged = {}
            for r, e in res:
                m = merged.setdefault((r.scope, r.path), {"e": e, "rw": set()})
                m["rw"].update(r.rw)
            rows = []
            for (scope, path), m in merged.items():
                rw = ("R" if "R" in m["rw"] else "") + ("W" if "W" in m["rw"] else "")
                e = m["e"]
                if scope == "LocalVariable":
                    rows.append("| #%s | %s | local | | |\n" % (md_escape_cell(path), rw))
                elif e is None:
                    rows.append("| \"%s\" | %s | unresolved | | |\n" % (md_escape_cell(path), rw))
                else:
                    rows.append("| %s | %s | %s | %s | %s |\n" % (
                        md_escape_cell(e["name"]), rw, md_escape_cell(e["address"]),
                        md_escape_cell(e["datatype"]), md_escape_cell(e["comment"])))
            o.write("\n")
            _lean_capped(o, rows, "| Operand | RW | Address | Datatype | Comment |\n|---|---|---|---|---|\n",
                         max_rows)
    return o.getvalue()


def render_udt_lean(d, ctx, cat, links, max_rows=LEAN_MAX_ROWS):
    o = io.StringIO()
    o.write(front_matter(lean_fm(d, ctx)))
    o.write("\n# PLC data type (UDT) \"%s\" - CPU %s\n\n" % (d.name, d.cpu))
    o.write("<a id=\"%s\"></a>\n\n" % html_anchor(d.name))
    purpose = lean_purpose(d)
    if purpose:
        o.write("- **Purpose:** %s\n" % purpose)
    o.write("- **Members:** %d\n" % len(d.interface))
    used = sorted({u.name for (u, _m, _s) in d.udt_used_by})
    o.write("- **Used by:** %s\n" % (", ".join(used) if used else "none in this export"))
    o.write("\n%s\n" % cite_line(d))
    rows = ["| %s | %s | %s | %s |\n" % tuple(md_escape_cell(x) for x in (name, dt, sv, cm))
            for (_sec, name, dt, cm, sv) in d.interface]
    if rows:
        o.write("\n## UDT \"%s\" @ CPU %s - Members\n\n" % (d.name, d.cpu))
        _lean_capped(o, rows, "| Member | Datatype | Start | Comment |\n|---|---|---|---|\n", max_rows)
    return o.getvalue()


def render_tag_table_lean(d, ctx, cat, links, max_rows=LEAN_MAX_ROWS):
    o = io.StringIO()
    o.write(front_matter(lean_fm(d, ctx)))
    o.write("\n# PLC tag table \"%s\" - CPU %s\n\n" % (d.name, d.cpu))
    o.write("- **Tags:** %d\n\n%s\n\n" % (len(d.tags), cite_line(d)))
    rows = []
    for t in d.tags:
        e = cat.entries.get((d.cpu, t["name"]), {})
        rows.append("| %s | %s | %s | %s | %s | %s |\n" % (
            md_escape_cell(t["name"]), md_escape_cell(t["address"]), md_escape_cell(t["datatype"]),
            md_escape_cell(t["comment"]), ", ".join(sorted(e.get("readers", []))) or "-",
            ", ".join(sorted(e.get("writers", []))) or "-"))
    _lean_capped(o, rows, "| Tag | Address | Datatype | Comment | Read in | Written in |\n"
                          "|---|---|---|---|---|---|\n", max_rows)
    return o.getvalue()


def discover(in_root, cpu_override):
    files = []
    for dirpath, dirnames, filenames in os.walk(in_root):
        dirnames.sort()
        for fn in sorted(filenames):
            if fn.startswith("._") or not fn.lower().endswith(".xml"):
                continue   # skip macOS AppleDouble files
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, in_root)
            parts = rel.split(os.sep)
            if cpu_override:
                cpu = cpu_override
            elif len(parts) >= 2:
                cpu = parts[0]
            else:
                cpu = "UNKNOWN_CPU"
            files.append((full, rel, cpu))
    return files


def write_text(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    data = text.encode("utf-8")
    with open(path, "wb") as f:
        f.write(data)
    return sha256_bytes(data)


def convert(args):
    in_root = os.path.abspath(args.inp)
    out = os.path.abspath(args.out)
    info = {}
    info_path = os.path.join(in_root, "export_info.json")
    if os.path.exists(info_path):
        with open(info_path, "r", encoding="utf-8") as f:
            info = json.load(f)
    ctx = {
        "project": args.project or info.get("project"),
        "project_version": args.project_version or info.get("project_version"),
        "cpu_models": {k: (v or {}).get("model") for k, v in (info.get("cpus") or {}).items()},
        "project_last_modified": info.get("project_last_modified"),
        "project_export_time": info.get("export_time"),
    }
    warnings, skipped, docs = [], [], []
    files = discover(in_root, args.cpu)
    total = len(files)
    progress = bool(getattr(args, "progress", False))
    for i, (full, rel, cpu) in enumerate(files, 1):
        try:
            d = parse_file(full, rel, cpu)
        except ET.ParseError as e:
            warnings.append("%s: XML parse error: %s" % (rel, e))
            d = None
        else:
            if d is None:
                skipped.append(rel.replace(os.sep, "/"))
            else:
                d.doc_id = "%s/%s/%s" % (slug(d.cpu), DOC_KIND_ID[d.kind], slug(d.name))
                d.out_path = doc_paths(d)
                warnings.extend(d.warnings)
                docs.append(d)
        if progress:
            print("PROGRESS %d %d %s" % (i, total, rel.replace(os.sep, "/")),
                  file=sys.stderr, flush=True)
    ids = {}
    for d in docs:
        if d.doc_id in ids:
            warnings.append("duplicate doc_id %s (%s and %s); later one suffixed"
                            % (d.doc_id, ids[d.doc_id], d.source_rel))
            d.doc_id += "~" + d.source_sha[:8]
            d.out_path = d.out_path[:-3] + "~" + d.source_sha[:8] + ".md"
        ids[d.doc_id] = d.source_rel
    docs.sort(key=lambda x: x.doc_id)
    cat = build_catalog(docs)
    unresolved = cross_reference(docs, cat)
    skip_reasons = load_export_skip_reasons(in_root)

    stl_nets = [n for d in docs for n in getattr(d, "networks", []) if n.stl]
    stl_total, stl_warn = len(stl_nets), sum(1 for n in stl_nets if n.stl == "warn")
    manifest_docs = []
    lean = bool(getattr(args, "lean", False))
    md_chars = [0]

    def write_md(path, text):
        md_chars[0] += len(text)
        return write_text(path, text)
    links = lean_links(docs) if lean else None
    for d in docs:
        if lean:
            text = {"block": render_block_lean, "tag_table": render_tag_table_lean,
                    "udt": render_udt_lean}[d.kind](d, ctx, cat, links)
        else:
            text = {"block": render_block, "tag_table": render_tag_table, "udt": render_udt}[d.kind](d, ctx, cat)
        h = write_md(os.path.join(out, d.out_path), text)
        manifest_docs.append({
            "doc_id": d.doc_id, "doc_type": d.kind, "path": d.out_path, "cpu": d.cpu,
            "name": d.name, "block_type": d.block_type, "block_number": d.number,
            "block_language": d.language, "block_version": d.version,
            "tia_version": d.tia_version, "export_timestamp": d.export_ts,
            "source_path": d.source_rel, "source_sha256": d.source_sha,
            "source_content_sha256": d.content_sha, "doc_sha256": h,
            "network_ids": ["%s#N%d" % (d.name, n.number) for n in d.networks],
        })

    # catalog rows for files + asset pages (block Markdown above used the full in-memory catalog)
    cat_mode, cat_depth, cat_max_rows = catalog_options(args)
    written_entries, cat_truncated = select_catalog_entries(
        cat, docs, cat_mode, cat_depth, cat_max_rows, warnings)
    cat_view = Catalog()
    cat_view.entries = {(e["cpu"], e["name"]): e for e in written_entries}

    # assets
    asset_map_path = args.asset_map
    if not asset_map_path:
        cand = os.path.join(in_root, "asset_map.yaml")
        asset_map_path = cand if os.path.exists(cand) else None
    assets_out = []
    if asset_map_path:
        with open(asset_map_path, "rb") as f:
            am_raw = f.read()
        ctx["asset_map_sha"] = sha256_bytes(am_raw)
        ctx["asset_map_rel"] = os.path.basename(asset_map_path)
        try:
            am = mini_yaml_load(am_raw.decode("utf-8")) or {}
        except MiniYamlError as e:
            warnings.append("asset_map.yaml: %s (assets skipped)" % e)
            am = {}
        by_name = {d.name: d for d in docs}
        for a in (am.get("assets") or []):
            if not isinstance(a, dict) or not (a.get("name") or a.get("id")):
                warnings.append("asset_map.yaml: entry without name/id skipped")
                continue
            path, fm, text, links = render_asset(a, docs, cat_view, ctx, by_name)
            h = write_md(os.path.join(out, path), text)
            if not links["blocks"] and not links["tags"]:
                warnings.append("asset '%s' matched no blocks or tags" % fm["asset_name"])
            assets_out.append(fm["doc_id"])
            manifest_docs.append({
                "doc_id": fm["doc_id"], "doc_type": "asset", "path": path, "cpu": None,
                "name": fm["asset_name"], "source_path": ctx["asset_map_rel"],
                "source_sha256": ctx["asset_map_sha"], "source_content_sha256": ctx["asset_map_sha"],
                "doc_sha256": h,
                "linked_blocks": links["blocks"], "linked_tags": links["tags"],
            })

    # tag catalog (stream-written; compact by default)
    cat_csv_sha, cat_json_sha, rows = write_catalog_files(
        out, written_entries, cat_mode, cat_depth, cat_truncated)

    # hardware
    hw_path = None if args.no_hardware else args.hardware
    if not hw_path and not args.no_hardware:
        cand = os.path.join(in_root, "hardware.json")
        hw_path = cand if os.path.exists(cand) else None
    hw_docs = {}
    hw_unassigned = []
    if hw_path:
        with open(hw_path, "rb") as f:
            hw_raw = f.read()
        ctx["hw_sha"] = sha256_bytes(hw_raw)
        ctx["hw_rel"] = os.path.basename(hw_path)
        try:
            hw = json.loads(hw_raw.decode("utf-8-sig"))
        except ValueError as e:
            warnings.append("hardware.json: %s (hardware skipped)" % e)
            hw = {}
        ctx["hw_content_sha"] = json_content_sha256(hw)
        cpus_in_docs = sorted({d.cpu for d in docs} | {p.get("cpu") for p in hw.get("plcs") or [] if p.get("cpu")})
        covered = set()
        for cpu in cpus_in_docs:
            r = render_hw(cpu, hw, ctx)
            if r is None:
                if hw:
                    warnings.append("hardware.json: no device for CPU %s" % cpu)
                continue
            text, fm = r
            path = "cpus/%s/hw.md" % slug(cpu)
            h2 = write_md(os.path.join(out, path), text)
            hw_docs[cpu] = path
            covered |= {fm["device"]} | set(fm["io_devices"]) | set(fm["peer_devices"])
            manifest_docs.append({
                "doc_id": fm["doc_id"], "doc_type": "hardware", "path": path, "cpu": cpu, "name": "hw",
                "source_path": ctx["hw_rel"], "source_sha256": ctx["hw_sha"],
                "source_content_sha256": ctx["hw_content_sha"], "doc_sha256": h2,
            })
        # devices that appear on no CPU page (not the CPU's station, not on its IO systems, not on its subnets)
        hw_unassigned = sorted(d.get("name") for d in hw.get("devices") or [] if d.get("name") not in covered)

    # index
    idx = io.StringIO()
    idx.write(front_matter({"doc_id": "index", "doc_type": "index", "title": "TIA export index",
                            "tia_project": ctx["project"], "project_version": ctx["project_version"],
                            "generator": "%s %s" % (GENERATOR, GENERATOR_VERSION)}))
    idx.write("\n# TIA export index - %s\n\n" % (ctx["project"] or "unknown project"))
    for cpu in sorted({d.cpu for d in docs}):
        idx.write("## CPU %s%s\n\n" % (cpu, (" (%s)" % ctx["cpu_models"][cpu]) if ctx["cpu_models"].get(cpu) else ""))
        if cpu in hw_docs:
            idx.write("- [Hardware](%s) `%s/hw`\n" % (hw_docs[cpu], slug(cpu)))
        for d in [x for x in docs if x.cpu == cpu]:
            if getattr(d, "db_kind", None) == "TechnologicalInstanceDB":
                lab = "TO %s %s" % (d.number if d.number is not None else "", d.name)
            elif d.kind == "block":
                lab = "%s %s %s" % (d.block_type, d.number, d.name)
            else:
                lab = ("UDT %s" % d.name if d.kind == "udt" else "Tag table %s" % d.name)
            idx.write("- [%s](%s) `%s`\n" % (lab, d.out_path, d.doc_id))
        idx.write("\n")
    if assets_out:
        idx.write("## Assets\n\n")
        for m in manifest_docs:
            if m["doc_type"] == "asset":
                idx.write("- [%s](%s)\n" % (m["name"], m["path"]))
        idx.write("\n")
    idx.write("Tag catalog: [tags_catalog.csv](tags_catalog.csv), [tags_catalog.json](tags_catalog.json). "
              "Run details: [manifest.json](manifest.json).\n")
    index_sha = write_md(os.path.join(out, "index.md"), idx.getvalue())

    # revision: content-derived (same inputs + generator -> same id)
    h = hashlib.sha256()
    h.update(("%s %s\n" % (GENERATOR, GENERATOR_VERSION)).encode())
    h.update(json.dumps([ctx["project"], ctx["project_version"]]).encode())
    for d in docs:
        h.update(("%s %s\n" % (d.source_rel, d.content_sha)).encode())
    if asset_map_path:
        h.update(("asset_map %s\n" % ctx["asset_map_sha"]).encode())
    if hw_path:
        h.update(("hardware %s\n" % ctx["hw_content_sha"]).encode())
    if lean:
        h.update(("markdown lean %d\n" % LEAN_MAX_ROWS).encode())
    revision_id = "rev-" + h.hexdigest()[:16]

    manifest = {
        "schema": MANIFEST_SCHEMA,
        "generator": GENERATOR, "generator_version": GENERATOR_VERSION,
        "revision_id": revision_id,
        "revision_basis": "sha256 over generator version, project/version, each source path + content sha256 (XML without DocumentInfo), asset map sha256, hardware.json content sha256 (without exported_utc), and the Markdown mode when --lean. Unchanged engineering data re-exported later keeps the same revision_id.",
        "generated_at": _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "tia_project": ctx["project"], "project_version": ctx["project_version"],
        "export_info": {k: info.get(k) for k in ("project_path", "project_last_modified", "tia_version",
                                                 "openness_assembly_version", "export_time", "exporter")
                        if info.get(k) is not None},
        "input_root": os.path.basename(in_root.rstrip(os.sep)),
        "cpus": sorted({d.cpu for d in docs}),
        "doc_count": len(manifest_docs),
        "docs": manifest_docs,
        "artifacts": {
            "index.md": index_sha, "tags_catalog.csv": cat_csv_sha, "tags_catalog.json": cat_json_sha,
        },
        "tag_count": len(rows),
        "catalog_mode": cat_mode,
        "catalog_depth": cat_depth,
        "catalog_rows": len(rows),
        "truncated": bool(cat_truncated),
        "unresolved_references": [
            {"cpu": c, "symbol": s, "networks": sorted(n),
             "reason": unresolved_reason(c, s, cat, skip_reasons)}
            for (c, s), n in sorted(unresolved.items())],
        "hardware_unassigned_devices": hw_unassigned,
        "skipped_files": skipped,
        "warnings": warnings,
        "stl_networks": {"decoded": stl_total, "with_warnings": stl_warn,
                         "note": "STL decoding follows the observed TIA Portal V19 Openness XML format; indirect/constant operands are UNVERIFIED and the raw XML is authoritative."},
    }
    exit_code = 0
    sqlite_info = None
    if getattr(args, "sqlite", False):
        try:
            sqlite_info = write_sqlite(os.path.join(out, SQLITE_FILENAME), docs, cat, ctx, info, revision_id)
        except Exception as e:  # Markdown is already written; report and fail the run
            print("error: %s not written: %s" % (SQLITE_FILENAME, e), file=sys.stderr)
            exit_code = 2
    if sqlite_info:
        manifest["sqlite"] = sqlite_info
    manifest["markdown_mode"] = "lean" if lean else "full"
    if lean:
        manifest["lean_max_rows"] = LEAN_MAX_ROWS
    manifest["markdown_chars"] = md_chars[0]
    write_text(os.path.join(out, "manifest.json"), json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    cat_note = "catalog %s" % cat_mode
    if cat_depth is not None:
        cat_note += " depth=%d" % cat_depth
    if cat_truncated:
        cat_note += " truncated"
    print("%s: %d docs, %d tags (%s), revision %s -> %s"
          % (GENERATOR, len(manifest_docs), len(rows), cat_note, revision_id, out))
    print("%s: STL networks decoded: %d, with warnings: %d (observed TIA Portal V19 Openness XML format; XML authoritative)"
          % (GENERATOR, stl_total, stl_warn))
    print("%s: markdown %s: %d chars in %d .md files"
          % (GENERATOR, "lean" if lean else "full", md_chars[0],
             sum(1 for m in manifest_docs if str(m.get("path", "")).endswith(".md")) + 1))
    if sqlite_info:
        print("%s: sqlite %s: %s" % (GENERATOR, sqlite_info["path"], ", ".join(
            "%d %s" % (n, k) for k, n in sorted(sqlite_info["rows"].items()))))
    for wmsg in warnings:
        print("warning: " + wmsg, file=sys.stderr)
    return exit_code


def diff(args):
    with open(args.old, encoding="utf-8") as f:
        a = json.load(f)
    with open(args.new, encoding="utf-8") as f:
        b = json.load(f)
    da = {d["doc_id"]: d for d in a["docs"]}
    db = {d["doc_id"]: d for d in b["docs"]}
    print("old %s (%s)  ->  new %s (%s)" % (a["revision_id"], a.get("generated_at"),
                                           b["revision_id"], b.get("generated_at")))
    added = sorted(set(db) - set(da))
    removed = sorted(set(da) - set(db))
    def ckey(d):
        return d.get("source_content_sha256") or d.get("source_sha256")
    common = sorted(set(da) & set(db))
    changed = [k for k in common if ckey(da[k]) != ckey(db[k])
               or (da[k].get("network_ids") != db[k].get("network_ids"))]
    meta = [k for k in common if k not in changed and da[k].get("doc_sha256") != db[k].get("doc_sha256")]
    for k in added:
        print("ADDED    %s" % k)
    for k in removed:
        print("REMOVED  %s" % k)
    for k in changed:
        x, y = da[k], db[k]
        why = []
        if ckey(x) != ckey(y):
            why.append("content")
        if x.get("block_version") != y.get("block_version"):
            why.append("version %s->%s" % (x.get("block_version"), y.get("block_version")))
        na, nb = set(x.get("network_ids") or []), set(y.get("network_ids") or [])
        if na != nb:
            why.append("networks +%d/-%d" % (len(nb - na), len(na - nb)))
        print("CHANGED  %s (%s)" % (k, ", ".join(why)))
    if meta:
        print("(%d doc(s) differ only in export metadata/rendering, e.g. export timestamp)" % len(meta))
    if not (added or removed or changed):
        print("no engineering changes" + (" (revision unchanged)" if a["revision_id"] == b["revision_id"] else ""))
    return 1 if (added or removed or changed) else 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="tia2md", description=__doc__.split("\n")[0])
    sp = p.add_subparsers(dest="cmd")
    c = sp.add_parser("convert", help="convert an export tree")
    c.add_argument("--in", dest="inp", required=True)
    c.add_argument("--out", required=True)
    c.add_argument("--project")
    c.add_argument("--project-version")
    c.add_argument("--cpu", help="CPU name for a flat input folder")
    c.add_argument("--asset-map", help="asset_map.yaml (default: <in>/asset_map.yaml if present)")
    c.add_argument("--hardware", help="hardware.json (default: <in>/hardware.json if present)")
    c.add_argument("--no-hardware", action="store_true", help="do not render hw.md even if hardware.json exists")
    c.add_argument("--catalog-depth", type=int, default=DEFAULT_CATALOG_DEPTH, metavar="N",
                   help="catalog member depth (default 1: PLC tags + DB top-level members; "
                        "0 = PLC tags + DB names only). Ignored if --catalog-full is set.")
    c.add_argument("--catalog-full", action="store_true",
                   help="write the fully expanded catalog (old behaviour: every struct/UDT/array member)")
    c.add_argument("--catalog-max-rows", type=int, default=DEFAULT_CATALOG_MAX_ROWS, metavar="N",
                   help="stop writing catalog rows after this many (default %d); "
                        "sets truncated=true and logs a warning" % DEFAULT_CATALOG_MAX_ROWS)
    c.add_argument("--lean", action="store_true",
                   help="compact Markdown: summary header per block, no boilerplate or empty networks, "
                        "long tables capped at %d rows (same file names and doc_ids)" % LEAN_MAX_ROWS)
    c.add_argument("--sqlite", action="store_true",
                   help="also write %s (SQLite: blocks, interface, tags, xrefs, meta) into --out" % SQLITE_FILENAME)
    c.add_argument("--progress", action="store_true",
                   help="print PROGRESS <done> <total> <name> lines on stderr while parsing XML")
    d = sp.add_parser("diff", help="compare two manifest.json files")
    d.add_argument("old")
    d.add_argument("new")
    a = p.parse_args(argv)
    if a.cmd == "convert":
        return convert(a)
    if a.cmd == "diff":
        return diff(a)
    p.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
