#!/usr/bin/env python3
"""Writes SYNTHETIC TIA Openness-style XML exports into samples/input/.
These are invented demo blocks (not plant code) shaped like V17+ exports."""
import json, os, re
from xml.sax.saxutils import escape, quoteattr

HERE = os.path.dirname(os.path.abspath(__file__))
IN = os.path.join(HERE, "input")
ITF = "http://www.siemens.com/automation/Openness/SW/Interface/v5"
FLG = "http://www.siemens.com/automation/Openness/SW/NetworkSource/FlgNet/v4"
ST = "http://www.siemens.com/automation/Openness/SW/NetworkSource/StructuredText/v3"
# StatementList namespace/version from the observed TIA Portal V19 Openness XML format.
STL = "http://www.siemens.com/automation/Openness/SW/NetworkSource/StatementList/v4"


class Ids:
    def __init__(self): self.n = 0
    def __call__(self):
        self.n += 1
        return str(self.n)


def mlt(ids, comp, text):
    return ('<MultilingualText ID="%s" CompositionName="%s"><ObjectList>'
            '<MultilingualTextItem ID="%s" CompositionName="Items"><AttributeList>'
            '<Culture>en-US</Culture><Text>%s</Text></AttributeList></MultilingualTextItem>'
            '</ObjectList></MultilingualText>') % (ids(), comp, ids(), escape(text))


def doc(created, body, version="V19"):
    return ('<?xml version="1.0" encoding="utf-8"?>\n<Document>\n  <Engineering version="%s" />\n'
            '  <DocumentInfo><Created>%s</Created><ExportSetting>WithDefaults</ExportSetting></DocumentInfo>\n'
            '%s\n</Document>\n') % (version, created, body)


def member(name, dtype, comment="", start=None, subs=None):
    s = '<Member Name=%s Datatype=%s>' % (quoteattr(name), quoteattr(dtype))
    if comment:
        s += '<Comment><MultiLanguageText Lang="en-US">%s</MultiLanguageText></Comment>' % escape(comment)
    if start is not None:
        s += '<StartValue>%s</StartValue>' % escape(start)
    if dtype.startswith('"') and subs:      # UDT-typed member: TIA nests the UDT's members in <Sections>
        s += '<Sections><Section Name="None">%s</Section></Sections>' % "".join(member(*m) for m in subs)
    else:
        for m in subs or []:
            s += member(*m)
    return s + '</Member>'


def interface(sections):
    s = '<Interface><Sections xmlns="%s">' % ITF
    for sec, members in sections:
        s += '<Section Name="%s">%s</Section>' % (sec, "".join(member(*m) for m in members))
    return s + '</Sections></Interface>'


def sym_access(ids, ref):
    """'"DB".a.b' -> GlobalVariable, '#x' -> LocalVariable, else literal."""
    uid = ids()
    if ref.startswith('"'):
        m = re.match(r'"([^"]+)"((?:\.[A-Za-z_][A-Za-z0-9_]*)*)', ref)
        comps = [m.group(1)] + [c for c in m.group(2).split(".") if c]
        inner = "".join('<Component Name="%s" />' % c for c in comps)
        return uid, '<Access Scope="GlobalVariable" UId="%s"><Symbol>%s</Symbol></Access>' % (uid, inner)
    if ref.startswith("#"):
        comps = ref[1:].split(".")
        inner = "".join('<Component Name="%s" />' % c for c in comps)
        return uid, '<Access Scope="LocalVariable" UId="%s"><Symbol>%s</Symbol></Access>' % (uid, inner)
    val, typ = ref.split(":") if ":" in ref else (ref, "")
    t = "<ConstantType>%s</ConstantType>" % typ if typ else ""
    return uid, ('<Access Scope="LiteralConstant" UId="%s"><Constant>%s<ConstantValue>%s</ConstantValue>'
                 '</Constant></Access>') % (uid, t, escape(val))


def lad_network(ids, title, comment, rung, extra_parts="", extra_wires=""):
    """rung: list of ('Contact'|'ContactNC'|'Coil'|'SCoil'|'RCoil', operand) in series."""
    parts, wires, accs = [], [], []
    prev = None
    for kind, operand in rung:
        auid, axml = sym_access(ids, operand)
        accs.append(axml)
        puid = ids()
        name = "Contact" if kind.startswith("Contact") else kind
        neg = '<Negated Name="operand" />' if kind == "ContactNC" else ""
        parts.append('<Part Name="%s" UId="%s">%s</Part>' % (name, puid, neg))
        wires.append('<Wire UId="%s"><IdentCon UId="%s" /><NameCon UId="%s" Name="operand" /></Wire>'
                     % (ids(), auid, puid))
        if prev is None:
            wires.append('<Wire UId="%s"><Powerrail /><NameCon UId="%s" Name="in" /></Wire>' % (ids(), puid))
        else:
            wires.append('<Wire UId="%s"><NameCon UId="%s" Name="out" /><NameCon UId="%s" Name="in" /></Wire>'
                         % (ids(), prev, puid))
        prev = puid
    return compile_unit(ids, "LAD",
                        '<FlgNet xmlns="%s"><Parts>%s%s%s</Parts><Wires>%s%s</Wires></FlgNet>'
                        % (FLG, "".join(accs), "".join(parts), extra_parts, "".join(wires), extra_wires),
                        title, comment), prev


def compile_unit(ids, lang, src, title, comment):
    return ('<SW.Blocks.CompileUnit ID="%s" CompositionName="CompileUnits"><AttributeList>'
            '<NetworkSource>%s</NetworkSource><ProgrammingLanguage>%s</ProgrammingLanguage>'
            '</AttributeList><ObjectList>%s%s</ObjectList></SW.Blocks.CompileUnit>'
            % (ids(), src, lang, mlt(ids, "Comment", comment), mlt(ids, "Title", title)))


SCL_TOKEN = re.compile(r'(?P<nl>\n)|(?P<sp> +)|(?P<cm>//[^\n]*)|(?P<g>"[^"]+"(?:\.[A-Za-z_][A-Za-z0-9_]*)*)'
                       r'|(?P<l>#[A-Za-z_][A-Za-z0-9_.]*)|(?P<num>16#[0-9A-Fa-f]+|T#[0-9A-Za-z_]+|\d+\.\d+|\d+|TRUE|FALSE)'
                       r'|(?P<op>:=|=>|<>|<=|>=|[-+*/=<>;:(),\[\]])|(?P<kw>[A-Za-z_][A-Za-z0-9_]*)')


def scl_tokens(ids, text):
    out = []
    for m in SCL_TOKEN.finditer(text):
        k, v = m.lastgroup, m.group()
        if k == "nl":
            out.append('<NewLine UId="%s" />' % ids())
        elif k == "sp":
            out.append('<Blank Num="%d" UId="%s" />' % (len(v), ids()) if len(v) > 1 else '<Blank UId="%s" />' % ids())
        elif k == "cm":
            out.append('<LineComment UId="%s"><Text UId="%s">%s</Text></LineComment>' % (ids(), ids(), escape(v[2:])))
        elif k in ("g", "l"):
            out.append(sym_access(ids, v)[1])
        elif k == "num":
            out.append(sym_access(ids, v)[1])
        else:
            out.append('<Token Text=%s UId="%s" />' % (quoteattr(v), ids()))
    return '<StructuredText xmlns="%s">%s</StructuredText>' % (ST, "".join(out))


def _meta(ids, kind="IntegerAttribute", name="NumBLs", val="0"):
    # informative metadata element as in the observed TIA Portal V19 Openness XML format (name/value invented)
    return '<%s Name="%s" Informative="true" UId="%s">%s</%s>' % (kind, name, ids(), val, kind)


def _linecomment(ids, text):
    return ('<LineComment Inserted="true" UId="%s">%s<Text UId="%s">%s</Text></LineComment>'
            % (ids(), _meta(ids, name="NumOfSpaces", val="2"), ids(), escape(text)))


def _stl_access(ids, op):
    # optional '@Area,Type,BlockNumber,BitOffset' suffix -> observed TIA Portal V19 Openness XML format: Symbol > Component* > Address
    addr = ""
    if "@" in op:
        op, spec = op.split("@")
        area, typ, blk, off = spec.split(",")
        addr = '<Address Area="%s" Type="%s"%s BitOffset="%s" Informative="true" />' % (
            area, typ, (' BlockNumber="%s"' % blk) if blk else "", off)
    xml = sym_access(ids, op)[1]
    if addr:
        xml = xml.replace("</Symbol>", addr + "</Symbol>", 1)
    return xml.replace("><Symbol>", ">%s<Symbol>" % _meta(ids, name="BitOffset", val="0"), 1)


def stl_network(ids, title, comment, stmts):
    """stmts: list of tuples. ('A', '"Tag"') mnemonic+operand; ('LABEL', 'M1', 'A', op) label+stmt;
    ('JC', ':M1') jump to label; ('EMPTY',); ('//', text); ('CALL', name, inst, [(p, sec, op)]);
    ('RAW', xml) verbatim XML inside an StlStatement (to exercise tolerance)."""
    out = []
    for st in stmts:
        k = st[0]
        if k == "EMPTY":
            body = '<StlToken Text="EMPTY_LINE" UId="%s" />' % ids()
        elif k == "//":
            body = _linecomment(ids, st[1]) + '<StlToken Text="COMMENT" UId="%s" />' % ids()
        elif k == "RAW":
            body = st[1]
        elif k == "CALL":
            _, name, inst, prms = st
            # observed TIA Portal V19 Openness XML format: StlToken CALL + sibling Access Scope="Call" > CallInfo
            ins = ""
            if inst:
                ins = '<Instance Scope="GlobalVariable" UId="%s"><Component Name="%s" /></Instance>' % (ids(), inst)
            ps = "".join('<Parameter Name="%s" Section="%s" Type="Bool">%s%s</Parameter>'
                         % (pn, sec, _meta(ids, "StringAttribute", "InterfaceFlags", "S7_Visible"),
                            _stl_access(ids, op)) for pn, sec, op in prms)
            body = ('<StlToken Text="CALL" UId="%s">%s</StlToken><Access Scope="Call" UId="%s">'
                    '<CallInfo UId="%s" Name="%s" BlockType="FB">%s%s%s<Token Text="," UId="%s" />%s%s'
                    '</CallInfo></Access>'
                    % (ids(), _meta(ids), ids(), ids(), name, _meta(ids, name="BlockNumber", val="900"),
                       _meta(ids, "DateAttribute", "ParameterModifiedTS", "2026-10-09T19:00:00"), ins, ids(),
                       _linecomment(ids, "demo timer call"), ps))
        else:
            lab = ""
            if k == "LABEL":
                # exercise both accepted forms: direct Label child (tolerant fallback) and LabelDeclaration
                if st[1].startswith("M"):
                    lab = '<Label Name="%s" UId="%s" />' % (st[1], ids())
                else:
                    lab = '<LabelDeclaration UId="%s"><Label Name="%s" /></LabelDeclaration>' % (ids(), st[1])
                st = st[2:]
            lc = _linecomment(ids, st[2]) if len(st) > 2 else ""
            body = lab + lc + '<StlToken Text=%s UId="%s">%s</StlToken>' % (quoteattr(st[0]), ids(), _meta(ids))
            if len(st) > 1:
                op = st[1]
                if op.startswith(":"):
                    # observed TIA Portal V19 Openness XML jump operand form
                    body += '<Access Scope="Label" UId="%s">%s<Label Name="%s" /></Access>' % (ids(), _meta(ids), op[1:])
                elif op.startswith("%"):
                    area, byte, bit = re.match(r"%([IQM])(\d+)\.(\d+)", op).groups()
                    body += ('<Access Scope="Address" UId="%s"><Address Area="%s" Type="Bool" BitOffset="%d" />'
                             '</Access>') % (ids(), {"I": "Input", "Q": "Output", "M": "Memory"}[area],
                                             int(byte) * 8 + int(bit))
                else:
                    body += _stl_access(ids, op)
        out.append('<StlStatement UId="%s">%s</StlStatement>' % (ids(), body))
    return compile_unit(ids, "STL", '<StatementList xmlns="%s">%s</StatementList>' % (STL, "".join(out)),
                        title, comment)


def block(tag, ids, attrs, itf, title, comment, units):
    al = "".join("<%s>%s</%s>" % (k, escape(str(v)), k) for k, v in attrs if k != "Interface")
    return ('  <%s ID="0"><AttributeList>%s%s</AttributeList><ObjectList>%s%s%s</ObjectList></%s>'
            % (tag, itf, al, mlt(ids, "Comment", comment), "".join(units), mlt(ids, "Title", title), tag))


def tag_table(ids, name, tags):
    objs = ""
    for n, t, a, c in tags:
        objs += ('<SW.Tags.PlcTag ID="%s" CompositionName="Tags"><AttributeList><DataTypeName>%s</DataTypeName>'
                 '<ExternalAccessible>true</ExternalAccessible><ExternalVisible>true</ExternalVisible>'
                 '<ExternalWritable>true</ExternalWritable><LogicalAddress>%s</LogicalAddress><Name>%s</Name>'
                 '</AttributeList><ObjectList>%s</ObjectList></SW.Tags.PlcTag>'
                 % (ids(), t, a, escape(n), mlt(ids, "Comment", c)))
    return ('  <SW.Tags.PlcTagTable ID="0"><AttributeList><Name>%s</Name></AttributeList>'
            '<ObjectList>%s</ObjectList></SW.Tags.PlcTagTable>' % (escape(name), objs))


def write(rel, text):
    p = os.path.join(IN, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def main():
    # ---------------- PLC_1
    ids = Ids()
    write("PLC_1/PLC tags/IO_1.xml", doc("2026-10-09T19:42:11.5120000Z", tag_table(ids, "IO_1", [
        ("Machine1_Home_Prox", "Bool", "%I10.0", "Machine 1 tool at home position (prox, 1 = home)"),
        ("Machine1_Drive_Ready", "Bool", "%I10.1", "Machine 1 drive ready / no drive fault"),
        ("Machine1_Cut_Request", "Bool", "%I10.2", "Cut request from flying-cut length logic"),
        ("Machine1_Fault_Reset_PB", "Bool", "%I10.3", "Operator desk fault reset pushbutton"),
        ("EStop_Chain_OK", "Bool", "%I0.0", "Exit section E-stop chain healthy (monitor only)"),
        ("Machine1_Drive_Enable", "Bool", "%Q20.0", "Enable command to machine 1 drive"),
        ("Machine1_Cut_Cmd", "Bool", "%Q20.1", "Cut command to machine 1 drive"),
        ("Machine1_Fault_Lamp", "Bool", "%Q20.2", "Machine 1 fault lamp at operator desk"),
        ("Strip_Speed_mpm", "Int", "%IW100", "Exit strip speed, m/min"),
    ])))

    ids = Ids()
    db = block("SW.Blocks.GlobalDB", ids, [("HeaderAuthor", "SAMPLE"), ("HeaderFamily", "Machine1"),
               ("HeaderVersion", "1.2"), ("MemoryLayout", "Optimized"), ("Name", "DB_Machine1"),
               ("Number", 212), ("ProgrammingLanguage", "DB")],
               interface([("Static", [
                   ("Seq_Step", "Int", "Sequence step: 0 idle, 10 cutting, 20 return to home", "0"),
                   ("Seq_Ready", "Bool", "Machine 1 permissives OK"),
                   ("Seq_Fault", "Bool", "Sequence fault latched"),
                   ("Fault_Code", "Word", "101 = home timeout, 102 = drive not ready during cut", "16#0"),
                   ("Last_Step", "Int", "Step reported by FC_Machine1_Step"),
                   ("Step_Time_ms", "DInt", "Time in current step, ms"),
                   ("Cut_Count", "DInt", "Cuts since reset"),
                   ("Timeouts", '"UDT_Machine1Timeouts"', "Sequence timeouts", None, [
                       ("Home_Timeout_ms", "DInt", "Max time to return home", "5000"),
                       ("Cut_Timeout_ms", "DInt", "Max time for cut stroke", "2000")]),
               ])]), "Machine 1 sequence data", "SAMPLE data block for machine 1 sequence.", [])
    write("PLC_1/Program blocks/Machine1/DB_Machine1.xml", doc("2026-10-09T19:42:12.0010000Z", db))

    # UDT (SW.Types.PlcStruct)
    ids = Ids()
    udt = ('  <SW.Types.PlcStruct ID="0"><AttributeList>%s<Name>UDT_Machine1Timeouts</Name></AttributeList>'
           '<ObjectList>%s%s</ObjectList></SW.Types.PlcStruct>') % (
        interface([("None", [
            ("Home_Timeout_ms", "DInt", "Max time for knife to return home", "5000"),
            ("Cut_Timeout_ms", "DInt", "Max time for cut stroke", "2000"),
            ("Limits", "Struct", "Plausibility limits", None, [
                ("Min_Speed_mpm", "Int", "Below this speed the watchdog is suppressed", "5")]),
        ])]),
        mlt(ids, "Comment", "SAMPLE: machine 1 sequence timeouts."), mlt(ids, "Title", "Machine 1 timeouts"))
    write("PLC_1/PLC data types/Machine1/UDT_Machine1Timeouts.xml", doc("2026-10-09T19:42:11.9000000Z", udt))

    # DB whose UDT member is exported without nested members (tia2md expands it from the UDT)
    ids = Ids()
    rdb = block("SW.Blocks.GlobalDB", ids, [("HeaderAuthor", "SAMPLE"), ("HeaderFamily", "Machine1"),
                ("HeaderVersion", "1.0"), ("MemoryLayout", "Optimized"), ("Name", "DB_Machine1Recipe"),
                ("Number", 213), ("ProgrammingLanguage", "DB")],
                interface([("Static", [("Active", '"UDT_Machine1Timeouts"', "Active timeout set"),
                                       ("Recipe_No", "Int", "Active recipe number", "1")])]),
                "Machine 1 recipe", "SAMPLE recipe DB; UDT member deliberately exported without nested members.", [])
    write("PLC_1/Program blocks/Machine1/DB_Machine1Recipe.xml", doc("2026-10-09T19:42:12.1000000Z", rdb))

    ids = Ids()
    n1, _ = lad_network(ids, "Machine 1 ready permissive",

                        "Machine 1 is ready when the tool is home, drive is ready and no sequence fault is latched.",
                        [("Contact", '"Machine1_Home_Prox"'), ("Contact", '"Machine1_Drive_Ready"'),
                         ("ContactNC", '"DB_Machine1".Seq_Fault'), ("Coil", '"DB_Machine1".Seq_Ready')])
    n2, _ = lad_network(ids, "Machine 1 drive enable",
                        "Drive enable requires ready permissive and healthy E-stop chain.",
                        [("Contact", '"DB_Machine1".Seq_Ready'), ("Contact", '"EStop_Chain_OK"'),
                         ("Coil", '"Machine1_Drive_Enable"')])
    # N3: fault -> lamp coil + MOVE fault code (branch)
    auid, a1 = sym_access(ids, '"DB_Machine1".Seq_Fault')
    luid, a2 = sym_access(ids, '"Machine1_Fault_Lamp"')
    kuid, a3 = sym_access(ids, "101:Word")
    fuid, a4 = sym_access(ids, '"DB_Machine1".Fault_Code')
    c, coil, mv = ids(), ids(), ids()
    n3 = compile_unit(ids, "LAD", ('<FlgNet xmlns="%s"><Parts>%s%s%s%s<Part Name="Contact" UId="%s" />'
          '<Part Name="Coil" UId="%s" /><Part Name="Move" UId="%s"><TemplateValue Name="Card" Type="Cardinality">1</TemplateValue></Part>'
          '</Parts><Wires><Wire UId="%s"><Powerrail /><NameCon UId="%s" Name="in" /></Wire>'
          '<Wire UId="%s"><IdentCon UId="%s" /><NameCon UId="%s" Name="operand" /></Wire>'
          '<Wire UId="%s"><NameCon UId="%s" Name="out" /><NameCon UId="%s" Name="in" /><NameCon UId="%s" Name="en" /></Wire>'
          '<Wire UId="%s"><IdentCon UId="%s" /><NameCon UId="%s" Name="operand" /></Wire>'
          '<Wire UId="%s"><IdentCon UId="%s" /><NameCon UId="%s" Name="in" /></Wire>'
          '<Wire UId="%s"><NameCon UId="%s" Name="out1" /><IdentCon UId="%s" /></Wire>'
          '</Wires></FlgNet>') % (FLG, a1, a2, a3, a4, c, coil, mv, ids(), c, ids(), auid, c, ids(), c, coil, mv,
                                  ids(), luid, coil, ids(), kuid, mv, ids(), mv, fuid),
          "Sequence fault indication", "Latched sequence fault lights the desk lamp and writes fault code 101.")
    # N4: call FC_Machine1_Step
    ruid, r1 = sym_access(ids, '"Machine1_Fault_Reset_PB"')
    suid, s1 = sym_access(ids, '"DB_Machine1".Last_Step')
    call = ids()
    n4 = compile_unit(ids, "LAD", ('<FlgNet xmlns="%s"><Parts>%s%s<Call UId="%s"><CallInfo Name="FC_Machine1_Step" BlockType="FC">'
          '<Parameter Name="Reset_In" Section="Input" Type="Bool" /><Parameter Name="Step_Out" Section="Output" Type="Int" />'
          '</CallInfo></Call></Parts><Wires><Wire UId="%s"><Powerrail /><NameCon UId="%s" Name="en" /></Wire>'
          '<Wire UId="%s"><IdentCon UId="%s" /><NameCon UId="%s" Name="Reset_In" /></Wire>'
          '<Wire UId="%s"><NameCon UId="%s" Name="Step_Out" /><IdentCon UId="%s" /></Wire></Wires></FlgNet>')
          % (FLG, r1, s1, call, ids(), call, ids(), ruid, call, ids(), call, suid),
          "Run machine 1 step logic", "Calls the SCL step logic every scan; reset input from desk pushbutton.")
    fb = block("SW.Blocks.FB", ids, [("HeaderAuthor", "SAMPLE"), ("HeaderFamily", "Machine1"),
               ("HeaderVersion", "1.3"), ("MemoryLayout", "Optimized"), ("Name", "FB_Machine1_Seq"),
               ("Number", 210), ("ProgrammingLanguage", "LAD")],
               interface([("Input", []), ("Output", []), ("Static", [("Spare", "Bool", "Unused")])]),
               "Machine 1 sequence", "SAMPLE: permissives, drive enable, fault indication and step-logic call for machine 1.",
               [n1, n2, n3, n4])
    write("PLC_1/Program blocks/Machine1/FB_Machine1_Seq.xml", doc("2026-10-09T19:42:12.4410000Z", fb))

    ids = Ids()
    scl1 = '''// Machine 1 step logic (SAMPLE)
IF #Reset_In AND NOT "DB_Machine1".Seq_Step = 10 THEN
    "DB_Machine1".Seq_Fault := FALSE;
    "DB_Machine1".Fault_Code := 16#0;
END_IF;
CASE "DB_Machine1".Seq_Step OF
    0:
        IF "Machine1_Cut_Request" AND "DB_Machine1".Seq_Ready THEN
            "DB_Machine1".Seq_Step := 10;
        END_IF;
    10:
        "Machine1_Cut_Cmd" := TRUE;
        IF NOT "Machine1_Home_Prox" THEN
            "DB_Machine1".Seq_Step := 20;
        END_IF;
    20:
        "Machine1_Cut_Cmd" := FALSE;
        IF "Machine1_Home_Prox" THEN
            "DB_Machine1".Cut_Count := "DB_Machine1".Cut_Count + 1;
            "DB_Machine1".Seq_Step := 0;
        END_IF;
END_CASE;
#Step_Out := "DB_Machine1".Seq_Step;'''
    scl2 = '''// Home-return watchdog (SAMPLE)
IF "DB_Machine1".Seq_Step = 20 AND "DB_Machine1".Step_Time_ms > "DB_Machine1".Timeouts.Home_Timeout_ms THEN
    "DB_Machine1".Seq_Fault := TRUE;
    "DB_Machine1".Fault_Code := 16#0065;
    "DB_Machine1".Seq_Step := 0;
END_IF;
IF "DB_Machine1".Seq_Step = 10 AND NOT "Machine1_Drive_Ready" THEN
    "DB_Machine1".Seq_Fault := TRUE;
    "DB_Machine1".Fault_Code := 16#0066;
END_IF;'''
    u1 = compile_unit(ids, "SCL", scl_tokens(ids, scl1), "Step sequencer",
                      "Steps: 0 idle -> 10 cut stroke (knife leaves home) -> 20 return home -> 0.")
    u2 = compile_unit(ids, "SCL", scl_tokens(ids, scl2), "Sequence watchdogs",
                      "Fault 101 (16#65): knife not home within Home_Timeout_ms. Fault 102 (16#66): drive not ready during cut.")
    fc = block("SW.Blocks.FC", ids, [("HeaderAuthor", "SAMPLE"), ("HeaderFamily", "Machine1"),
               ("HeaderVersion", "2.0"), ("MemoryLayout", "Optimized"), ("Name", "FC_Machine1_Step"),
               ("Number", 211), ("ProgrammingLanguage", "SCL")],
               interface([("Input", [("Reset_In", "Bool", "Fault reset request")]),
                          ("Output", [("Step_Out", "Int", "Current step")]), ("Return", [("Ret_Val", "Void")])]),
               "Machine 1 step logic", "SAMPLE SCL step sequencer and watchdogs for machine 1.", [u1, u2])
    write("PLC_1/Program blocks/Machine1/FC_Machine1_Step.xml", doc("2026-10-09T19:42:12.9020000Z", fc))

    # ---------------- PLC_2
    ids = Ids()
    write("PLC_2/PLC tags/IO_2.xml", doc("2026-10-09T20:05:40.0000000Z", tag_table(ids, "IO_2", [
        ("Machine2_Ready", "Bool", "%I4.0", "Machine 2 drive ready"),
        ("Machine2_Perm_Out", "Bool", "%Q8.0", "Machine 2 run permissive output"),
    ])))
    ids = Ids()
    n1, _ = lad_network(ids, "Machine 2 run permissive",
                        "Line run permissive comes from the line master CPU (not part of this export).",
                        [("Contact", '"Machine2_Ready"'), ("Contact", '"Line_Run_Perm"'),
                         ("Coil", '"Machine2_Perm_Out"')])
    fc2 = block("SW.Blocks.FC", ids, [("HeaderAuthor", "SAMPLE"), ("HeaderFamily", "Machine2"),
                ("HeaderVersion", "0.9"), ("MemoryLayout", "Optimized"), ("Name", "FC_Machine2_Perm"),
                ("Number", 120), ("ProgrammingLanguage", "LAD")], "",
                "Machine 2 permissives", "SAMPLE machine 2 permissive.", [n1])
    write("PLC_2/Program blocks/FC_Machine2_Perm.xml", doc("2026-10-09T20:05:41.0000000Z", fc2))

    # ---------------- Demo STL / mixed-language FC (invented names, not plant code)
    ids = Ids()
    write("PLC_1/PLC tags/Demo_IO.xml", doc("2026-10-09T19:42:11.6000000Z", tag_table(ids, "Demo_IO", [
        ("Demo_Pump_Start_PB", "Bool", "%I30.0", "Demo pump start pushbutton"),
        ("Demo_Pump_Stop_PB", "Bool", "%I30.1", "Demo pump stop pushbutton (NC)"),
        ("Demo_Pump_Run", "Bool", "%Q30.0", "Demo pump run command"),
        ("Demo_Pump_Fault", "Bool", "%M30.0", "Demo pump fault flag"),
        ("Demo_Pump_Starts", "Int", "%MW32", "Demo pump start counter"),
    ])))
    ids = Ids()
    s1 = stl_network(ids, "Demo pump start/stop latch", "SAMPLE STL: seal-in start/stop.", [
        ("//", "Start latch"),
        ("A", '"Demo_Pump_Start_PB"@Input,Bool,,240'), ("O", '"Demo_Pump_Run"@Output,Bool,,240'),
        ("A", '"Demo_Pump_Stop_PB"'),
        ("AN", '"Demo_Pump_Fault"@Memory,Bool,,240', "no fault"), ("=", '"Demo_Pump_Run"'),
        ("EMPTY",),
        ("A", '"Demo_Pump_Run"'), ("FP", "#Run_Edge"), ("JCN", ":SKIP"),
        ("L", '"Demo_Pump_Starts"@Memory,Int,,256'), ("L", "1"), ("+I",), ("T", '"Demo_Pump_Starts"'),
        ("LABEL", "SKIP", "NOP_0"),
        ("A", "%I30.2"), ("S", '"Demo_Pump_Fault"'),
        ("A", "#Reset"), ("R", '"Demo_Pump_Fault"'),
        ("EMPTY",), ("//", "Speed plausibility (internal token names)"),
        ("A_BRACK",), ("L", "#Speed_Ref"), ("L", "1.5"), ("MUL_R",), ("L", "#Speed_Max"), ("GT_R",), ("BRACKET",),
        ("O_BRACK",), ("L", '"Demo_Pump_Starts"'), ("L", "100"), ("GT_I",), ("BRACKET",),
        ("=", '"Demo_Pump_Fault"'),
        ("L", '"DB_Demo_Tank".Level@DB,Real,90,144'), ("T", '"DB_Demo_Tank".Level_Copy@DB,Real,90,14096'),
        ("A", '"DB_Demo_Tank".High@DB,Bool,90,1'),
        ("L", "#Mode"), ("JL", ":LEND"), ("JU", ":M0"), ("JU", ":M1"), ("LABEL", "LEND", "JU", ":SKIP2"),
        ("LABEL", "M0", "CLR"), ("LABEL", "M1", "SET"), ("LABEL", "SKIP2", "SAVE"),
        ("A", "#Pump.Cmd.Start", "struct path, 3 components"), ("=", "#Pump.Sts.Running.Bit"),
    ])
    s2 = stl_network(ids, "Demo timer call", "SAMPLE STL: CALL with parameters plus tolerance cases.", [
        ("CALL", "Demo_Pump_Timer", "Demo_Pump_Timer_DB",
         [("IN", "Input", '"Demo_Pump_Run"'), ("Q", "Output", "#Run_Confirmed")]),
        ("SET",), ("=", "#Run_Confirmed"),
        ("FUTURE_OP", '"Demo_Pump_Run"'),
        ("A", '"Demo_Pump_Aux"@Mystic,Bool,,8'),
        ("RAW", '<StlToken Text="A" UId="%s" /><FutureThing UId="%s" />' % (ids(), ids())),
        ("RAW", '<Mystery UId="%s" />' % ids()),
    ])
    l1, _ = lad_network(ids, "Demo LAD permissive", "SAMPLE LAD network in a mixed block.",
                        [("Contact", '"Demo_Pump_Run"'), ("Coil", "#Run_Confirmed")])
    c1 = compile_unit(ids, "SCL", scl_tokens(ids, '#Run_Confirmed := "Demo_Pump_Run" AND NOT "Demo_Pump_Fault";'),
                      "Demo SCL confirm", "SAMPLE SCL network in a mixed block.")
    fc3 = block("SW.Blocks.FC", ids, [("HeaderAuthor", "SAMPLE"), ("HeaderFamily", "Demo"),
                ("HeaderVersion", "0.1"), ("MemoryLayout", "Optimized"), ("Name", "FC_Demo_Pump_Start"),
                ("Number", 900), ("ProgrammingLanguage", "STL")],
                interface([("Input", [("Reset", "Bool", "Fault reset")]),
                           ("Output", [("Run_Confirmed", "Bool", "Run confirmed")]),
                           ("Temp", [("Run_Edge", "Bool", "Edge memory"), ("Speed_Ref", "Real", ""),
                                     ("Speed_Max", "Real", ""), ("Mode", "Int", "")]),
                           ("InOut", [("Pump", "Struct", "Demo pump data", None, [
                               ("Cmd", "Struct", "", None, [("Start", "Bool", "")]),
                               ("Sts", "Struct", "", None, [("Running", "Struct", "", None, [("Bit", "Bool", "")])])])])]),
                "Demo pump start (mixed LAD/SCL/STL)", "SAMPLE mixed-language block; STL shape UNVERIFIED.",
                [s1, s2, l1, c1])
    write("PLC_1/Program blocks/Demo/FC_Demo_Pump_Start.xml", doc("2026-10-09T19:42:12.5000000Z", fc3))

    # Invented PID-style technology-object instance DB (SimaticML root used by
    # TIA Openness Export of TechnologicalInstanceDB). Not plant code.
    ids = Ids()
    to = block("SW.TechnologicalObjects.TechnologicalInstanceDB", ids,
               [("InstanceOfName", "PID_Compact"),
                ("MemoryLayout", "Optimized"),
                ("Name", "PID_1"),
                ("Number", 4250),
                ("OfSystemLibElement", "PID_Compact"),
                ("OfSystemLibVersion", "3.1"),
                ("ProgrammingLanguage", "DB")],
               interface([("Static", [
                   ("Setpoint", "Real", "PID setpoint (SAMPLE)", "0.0"),
                   ("Input", "Real", "process value (SAMPLE)"),
                   ("Output", "Real", "manipulated value (SAMPLE)"),
                   ("Disturbance", "Real", "disturbance input (SAMPLE)"),
               ])]),
               "Demo PID technology object",
               "SAMPLE: invented PID_Compact-style technology object for converter tests; not plant code.",
               [])
    write("PLC_1/technology_objects/PID_1.xml", doc("2026-11-24T00:00:00Z", to))

    ids = Ids()
    cpid = compile_unit(ids, "SCL",
        scl_tokens(ids, '"PID_1".Setpoint := 21.5;'),
        "Write PID setpoint", "SAMPLE: global access to a technology-object member.")
    fcpid = block("SW.Blocks.FC", ids, [("HeaderAuthor", "SAMPLE"), ("HeaderFamily", "Demo"),
                ("HeaderVersion", "0.1"), ("MemoryLayout", "Optimized"), ("Name", "FC_Demo_PID"),
                ("Number", 901), ("ProgrammingLanguage", "SCL")],
                interface([("Input", []), ("Output", [])]),
                "Demo PID setpoint write",
                "SAMPLE: one SCL assignment to PID_1.Setpoint.",
                [cpid])
    write("PLC_1/Program blocks/Demo/FC_Demo_PID.xml", doc("2026-11-24T00:00:00Z", fcpid))

    # ---------------- PLC_2 demo valves (0.7.0): FB + two instance DBs, box instructions,
    # S5 timers / counters / math / OPN / periphery in STL. Invented names, not plant code.
    ids = Ids()
    write("PLC_2/PLC tags/Demo_S5.xml", doc("2026-11-30T12:00:00.0000000Z", tag_table(ids, "Demo_S5", [
        ("Demo_T_Travel", "Timer", "%T326", "Demo S5 travel timer"),
        ("Demo_T_Off", "Timer", "%T1001", "Demo S5 off-delay timer"),
        ("Demo_C_Parts", "Counter", "%C12", "Demo S5 parts counter"),
        ("Demo_Valve1_Open_PB", "Bool", "%I5.0", "Demo valve 1 open pushbutton"),
        ("Demo_Valve2_Open_PB", "Bool", "%I5.1", "Demo valve 2 open pushbutton"),
        ("Demo_Valve_Close_All", "Bool", "%I5.2", "Demo close-all pushbutton"),
        ("Demo_Valve1_Open_Lamp", "Bool", "%Q9.0", "Demo valve 1 open lamp"),
        ("Demo_Valve2_Open_Lamp", "Bool", "%Q9.1", "Demo valve 2 open lamp"),
        ("Demo_Valve2_Travel_Done", "Bool", "%M40.0", "Demo valve 2 travel done"),
        ("Demo_Flow_Raw", "Word", "%IW920:P", "Demo flow raw value (periphery)"),
        ("Demo_Flow_Out", "Word", "%QW920:P", "Demo flow output (periphery)"),
        ("Demo_Angle", "Real", "%MD44", "Demo angle, rad"),
        ("Demo_Result", "Real", "%MD48", "Demo math result"),
    ])))

    def valve_itf(pt, travel, with_timer_members):
        timer_subs = [("IN", "Bool", ""), ("PT", "Time", "", pt), ("Q", "Bool", ""), ("ET", "Time", "")] \
            if with_timer_members else None
        return interface([
            ("Input", [("Open_Cmd", "Bool", "Open command"), ("Close_Cmd", "Bool", "Close command")]),
            ("Output", [("Is_Open", "Bool", "Valve is open"), ("Fault", "Bool", "Travel fault")]),
            ("InOut", []),
            ("Static", [("Travel_Timer", "TON_TIME", "Travel time monitor", None, timer_subs),
                        ("Travel_ms", "DInt", "Allowed travel time, ms", travel)]),
        ] + ([] if with_timer_members else [("Temp", [("Tmp_Open", "Bool", "")]),
                                             ("Constant", [("Max_Retries", "Int", "", "3")])]))

    ids = Ids()
    cu, ou, tu, ptu, qu = ids(), ids(), ids(), ids(), ids()
    _, ca = sym_access(ids, "#Open_Cmd")
    ca_uid = ca.split('UId="')[1].split('"')[0]
    _, pa = sym_access(ids, "T#3S:Time")
    pa_uid = pa.split('UId="')[1].split('"')[0]
    _, qa = sym_access(ids, "#Is_Open")
    qa_uid = qa.split('UId="')[1].split('"')[0]
    v1 = compile_unit(ids, "LAD", (
        '<FlgNet xmlns="%s"><Parts>%s%s%s<Part Name="Contact" UId="%s" />'
        '<Part Name="TON" Version="1.0" UId="%s"><Instance Scope="LocalVariable" UId="%s">'
        '<Component Name="Travel_Timer" /></Instance><TemplateValue Name="time_type" Type="Type">Time</TemplateValue></Part>'
        '</Parts><Wires><Wire UId="%s"><Powerrail /><NameCon UId="%s" Name="in" /></Wire>'
        '<Wire UId="%s"><IdentCon UId="%s" /><NameCon UId="%s" Name="operand" /></Wire>'
        '<Wire UId="%s"><NameCon UId="%s" Name="out" /><NameCon UId="%s" Name="IN" /></Wire>'
        '<Wire UId="%s"><IdentCon UId="%s" /><NameCon UId="%s" Name="PT" /></Wire>'
        '<Wire UId="%s"><NameCon UId="%s" Name="Q" /><IdentCon UId="%s" /></Wire>'
        '</Wires></FlgNet>') % (FLG, ca, pa, qa, cu, tu, ids(), ids(), cu, ids(), ca_uid, cu,
                                ids(), cu, tu, ids(), pa_uid, tu, ids(), tu, qa_uid),
        "Travel monitor", "IEC on-delay timer (multi-instance) confirms the valve opened.")
    v2, _ = lad_network(ids, "Travel fault", "Close command while not open raises the fault output.",
                        [("Contact", "#Close_Cmd"), ("ContactNC", "#Is_Open"), ("Coil", "#Fault")])
    fbv = block("SW.Blocks.FB", ids, [("HeaderAuthor", "SAMPLE"), ("HeaderFamily", "Valves"),
                ("HeaderVersion", "1.0"), ("MemoryLayout", "Optimized"), ("Name", "FB_Demo_Valve"),
                ("Number", 300), ("ProgrammingLanguage", "LAD")],
                valve_itf("T#3S", "3000", False), "Demo valve",
                "SAMPLE: generic valve with travel-time monitor.", [v1, v2])
    write("PLC_2/Program blocks/Valves/FB_Demo_Valve.xml", doc("2026-11-30T12:00:01.0000000Z", fbv))

    for n, (name, num, pt, travel) in enumerate((("Valve1_DB", 301, "T#3S", "3000"),
                                                  ("Valve2_DB", 302, "T#5S", "5000"))):
        ids = Ids()
        idb = block("SW.Blocks.InstanceDB", ids, [("HeaderAuthor", "SAMPLE"), ("HeaderFamily", "Valves"),
                    ("HeaderVersion", "1.0"), ("InstanceOfName", "FB_Demo_Valve"), ("MemoryLayout", "Optimized"),
                    ("Name", name), ("Number", num), ("ProgrammingLanguage", "DB")],
                    valve_itf(pt, travel, True), "Demo valve %d instance" % (n + 1),
                    "SAMPLE instance DB of FB_Demo_Valve.", [])
        write("PLC_2/Program blocks/Valves/%s.xml" % name, doc("2026-11-30T12:00:0%d.0000000Z" % (2 + n), idb))

    ids = Ids()
    units = []
    for k, (inst, pb, lamp) in enumerate((("Valve1_DB", "Demo_Valve1_Open_PB", "Demo_Valve1_Open_Lamp"),
                                          ("Valve2_DB", "Demo_Valve2_Open_PB", "Demo_Valve2_Open_Lamp"))):
        puid, pacc = sym_access(ids, '"%s"' % pb)
        luid, lacc = sym_access(ids, '"%s"' % lamp)
        call = ids()
        units.append(compile_unit(ids, "LAD", (
            '<FlgNet xmlns="%s"><Parts>%s%s<Call UId="%s"><CallInfo Name="FB_Demo_Valve" BlockType="FB">'
            '<Instance Scope="GlobalVariable" UId="%s"><Component Name="%s" /></Instance>'
            '<Parameter Name="Open_Cmd" Section="Input" Type="Bool" /><Parameter Name="Is_Open" Section="Output" Type="Bool" />'
            '</CallInfo></Call></Parts><Wires><Wire UId="%s"><Powerrail /><NameCon UId="%s" Name="en" /></Wire>'
            '<Wire UId="%s"><IdentCon UId="%s" /><NameCon UId="%s" Name="Open_Cmd" /></Wire>'
            '<Wire UId="%s"><NameCon UId="%s" Name="Is_Open" /><IdentCon UId="%s" /></Wire></Wires></FlgNet>')
            % (FLG, pacc, lacc, call, ids(), inst, ids(), call, ids(), puid, call, ids(), call, luid),
            "Valve %d" % (k + 1), "Runs FB_Demo_Valve with instance %s." % inst))
    n3, _ = lad_network(ids, "Close all", "Close-all pushbutton writes the instance input directly.",
                        [("Contact", '"Demo_Valve_Close_All"'), ("Coil", '"Valve1_DB".Close_Cmd')])
    n4, _ = lad_network(ids, "Valve 2 travel done", "Reads a member of the multi-instance timer in the instance DB.",
                        [("Contact", '"Valve2_DB".Travel_Timer.Q'), ("Coil", '"Demo_Valve2_Travel_Done"')])
    units.extend([n3, n4])
    s5 = stl_network(ids, "S5 timers, counters, math", "SAMPLE STL: S5 timers, counter, math, OPN, periphery.", [
        ("A", '"Demo_Valve1_Open_PB"@Input,Bool,,40'), ("L", "S5T#3S"),
        ("OnDelay", '"Demo_T_Travel"@Timer,Timer,,326'),
        ("A", '"Demo_T_Travel"@Timer,Timer,,326'), ("=", '"Demo_Valve2_Travel_Done"@Memory,Bool,,320'),
        ("A", '"Demo_Valve_Close_All"'),
        ("RAW", '<StlToken Text="OffDelay" UId="%s" /><Access Scope="Address" UId="%s">'
                '<Address Area="Timer" Type="Timer" BitOffset="1001" /></Access>' % (ids(), ids())),
        ("L", '"Demo_C_Parts"@Counter,Counter,,12'),
        ("L", '"Demo_Flow_Raw"@PeripheryInput,Word,,7360'), ("T", '"Demo_Flow_Out"@PeripheryOutput,Word,,7360'),
        ("L", '"Demo_Angle"@Memory,Real,,352'), ("COS",), ("SIN",), ("ASIN",), ("TAN",), ("ACOS",), ("ATAN",),
        ("SQR",), ("SQRT",), ("EXP",), ("LN",), ("ABS",), ("T", '"Demo_Result"@Memory,Real,,384'),
        ("RAW", '<StlToken Text="OPEN_DB" UId="%s" /><Access Scope="GlobalVariable" UId="%s"><Symbol>'
                '<Component Name="Valve1_DB" /><Address Area="DB" Type="Block_DB" BlockNumber="301" Informative="true" />'
                '</Symbol></Access>' % (ids(), ids())),
        ("RAW", '<StlToken Text="OPEN_DB" UId="%s" /><Access Scope="Address" UId="%s">'
                '<Address Area="DB" BlockNumber="302" /></Access>' % (ids(), ids())),
    ])
    units.append(s5)
    units.append(compile_unit(ids, "LAD", '<FlgNet xmlns="%s"><Parts /><Wires /></FlgNet>' % FLG,
                              "", ""))   # empty network (lean mode drops it)
    fcv = block("SW.Blocks.FC", ids, [("HeaderAuthor", "SAMPLE"), ("HeaderFamily", "Valves"),
                ("HeaderVersion", "1.0"), ("MemoryLayout", "Optimized"), ("Name", "FC_Demo_Valves"),
                ("Number", 310), ("ProgrammingLanguage", "LAD")],
                interface([("Input", []), ("Output", []), ("Temp", [("Tmp", "Real", "")])]),
                "Demo valves", "SAMPLE: runs two valve instances; S5 timer and math examples in STL.", units)
    write("PLC_2/Program blocks/Valves/FC_Demo_Valves.xml", doc("2026-11-30T12:00:05.0000000Z", fcv))

    # export_info.json in the shape exporter/TiaExport.exe writes
    with open(os.path.join(IN, "export_info.json"), "w") as f:
        json.dump({
            "project": "SAMPLE_Project",
            "project_path": "C:\\TIA\\SAMPLE_Project\\SAMPLE_Project.ap19",
            "project_version": "2026.10-r3",
            "project_author": "SAMPLE",
            "project_last_modified": "2026-10-09T18:55:02Z",
            "tia_version": "V19",
            "openness_assembly_version": "19.0.0.0",
            "export_time": "2026-10-09T19:42:10Z",
            "exporter": "TiaExport 0.1.0",
            "export_options": "WithDefaults|WithReadOnly",
            "note": "Synthetic sample, not plant code.",
            "cpus": {
                "PLC_1": {"model": "6ES7 518-4AP00-0AB0", "device": "Station_1",
                                 "device_item": "PLC_1", "plc_software": "PLC_1", "firmware_version": "V3.1"},
                "PLC_2": {"model": "6ES7 516-3AN02-0AB0", "device": "Station_2",
                                  "device_item": "PLC_2", "plc_software": "PLC_2", "firmware_version": "V3.1"}},
            "counts": {"ok": 20, "skipped": 0, "errors": 0, "warnings": 0},
        }, f, indent=2)
        f.write("\n")

    # hardware.json in the shape exporter/TiaExport.exe writes (schema tia-export.hardware/1)
    def item(name, pos, order=None, fw=None, cls="None", nodes=None, ios=None, itype=None):
        o = {"name": name, "type_identifier": ("OrderNumber:%s/%s" % (order, fw)) if order else None,
             "classification": cls, "position_number": pos, "order_number": order, "firmware_version": fw}
        if nodes is not None:
            o.update({"interface_type": itype or "Ethernet", "nodes": nodes, "io_systems": ios or []})
        return o

    def node(ip, pn, subnet, auto=False, name="E1"):
        return {"node": name, "ip": ip, "subnet_mask": "255.255.255.0", "pn_device_name": pn,
                "pn_device_name_auto": "True" if auto else "False", "subnet": subnet}

    io_sys_1 = "PROFINET IO-System IO_1 (100)"
    hw = {
        "schema": "tia-export.hardware/1", "project": "SAMPLE_Project", "exported_utc": "2026-10-09T19:42:20Z",
        "plcs": [
            {"cpu": "PLC_1", "plc_software": "PLC_1", "device": "Station_1",
             "device_item": "PLC_1", "order_number": "6ES7 518-4AP00-0AB0", "firmware_version": "V3.1"},
            {"cpu": "PLC_2", "plc_software": "PLC_2", "device": "Station_2",
             "device_item": "PLC_2", "order_number": "6ES7 516-3AN02-0AB0", "firmware_version": "V3.1"}],
        "devices": [
            {"name": "Station_1", "type_identifier": "System:Device.S71500", "items": [
                item("Rail_0", 0),
                item("PLC_1", 1, "6ES7 518-4AP00-0AB0", "V3.1", "CPU"),
                item("PROFINET interface_1", 32768, nodes=[node("10.20.30.10", "plc-1", "PN/IE_1")],
                     ios=[{"role": "controller", "io_system": io_sys_1}]),
                item("PROFINET interface_2", 32769, nodes=[node("192.168.50.10", "plc-1-x2", "PN/IE_PLANT", name="E2")]),
                item("DI 32x24VDC HF_1", 2, "6ES7 521-1BL00-0AB0", "V2.2"),
                item("DQ 32x24VDC/0.5A HF_1", 3, "6ES7 522-1BL01-0AB0", "V1.1")]},
            {"name": "ET200SP_1", "type_identifier": "System:Device.ET200SP", "items": [
                item("IM155-6PN HF", 0, "6ES7 155-6AU01-0CN0", "V4.2"),
                item("PROFINET interface", 32768, nodes=[node("10.20.30.21", "et200sp-1", "PN/IE_1")],
                     ios=[{"role": "device", "io_system": io_sys_1}]),
                item("DI 16x24VDC ST_1", 1, "6ES7 131-6BH01-0BA0", "V2.0")]},
            {"name": "Machine1_Drive", "type_identifier": "System:Device.SINAMICS", "items": [
                item("CU320-2 PN", 0, "6SL3040-1MA01-0AA0", "V5.2"),
                item("PROFINET interface", 32768, nodes=[node("10.20.30.31", "machine1-drive", "PN/IE_1")],
                     ios=[{"role": "device", "io_system": io_sys_1}])]},
            {"name": "HMI_1", "type_identifier": "System:Device.Unified", "items": [
                item("MTP1500 Unified", 0, "6AV2 128-3QB06-0AX1", "V19.0"),
                item("PROFINET interface", 1, nodes=[node("192.168.50.40", "hmi-1", "PN/IE_PLANT", auto=True)])]},
            {"name": "Station_2", "type_identifier": "System:Device.S71500", "items": [
                item("PLC_2", 1, "6ES7 516-3AN02-0AB0", "V3.1", "CPU"),
                item("PROFINET interface_1", 32768, nodes=[node("10.20.40.10", "plc-2", "PN/IE_2")],
                     ios=[{"role": "controller", "io_system": "PROFINET IO-System IO_2 (100)"}])]},
            {"name": "Spare_ET200SP", "type_identifier": "System:Device.ET200SP", "items": [
                item("IM155-6PN ST", 0, "6ES7 155-6AU00-0BN0", "V4.1")]},
        ]}
    with open(os.path.join(IN, "hardware.json"), "w") as f:
        json.dump(hw, f, indent=2)
        f.write("\n")
    print("sample inputs written to", IN)


if __name__ == "__main__":
    main()
