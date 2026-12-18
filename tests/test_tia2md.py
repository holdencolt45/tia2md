import contextlib, csv, io, json, os, re, shutil, sys, tempfile, time, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import tia2md  # noqa: E402

SAMPLE_IN = os.path.join(ROOT, "samples", "input")


def run(inp, out, *extra):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return tia2md.main(["convert", "--in", inp, "--out", out] + list(extra))


def wtext(p, s):
    with open(p, "w", encoding="utf-8") as f:
        f.write(s)


def rtext(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_front_matter_on_every_md(self):
        out = os.path.join(self.tmp, "o")
        run(SAMPLE_IN, out)
        req = ["doc_id", "doc_type", "tia_project", "source_path", "source_sha256"]
        n = 0
        for dp, _, fs in os.walk(out):
            for f in fs:
                if f.endswith(".md"):
                    n += 1
                    txt = rtext(os.path.join(dp, f))
                    self.assertTrue(txt.startswith("---\n"), f)
                    fm = txt.split("---\n")[1]
                    for k in (req if "index" not in f else ["doc_id"]):
                        self.assertIn(k + ":", fm, "%s missing %s" % (f, k))
        self.assertGreaterEqual(n, 9)

    def test_block_fm_and_network_sections(self):
        out = os.path.join(self.tmp, "o")
        run(SAMPLE_IN, out)
        txt = rtext(os.path.join(out, "cpus/PLC_1/blocks/FB_Machine1_Seq.md"))
        fm = tia2md.mini_yaml_load(txt.split("---\n")[1])
        self.assertEqual(fm["block_number"], 210)
        self.assertEqual(fm["block_type"], "FB")
        self.assertEqual(fm["block_language"], "LAD")
        self.assertEqual(fm["cpu"], "PLC_1")
        self.assertEqual(fm["block_version"], "1.3")
        self.assertEqual(len(fm["source_sha256"]), 64)
        self.assertEqual(fm["network_ids"], ["FB_Machine1_Seq#N%d" % i for i in range(1, 5)])
        # each network section is self-contained
        sections = re.split(r"\n(?=## )", txt)
        nets = [s for s in sections if " - Network " in s.split("\n")[0]]
        self.assertEqual(len(nets), 4)
        for s in nets:
            head = s.split("\n")[0]
            self.assertIn("FB_Machine1_Seq", head)
            self.assertIn("PLC_1", head)
            self.assertIn("Network title:", s)
            self.assertIn("Network comment:", s)
            self.assertIn("> Cite:", s)

    def test_deterministic_and_revision(self):
        a, b = os.path.join(self.tmp, "a"), os.path.join(self.tmp, "b")
        run(SAMPLE_IN, a)
        run(SAMPLE_IN, b)
        ma, mb = load(os.path.join(a, "manifest.json")), load(os.path.join(b, "manifest.json"))
        self.assertEqual(ma["revision_id"], mb["revision_id"])
        self.assertEqual([d["doc_sha256"] for d in ma["docs"]], [d["doc_sha256"] for d in mb["docs"]])
        self.assertEqual(ma["artifacts"], mb["artifacts"])

    def test_reexport_diff(self):
        src = os.path.join(self.tmp, "in")
        shutil.copytree(SAMPLE_IN, src)
        a, b = os.path.join(self.tmp, "a"), os.path.join(self.tmp, "b")
        run(src, a)
        p = os.path.join(src, "PLC_1/Program blocks/Machine1/FC_Machine1_Step.xml")
        s = rtext(p).replace("<HeaderVersion>2.0<", "<HeaderVersion>2.1<")
        wtext(p, s)
        run(src, b)
        ma, mb = load(os.path.join(a, "manifest.json")), load(os.path.join(b, "manifest.json"))
        self.assertNotEqual(ma["revision_id"], mb["revision_id"])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = tia2md.main(["diff", os.path.join(a, "manifest.json"), os.path.join(b, "manifest.json")])
        self.assertEqual(rc, 1)
        self.assertIn("CHANGED  PLC_1/block/FC_Machine1_Step (content, version 2.0->2.1)", buf.getvalue())
        self.assertNotIn("FB_Machine1_Seq", buf.getvalue())

    def test_reexport_metadata_only_keeps_revision(self):
        """Openness stamps DocumentInfo/Created on every export; that alone must not change the revision."""
        src = os.path.join(self.tmp, "in")
        shutil.copytree(SAMPLE_IN, src)
        a, b = os.path.join(self.tmp, "a"), os.path.join(self.tmp, "b")
        run(src, a)
        for dp, _, fs in os.walk(src):
            for f in fs:
                if f.endswith(".xml") and not f.startswith("._"):
                    p = os.path.join(dp, f)
                    wtext(p, re.sub(r"<Created>[^<]*</Created>", "<Created>2027-01-01T00:00:00.0000000Z</Created>", rtext(p)))
        hwp = os.path.join(src, "hardware.json")
        hw = load(hwp)
        hw["exported_utc"] = "2027-01-01T00:00:00Z"
        wtext(hwp, json.dumps(hw))
        run(src, b)
        ma, mb = load(os.path.join(a, "manifest.json")), load(os.path.join(b, "manifest.json"))
        self.assertEqual(ma["revision_id"], mb["revision_id"])
        self.assertNotEqual(ma["docs"][0]["source_sha256"], mb["docs"][0]["source_sha256"])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = tia2md.main(["diff", os.path.join(a, "manifest.json"), os.path.join(b, "manifest.json")])
        self.assertEqual(rc, 0)
        self.assertIn("no engineering changes (revision unchanged)", buf.getvalue())
        self.assertIn("differ only in export metadata", buf.getvalue())

    def test_exporter_layout_matches(self):
        """The C# exporter writes the folder names and files tia2md reads."""
        cs = rtext(os.path.join(ROOT, "exporter", "src", "Exporter.cs"))
        for folder in ("Program blocks", "PLC tags", "PLC data types"):
            self.assertIn('"%s"' % folder, cs)
            self.assertTrue(any(os.path.isdir(os.path.join(SAMPLE_IN, c, folder))
                                for c in ("PLC_1",)), folder)
        self.assertIn('"technology_objects"', cs)
        self.assertTrue(os.path.isdir(os.path.join(SAMPLE_IN, "PLC_1", "technology_objects")))
        options = rtext(os.path.join(ROOT, "exporter", "src", "Options.cs"))
        self.assertIn("--no-technology-objects", options)
        self.assertIn("TiaExport 0.3.0", cs)
        for f in ("export_info.json", "hardware.json"):
            self.assertIn('"%s"' % f, cs)
        for key in ('"project"', '"project_path"', '"project_last_modified"', '"tia_version"', '"export_time"',
                    '"cpus"', '"model"', '"plcs"', '"devices"', '"io_systems"', '"pn_device_name"', '"ip"'):
            self.assertIn(key, cs)

    def test_catalog_read_write(self):
        out = os.path.join(self.tmp, "o")
        run(SAMPLE_IN, out)
        cat = load(os.path.join(out, "tags_catalog.json"))
        self.assertEqual(cat["schema"], "tia2md.tags_catalog/2")
        self.assertEqual(cat["catalog_mode"], "compact")
        self.assertEqual(cat["catalog_depth"], 1)
        self.assertFalse(cat["truncated"])
        tags = {t["tag_id"]: t for t in cat["tags"]}
        g = lambda k: tags["PLC_1:" + k]
        self.assertEqual(g("Machine1_Drive_Enable")["written_by_networks"], ["FB_Machine1_Seq#N2"])   # coil
        self.assertEqual(g("Machine1_Drive_Enable")["read_by_networks"], [])
        self.assertEqual(g("Machine1_Cut_Cmd")["written_by_networks"], ["FC_Machine1_Step#N1"])      # SCL :=
        self.assertIn("FB_Machine1_Seq#N3", g("DB_Machine1.Fault_Code")["written_by_networks"])  # MOVE out1
        self.assertEqual(g("DB_Machine1.Last_Step")["written_by_networks"], ["FB_Machine1_Seq#N4"])  # call output
        self.assertEqual(g("Machine1_Fault_Reset_PB")["read_by_networks"], ["FB_Machine1_Seq#N4"])
        # default catalog is compact: nested UDT members are not rows; access rolls up to the parent
        self.assertNotIn("PLC_1:DB_Machine1.Timeouts.Home_Timeout_ms", tags)
        self.assertEqual(g("DB_Machine1.Timeouts")["datatype"], '"UDT_Machine1Timeouts"')
        self.assertEqual(g("DB_Machine1.Timeouts")["member_count"], 2)
        self.assertEqual(g("DB_Machine1.Timeouts")["read_by_networks"], ["FC_Machine1_Step#N2"])
        self.assertEqual(g("Machine1_Home_Prox")["address"], "%I10.0")
        rows = list(csv.DictReader(io.StringIO(rtext(os.path.join(out, "tags_catalog.csv")))))
        self.assertEqual(len(rows), len(tags))
        self.assertEqual(g("PID_1.Setpoint")["written_by_networks"], ["FC_Demo_PID#N1"])
        self.assertEqual(len(tags), 55)
        man = load(os.path.join(out, "manifest.json"))
        self.assertIn("Line_Run_Perm", [u["symbol"] for u in man["unresolved_references"]])
        self.assertEqual(man["catalog_mode"], "compact")
        self.assertEqual(man["catalog_depth"], 1)
        self.assertEqual(man["catalog_rows"], man["tag_count"])
        self.assertFalse(man["truncated"])

    def test_assets_optional(self):
        src = os.path.join(self.tmp, "in")
        shutil.copytree(SAMPLE_IN, src)
        os.remove(os.path.join(src, "asset_map.yaml"))
        out = os.path.join(self.tmp, "o")
        run(src, out)
        self.assertFalse(os.path.exists(os.path.join(out, "assets")))
        out2 = os.path.join(self.tmp, "o2")
        run(src, out2, "--asset-map", os.path.join(ROOT, "asset_map.sample.yaml"))
        page = rtext(os.path.join(out2, "assets/machine-1.md"))
        self.assertIn("FC_Machine1_Step#N2", page)
        self.assertIn("Machine1_Cut_Cmd", page)
        self.assertNotIn("Machine2", page)

    def test_bad_asset_map_is_warning(self):
        src = os.path.join(self.tmp, "in")
        shutil.copytree(SAMPLE_IN, src)
        wtext(os.path.join(src, "asset_map.yaml"), "assets:\n  - name: X\n   bad: indent\n")
        out = os.path.join(self.tmp, "o")
        run(src, out)
        self.assertTrue(any("asset_map" in w for w in load(os.path.join(out, "manifest.json"))["warnings"]))

    def test_mini_yaml(self):
        y = tia2md.mini_yaml_load('''
# c
assets:
  - name: "Machine 1: Main"   # trailing comment
    cpus: [A, "B C"]
    blocks:
      - "*X*"
      - Y
    empty:
  - id: two
top: 3
''')
        self.assertEqual(y["assets"][0], {"name": "Machine 1: Main", "cpus": ["A", "B C"],
                                          "blocks": ["*X*", "Y"], "empty": None})
        self.assertEqual(y["assets"][1], {"id": "two"})
        self.assertEqual(y["top"], 3)
        self.assertEqual(tia2md.load_yaml(os.path.join(ROOT, "asset_map.sample.yaml"))["assets"][1]["tags"],
                         ["Machine2_*"])

    def test_flat_input_with_cpu(self):
        flat = os.path.join(self.tmp, "flat")
        os.makedirs(flat)
        shutil.copy(os.path.join(SAMPLE_IN, "PLC_2/Program blocks/FC_Machine2_Perm.xml"), flat)
        out = os.path.join(self.tmp, "o")
        run(flat, out, "--cpu", "MY_CPU", "--project", "P")
        m = load(os.path.join(out, "manifest.json"))
        self.assertEqual(m["docs"][0]["doc_id"], "MY_CPU/block/FC_Machine2_Perm")
        self.assertEqual(m["tia_project"], "P")

    def test_non_block_xml_skipped(self):
        src = os.path.join(self.tmp, "in")
        os.makedirs(os.path.join(src, "C"))
        wtext(os.path.join(src, "C", "hw.xml"), '<?xml version="1.0"?><Document><Other/></Document>')
        wtext(os.path.join(src, "C", "broken.xml"), "<Document>")
        out = os.path.join(self.tmp, "o")
        run(src, out)
        m = load(os.path.join(out, "manifest.json"))
        self.assertEqual(m["skipped_files"], ["C/hw.xml"])
        self.assertTrue(any("broken.xml" in w for w in m["warnings"]))

    # ---------------------------------------------------------------- UDTs
    def test_udt_doc(self):
        out = os.path.join(self.tmp, "o")
        run(SAMPLE_IN, out)
        txt = rtext(os.path.join(out, "cpus/PLC_1/types/UDT_Machine1Timeouts.md"))
        fm = tia2md.mini_yaml_load(txt.split("---\n")[1])
        self.assertEqual(fm["doc_id"], "PLC_1/udt/UDT_Machine1Timeouts")
        self.assertEqual(fm["doc_type"], "udt")
        self.assertEqual(fm["block_type"], "UDT")
        self.assertEqual(fm["cpu"], "PLC_1")
        self.assertEqual(len(fm["source_sha256"]), 64)
        self.assertEqual(fm["used_by"], ["PLC_1/block/DB_Machine1", "PLC_1/block/DB_Machine1Recipe"])
        self.assertIn("| Limits.Min_Speed_mpm | Int | 5 |", txt)
        for sec in re.split(r"\n(?=## )", txt)[1:]:
            self.assertIn("UDT_Machine1Timeouts", sec.split("\n")[0])
            self.assertIn("PLC_1", sec.split("\n")[0])
            self.assertIn("> Cite:", sec)
        m = load(os.path.join(out, "manifest.json"))
        self.assertIn("PLC_1/udt/UDT_Machine1Timeouts", [d["doc_id"] for d in m["docs"]])

    def test_udt_members_in_catalog(self):
        out = os.path.join(self.tmp, "o")
        run(SAMPLE_IN, out, "--catalog-full")
        tags = {t["tag_id"]: t for t in load(os.path.join(out, "tags_catalog.json"))["tags"]}
        # nested <Sections> under a UDT-typed member (TIA WithDefaults layout)
        e = tags["PLC_1:DB_Machine1.Timeouts.Home_Timeout_ms"]
        self.assertEqual(e["read_by_networks"], ["FC_Machine1_Step#N2"])
        self.assertIsNone(e["note"])
        # UDT member exported without nested members -> expanded from the UDT doc, flagged
        e = tags["PLC_1:DB_Machine1Recipe.Active.Limits.Min_Speed_mpm"]
        self.assertEqual(e["datatype"], "Int")
        self.assertIn("expanded from UDT UDT_Machine1Timeouts", e["note"])
        self.assertEqual(tia2md.udt_ref('Array[0..3] of "UDT_X"'), "UDT_X")
        self.assertIsNone(tia2md.udt_ref("DInt"))

    # ------------------------------------------------------------ hardware
    def test_hw_pages(self):
        out = os.path.join(self.tmp, "o")
        run(SAMPLE_IN, out)
        txt = rtext(os.path.join(out, "cpus/PLC_1/hw.md"))
        fm = tia2md.mini_yaml_load(txt.split("---\n")[1])
        self.assertEqual(fm["doc_id"], "PLC_1/hw")
        self.assertEqual(fm["doc_type"], "hardware")
        self.assertEqual(fm["io_devices"], ["ET200SP_1", "Machine1_Drive"])
        self.assertEqual(fm["peer_devices"], ["HMI_1"])
        self.assertEqual(len(fm["source_sha256"]), 64)
        for needle in ("10.20.30.10", "plc-1", "10.20.30.31", "machine1-drive",
                       "6ES7 518-4AP00-0AB0", "hmi-1 (auto)"):
            self.assertIn(needle, txt)
        self.assertNotIn("10.20.40.10", txt)        # PLC_2 belongs on its own page
        self.assertIn("10.20.40.10", rtext(os.path.join(out, "cpus/PLC_2/hw.md")))
        m = load(os.path.join(out, "manifest.json"))
        self.assertEqual(m["hardware_unassigned_devices"], ["Spare_ET200SP"])
        self.assertIn("cpus/PLC_1/hw.md", rtext(os.path.join(out, "index.md")))

    def test_hw_optional_and_in_revision(self):
        a, b = os.path.join(self.tmp, "a"), os.path.join(self.tmp, "b")
        run(SAMPLE_IN, a, "--no-hardware")
        self.assertFalse(os.path.exists(os.path.join(a, "cpus/PLC_1/hw.md")))
        run(SAMPLE_IN, b)
        self.assertNotEqual(load(os.path.join(a, "manifest.json"))["revision_id"],
                            load(os.path.join(b, "manifest.json"))["revision_id"])
        src = os.path.join(self.tmp, "in")
        shutil.copytree(SAMPLE_IN, src)
        os.remove(os.path.join(src, "hardware.json"))
        c = os.path.join(self.tmp, "c")
        run(src, c)
        self.assertFalse(os.path.exists(os.path.join(c, "cpus/PLC_1/hw.md")))
        wtext(os.path.join(src, "hw_bad.json"), "{not json")
        d = os.path.join(self.tmp, "d")
        run(src, d, "--hardware", os.path.join(src, "hw_bad.json"))
        self.assertTrue(any("hardware.json" in w for w in load(os.path.join(d, "manifest.json"))["warnings"]))

    def test_export_info_propagates(self):
        out = os.path.join(self.tmp, "o")
        run(SAMPLE_IN, out)
        txt = rtext(os.path.join(out, "cpus/PLC_1/blocks/FB_Machine1_Seq.md"))
        fm = tia2md.mini_yaml_load(txt.split("---\n")[1])
        self.assertEqual(fm["project_last_modified"], "2026-10-09T18:55:02Z")
        self.assertEqual(fm["project_export_time"], "2026-10-09T19:42:10Z")
        self.assertEqual(fm["cpu_model"], "6ES7 518-4AP00-0AB0")
        m = load(os.path.join(out, "manifest.json"))
        self.assertEqual(m["export_info"]["tia_version"], "V19")
        self.assertTrue(m["export_info"]["project_path"].endswith(".ap19"))

    def test_samples_output_is_current(self):
        """samples/output must equal a fresh run (guards against stale committed samples)."""
        out = os.path.join(self.tmp, "o")
        run(SAMPLE_IN, out)
        fresh = load(os.path.join(out, "manifest.json"))
        committed = load(os.path.join(ROOT, "samples", "output", "manifest.json"))
        self.assertEqual(fresh["revision_id"], committed["revision_id"])
        self.assertEqual({d["doc_id"]: d["doc_sha256"] for d in fresh["docs"]},
                         {d["doc_id"]: d["doc_sha256"] for d in committed["docs"]})

    # ------------------------------------------------------------ STL (observed TIA Portal V19 Openness XML shape)
    STL_NS = "http://www.siemens.com/automation/Openness/SW/NetworkSource/StatementList/v4"

    def _stl(self, body):
        import xml.etree.ElementTree as ET
        return tia2md.parse_statement_list(ET.fromstring('<StatementList xmlns="%s">%s</StatementList>' % (self.STL_NS, body)))

    def test_stl_basic_statements_and_refs(self):
        g = lambda n: '<Access Scope="GlobalVariable"><Symbol><Component Name="%s" /></Symbol></Access>' % n
        body, refs, w = self._stl(
            '<StlStatement><StlToken Text="A" />%s</StlStatement>'
            '<StlStatement><StlToken Text="EMPTY_LINE" /></StlStatement>'
            '<StlStatement><LabelDeclaration><Label Name="M1" /></LabelDeclaration><StlToken Text="=" />%s'
            '<Comment><MultiLanguageText Lang="en-US">out</MultiLanguageText></Comment></StlStatement>'
            '<StlStatement><StlToken Text="JC" /><Label Name="M1" /></StlStatement>'
            '<StlStatement><StlToken Text="L" /><Access Scope="LiteralConstant"><Constant><ConstantValue>5</ConstantValue></Constant></Access></StlStatement>'
            '<StlStatement><StlToken Text="T" /><Access Scope="LocalVariable"><Symbol><Component Name="x" /></Symbol></Access></StlStatement>'
            % (g("Demo_In"), g("Demo_Out")))
        self.assertEqual(body.split("\n"), ['A "Demo_In"', '', 'M1: = "Demo_Out"   // out', 'JC M1', 'L 5', 'T #x'])
        self.assertEqual([(r.path, r.rw) for r in refs], [("Demo_In", "R"), ("Demo_Out", "W"), ("x", "W")])
        self.assertEqual(w, [])

    def test_stl_call_with_parameters(self):
        body, refs, w = self._stl(
            '<StlStatement><StlToken Text="CALL" /><CallInfo Name="FB_Demo" BlockType="FB">'
            '<Instance Scope="GlobalVariable"><Component Name="FB_Demo_DB" /></Instance>'
            '<Parameter Name="IN" Section="Input"><Access Scope="GlobalVariable"><Symbol><Component Name="A1" /></Symbol></Access></Parameter>'
            '<Parameter Name="Q" Section="Output"><Access Scope="GlobalVariable"><Symbol><Component Name="B1" /></Symbol></Access></Parameter>'
            '</CallInfo></StlStatement>')
        self.assertEqual(body.split("\n"), ['CALL "FB_Demo", "FB_Demo_DB"', '   IN := "A1"', '   Q := "B1"'])
        self.assertEqual([(r.path, r.rw) for r in refs], [("A1", "R"), ("B1", "W")])

    def test_stl_tolerant_unknowns(self):
        body, refs, w = self._stl('<StlStatement><Weird /></StlStatement><Odd /><StlStatement />'
                                  '<StlStatement><StlToken Text="ZZZ" /></StlStatement>')
        self.assertIn("/* undecoded: Weird */", body)
        self.assertIn("/* undecoded: Odd */", body)
        self.assertIn("/* undecoded: (empty StlStatement) */", body)
        self.assertIn("ZZZ", body)
        self.assertEqual(len(w), 4)

    def test_stl_real_v19_shape(self):
        """Mirrors the observed TIA Portal V19 Openness XML element tree (names invented)."""
        ia = '<IntegerAttribute Name="X" Informative="true">0</IntegerAttribute>'
        loc = ('<Access Scope="LocalVariable">%s<Symbol><Component Name="a" /><Component Name="b" />'
               '<Component Name="c" /></Symbol></Access>' % ia)
        body, refs, w = self._stl(
            '<StlStatement UId="1"><StlToken Text="A">%s</StlToken>%s</StlStatement>'
            '<StlStatement UId="2"><LineComment Inserted="true">%s<Text>why</Text></LineComment>'
            '<StlToken Text="NOT" /></StlStatement>'
            '<StlStatement UId="3"><StlToken Text="CALL">%s</StlToken><Access Scope="Call">'
            '<CallInfo Name="FB_Demo" BlockType="FB" Instance="FB_Demo_DB">%s'
            '<DateAttribute Name="D" Informative="true">2026-01-01T00:00:00</DateAttribute>'
            '<Token Text="," /><LineComment Inserted="true"><Text>call it</Text></LineComment>'
            '<Parameter Name="IN" Section="Input" Type="Bool"><StringAttribute Name="S" Informative="true">x</StringAttribute>%s</Parameter>'
            '<Parameter Name="Q" Section="Output" Type="Bool">%s</Parameter></CallInfo></Access></StlStatement>'
            '<StlStatement UId="4"><StlToken Text="CALL" /><Access Scope="Call"><CallInfo Name="FC_Plain" BlockType="FC">'
            '<Token Text="EXTRA" /></CallInfo></Access></StlStatement>'
            '<StlStatement UId="5"><StlToken Text="EMPTY_LINE" /></StlStatement>'
            % (ia, loc, ia, ia, ia, loc, loc.replace('"c"', '"d"')))
        self.assertEqual(body.split("\n"), [
            "A #a.b.c", "NOT   // why",
            'CALL "FB_Demo", "FB_Demo_DB"   // call it', "   IN := #a.b.c", "   Q := #a.b.d",
            'CALL "FC_Plain" EXTRA'])
        self.assertEqual(w, [])
        self.assertEqual([(r.path, r.rw) for r in refs], [("a.b.c", "R"), ("a.b.c", "R"), ("a.b.d", "W")])

    def test_stl_internal_token_names(self):
        toks = sorted(tia2md.STL_REAL_TOKENS - {"CALL"})
        body, refs, w = self._stl("".join('<StlStatement><StlToken Text="%s" /></StlStatement>' % t for t in toks))
        self.assertEqual(w, [], "tokens observed in TIA Portal V19 Openness XML must not warn")
        lines = body.split("\n")
        for raw, disp in (("MUL_R", "*R"), ("GT_I", ">I"), ("BRACKET", ")"), ("A_BRACK", "A("),
                          ("O_BRACK", "O("), ("NOP_0", "NOP 0"), ("ABS_R", "ABS"), ("ADD_I", "+I"),
                          ("CAC", "CAC"), ("NEG", "NEG"), ("COMMENT", "//"),
                          ("Assign", "="), ("Rise", "FP"), ("Fall", "FN")):
            self.assertIn(disp, lines, raw)
        self.assertNotIn("MUL_R", body)
        body, refs, w = self._stl(
            '<StlStatement><StlToken Text="EMPTY_LINE" /></StlStatement>'
            '<StlStatement><LineComment Inserted="true"><Text>hdr</Text></LineComment><StlToken Text="COMMENT" /></StlStatement>'
            '<StlStatement><StlToken Text="JL" /><Access Scope="Label"><Label Name="LEND" /></Access></StlStatement>'
            '<StlStatement><StlToken Text="A_BRACK" /></StlStatement><StlStatement><StlToken Text="BRACKET" /></StlStatement>'
            '<StlStatement><StlToken Text="FOO_X" /></StlStatement>')
        self.assertEqual(body.split("\n"), ["", "// hdr", "JL LEND", "A(", ")", "FOO_X"])
        self.assertEqual(len(w), 1)
        m = {}
        import xml.etree.ElementTree as ET
        tia2md.parse_statement_list(ET.fromstring('<StatementList><StlStatement><StlToken Text="MUL_R" /></StlStatement></StatementList>'), m)
        self.assertEqual(m, {"MUL_R": "*R"})

    def test_stl_jump_label_real_form(self):
        ia = '<IntegerAttribute Name="X" Informative="true">0</IntegerAttribute>'
        body, refs, w = self._stl(
            '<StlStatement><StlToken Text="JC">%s</StlToken><Access Scope="Label">%s<Label Name="Demo_L1" /></Access></StlStatement>'
            '<StlStatement><StlToken Text="JU" /><Label Name="Demo_L2" /></StlStatement>'
            '<StlStatement><Label Name="Demo_L1" /><StlToken Text="SET" /></StlStatement>'
            '<StlStatement><LabelDeclaration><Label Name="Demo_L2" /></LabelDeclaration><StlToken Text="CLR" /></StlStatement>'
            % (ia, ia))
        self.assertEqual(body.split("\n"), ["JC Demo_L1", "JU Demo_L2", "Demo_L1: SET", "Demo_L2: CLR"])
        self.assertEqual(refs, [])
        self.assertEqual(w, [])

    def test_stl_symbol_absolute_address(self):
        ia = '<IntegerAttribute Name="X" Informative="true">4</IntegerAttribute>'
        def g(comps, addr):
            return ('<Access Scope="GlobalVariable">%s<Symbol>%s<Address %s Informative="true" /></Symbol></Access>'
                    % (ia, "".join('<Component Name="%s" />' % c for c in comps), addr))
        st = lambda m, a: '<StlStatement><StlToken Text="%s" />%s</StlStatement>' % (m, a)
        body, refs, w = self._stl(
            st("A", g(["Demo_Run"], 'Area="Memory" Type="Bool" BitOffset="6"')) +
            st("L", g(["Demo_Tank", "Level"], 'Area="DB" Type="Real" BlockNumber="90" BitOffset="144"')) +
            st("A", g(["Demo_Tank", "Flag"], 'Area="DB" Type="Bool" BlockNumber="90" BitOffset="14096"')) +
            st("T", g(["Demo_Tank", "Cnt"], 'Area="DB" Type="Int" BlockNumber="90" BitOffset="32"')) +
            st("A", g(["Demo_In"], 'Area="Input" Type="Bool" BitOffset="9"')) +
            st("=", g(["Demo_Out"], 'Area="Output" Type="Bool" BitOffset="16"')) +
            st("L", g(["Demo_MW"], 'Area="Memory" Type="Word" BitOffset="80"')) +
            st("L", g(["Demo_T"], 'Area="DB" Type="Time" BlockNumber="7" BitOffset="64"')) +
            st("A", g(["Demo_X"], 'Area="Weird" Type="Bool" BitOffset="8"')) +
            st("L", g(["Demo_U"], 'Area="DB" Type="UDT_Foo" BlockNumber="3" BitOffset="0"')))
        self.assertEqual(body.split("\n"), [
            'A "Demo_Run" [M 0.6]', 'L "Demo_Tank".Level [DB90.DBD18]', 'A "Demo_Tank".Flag [DB90.DBX1762.0]',
            'T "Demo_Tank".Cnt [DB90.DBW4]', 'A "Demo_In" [I 1.1]', '= "Demo_Out" [Q 2.0]', 'L "Demo_MW" [MW 10]',
            'L "Demo_T" [DB7.DBD8]', 'A "Demo_X" [Area=Weird Type=Bool BitOffset=8]',
            'L "Demo_U" [DB3.DBX0.0]'])
        self.assertEqual(len(refs), 10)   # one ref per operand, Address is not a separate ref
        self.assertEqual(refs[1].path, "Demo_Tank.Level")
        self.assertEqual(refs[3].rw, "W")
        self.assertEqual(len(w), 1)
        self.assertTrue(all("unmapped absolute address" in x for x in w))
        self.assertIn("Area=Weird", w[0])


    def test_stl_s5_timers_math_opn_periphery(self):
        """0.7.0: S5 timer words, Timer/Counter numbers, math family, OPEN_DB, periphery addresses."""
        def g(c, addr):
            return ('<Access Scope="GlobalVariable"><Symbol><Component Name="%s" /><Address %s Informative="true" />'
                    '</Symbol></Access>' % (c, addr))
        ab = lambda addr: '<Access Scope="Address"><Address %s /></Access>' % addr
        st = lambda m, a="": '<StlStatement><StlToken Text="%s" />%s</StlStatement>' % (m, a)
        tm = 'Area="Timer" Type="Timer" BitOffset="326"'
        body, refs, w = self._stl(
            st("A", g("Demo_T1", tm)) + st("OnDelay", g("Demo_T1", tm)) + st("OffDelay", ab('Area="Timer" Type="Timer" BitOffset="1001"')) +
            st("Pulse", g("Demo_T2", 'Area="Timer" Type="Timer" BitOffset="7"')) +
            st("ExtendedPulse", g("Demo_T2", 'Area="Timer" Type="Timer" BitOffset="7"')) +
            st("RetentiveOnDelay", g("Demo_T2", 'Area="Timer" Type="Timer" BitOffset="7"')) +
            st("L", g("Demo_C", 'Area="Counter" Type="Counter" BitOffset="12"')) + st("L", ab('Area="Counter" Type="Counter" BitOffset="13"')) +
            st("L", g("Demo_PIW", 'Area="PeripheryInput" Type="Word" BitOffset="7360"')) +
            st("L", g("Demo_PIB", 'Area="PeripheryInput" Type="Byte" BitOffset="16"')) +
            st("L", g("Demo_PID", 'Area="PeripheryInput" Type="DWord" BitOffset="64"')) +
            st("T", g("Demo_PQW", 'Area="PeripheryOutput" Type="Word" BitOffset="7360"')) +
            st("T", ab('Area="PeripheryOutput" Type="Word" BitOffset="7376"')) +
            st("OPEN_DB", g("DB_X", 'Area="DB" Type="Block_DB" BlockNumber="10"')) + st("OPEN_DB", ab('Area="DB" BlockNumber="11"')) +
            "".join(st(m) for m in ("COS", "SIN", "TAN", "ASIN", "ACOS", "ATAN", "SQR", "SQRT", "EXP", "LN", "ABS")))
        self.assertEqual(body.split("\n"), [
            'A "Demo_T1" [T 326]', 'SD "Demo_T1" [T 326]', 'SF %T1001', 'SP "Demo_T2" [T 7]', 'SE "Demo_T2" [T 7]',
            'SS "Demo_T2" [T 7]', 'L "Demo_C" [C 12]', 'L %C13', 'L "Demo_PIW" [PIW 920]', 'L "Demo_PIB" [PIB 2]',
            'L "Demo_PID" [PID 8]', 'T "Demo_PQW" [PQW 920]', 'T %PQW922', 'OPN "DB_X" [DB 10]', 'OPN %DB11',
            "COS", "SIN", "TAN", "ASIN", "ACOS", "ATAN", "SQR", "SQRT", "EXP", "LN", "ABS"])
        self.assertEqual(w, [])
        rw = [(r.path, r.rw) for r in refs]
        self.assertIn(("Demo_T1", "W"), rw)          # S5 timer start writes the timer
        self.assertIn(("Demo_PQW", "W"), rw)
        self.assertIn(("DB_X", "R"), rw)

    def test_stl_valves_sample_has_no_warnings(self):
        out = os.path.join(self.tmp, "o")
        run(SAMPLE_IN, out)
        txt = rtext(os.path.join(out, "cpus/PLC_2/blocks/FC_Demo_Valves.md"))
        for line in ('SD "Demo_T_Travel" [T 326]', "SF %T1001", 'L "Demo_C_Parts" [C 12]',
                     'L "Demo_Flow_Raw" [PIW 920]', 'T "Demo_Flow_Out" [PQW 920]', "COS\nSIN\nASIN",
                     'OPN "Valve1_DB" [DB 301]', "OPN %DB302"):
            self.assertIn(line, txt)
        man = load(os.path.join(out, "manifest.json"))
        self.assertFalse([x for x in man["warnings"] if "FC_Demo_Valves" in x])

    def test_stl_assign_rise_fall_are_known_tokens(self):
        g = lambda n: '<Access Scope="GlobalVariable"><Symbol><Component Name="%s" /></Symbol></Access>' % n
        body, refs, w = self._stl(
            '<StlStatement><StlToken Text="A" />%s</StlStatement>'
            '<StlStatement><StlToken Text="Assign" />%s</StlStatement>'
            '<StlStatement><StlToken Text="Rise" />%s</StlStatement>'
            '<StlStatement><StlToken Text="Fall" />%s</StlStatement>'
            % (g("Demo_In"), g("Demo_Out"), g("Demo_Rise"), g("Demo_Fall")))
        self.assertEqual(body.split("\n"), [
            'A "Demo_In"', '= "Demo_Out"', 'FP "Demo_Rise"', 'FN "Demo_Fall"'])
        self.assertEqual(w, [])
        self.assertEqual([(r.path, r.rw) for r in refs], [
            ("Demo_In", "R"), ("Demo_Out", "W"), ("Demo_Rise", "RW"), ("Demo_Fall", "RW")])

    def test_stl_call_instruction_renders_params_and_refs(self):
        acc = lambda n, scope="GlobalVariable": (
            '<Access Scope="%s"><Symbol><Component Name="%s" /></Symbol></Access>' % (scope, n))
        body, refs, w = self._stl(
            '<StlStatement><StlToken Text="CALL" /><Access Scope="Call">'
            '<Instruction Name="Demo_Scale" Version="1.1">'
            '<Parameter Name="IN1">%s</Parameter>'
            '<Parameter Name="IN2">%s</Parameter>'
            '<Parameter Name="OUT">%s</Parameter>'
            '<TemplateValue Name="src" Type="Int" />'
            '<TemplateValue Name="dest" Type="Real" />'
            '</Instruction></Access></StlStatement>'
            % (acc("Demo_In1"), acc("local_x", "LocalVariable"), acc("Demo_Out")))
        self.assertEqual(w, [])
        self.assertEqual(body.split("\n"), [
            'CALL "Demo_Scale", version 1.1 [src=Int, dest=Real]',
            '   IN1 := "Demo_In1"',
            '   IN2 := #local_x',
            '   OUT := "Demo_Out"',
        ])
        self.assertEqual([(r.path, r.rw, r.how.split(":")[0]) for r in refs], [
            ("Demo_In1", "R", "call_input"),
            ("local_x", "R", "call_input"),
            ("Demo_Out", "W", "call_output"),
        ])

    def test_stl_address_none_s5time_and_struct(self):
        def g(comps, addr):
            return ('<Access Scope="GlobalVariable"><Symbol>%s'
                    '<Address %s Informative="true" /></Symbol></Access>'
                    % ("".join('<Component Name="%s" />' % c for c in comps), addr))
        st = lambda m, a: '<StlStatement><StlToken Text="%s" />%s</StlStatement>' % (m, a)
        body, refs, w = self._stl(
            st("L", g(["Demo_PV"], 'Area="None" Type="Real" BlockNumber="20" BitOffset="144"')) +
            st("L", g(["Demo_Off"], 'Area="DB" Type="S5Time" BlockNumber="20" BitOffset="32"')) +
            st("L", g(["Demo_Rec", "Head"], 'Area="DB" Type="Struct" BlockNumber="20" BitOffset="80"')) +
            st("L", g(["Demo_Rec", "Alm"], 'Area="None" Type="UDT_DemoAlarm" BlockNumber="20" BitOffset="8"')) +
            st("A", g(["Demo_InUdt"], 'Area="Input" Type="UDT_DemoIn" BitOffset="16"')) +
            st("A", g(["Demo_OutUdt"], 'Area="Output" Type="UDT_DemoOut" BitOffset="16"')) +
            st("A", g(["Demo_Odd"], 'Area="Weird" Type="Bool" BitOffset="8"')))
        self.assertEqual(body.split("\n"), [
            'L "Demo_PV" [DB20.DBD18]',
            'L "Demo_Off" [DB20.DBW4]',
            'L "Demo_Rec".Head [DB20.DBX10.0]',
            'L "Demo_Rec".Alm [DB20.DBX1.0]',
            'A "Demo_InUdt" [I 2.0]',
            'A "Demo_OutUdt" [Q 2.0]',
            'A "Demo_Odd" [Area=Weird Type=Bool BitOffset=8]',
        ])
        self.assertEqual(len(w), 1)
        self.assertIn("Area=Weird", w[0])

    def test_mixed_language_block_and_stl_summary(self):
        out = os.path.join(self.tmp, "o")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            tia2md.main(["convert", "--in", SAMPLE_IN, "--out", out])
        self.assertIn("STL networks decoded: 3, with warnings: 1", buf.getvalue())
        txt = rtext(os.path.join(out, "cpus/PLC_1/blocks/FC_Demo_Pump_Start.md"))
        for lang in ("STL", "LAD", "SCL"):
            self.assertIn("language %s  " % lang, txt)
        self.assertIn("```stl\n// Start latch\nA \"Demo_Pump_Start_PB\"", txt)
        self.assertIn("```scl", txt)
        self.assertIn("UNVERIFIED", txt)
        self.assertIn("/* undecoded: Mystery */", txt)
        self.assertIn("A #Pump.Cmd.Start   // struct path, 3 components", txt)
        self.assertNotIn("IntegerAttribute", txt)
        self.assertIn('L "DB_Demo_Tank".Level [DB90.DBD18]', txt)
        self.assertIn("A(\nL #Speed_Ref\nL 1.5\n*R", txt)
        self.assertIn("`MUL_R` = `*R`", txt)
        self.assertIn("JL LEND\nJU M0\nJU M1\nLEND: JU SKIP2\nM0: CLR", txt)
        self.assertNotIn("LEND\" |", txt)
        m = load(os.path.join(out, "manifest.json"))
        self.assertEqual(m["stl_networks"]["decoded"], 3)
        rows = {r["name"]: r for r in csv.DictReader(io.StringIO(rtext(os.path.join(out, "tags_catalog.csv"))))}
        self.assertIn("FC_Demo_Pump_Start#N1", rows["Demo_Pump_Run"]["written_by_networks"])
        self.assertIn("FC_Demo_Pump_Start#N1", rows["Demo_Pump_Start_PB"]["read_by_networks"])

    def test_catalog_depth_and_full(self):
        out0, out2, outf = os.path.join(self.tmp, "d0"), os.path.join(self.tmp, "d2"), os.path.join(self.tmp, "full")
        run(SAMPLE_IN, out0, "--catalog-depth", "0")
        run(SAMPLE_IN, out2, "--catalog-depth", "2")
        run(SAMPLE_IN, outf, "--catalog-full")
        c0 = load(os.path.join(out0, "tags_catalog.json"))
        c2 = load(os.path.join(out2, "tags_catalog.json"))
        cf = load(os.path.join(outf, "tags_catalog.json"))
        n0 = {t["name"] for t in c0["tags"]}
        n2 = {t["name"] for t in c2["tags"]}
        nf = {t["name"] for t in cf["tags"]}
        self.assertEqual(c0["catalog_mode"], "compact")
        self.assertEqual(c0["catalog_depth"], 0)
        self.assertIn("Machine1_Home_Prox", n0)
        self.assertIn("DB_Machine1", n0)
        self.assertIn("DB_Machine1Recipe", n0)
        self.assertIn("PID_1", n0)
        self.assertNotIn("DB_Machine1.Timeouts", n0)
        self.assertNotIn("DB_Machine1.Seq_Step", n0)
        dbs = {t["name"]: t for t in c0["tags"] if t["kind"] == "db"}
        self.assertEqual(dbs["DB_Machine1"]["member_count"], 8)
        self.assertIn("FC_Machine1_Step#N2", dbs["DB_Machine1"]["read_by_networks"])
        # depth 2: one level of UDT/struct members, not deeper
        self.assertIn("DB_Machine1.Timeouts.Home_Timeout_ms", n2)
        self.assertIn("DB_Machine1Recipe.Active.Limits", n2)
        self.assertNotIn("DB_Machine1Recipe.Active.Limits.Min_Speed_mpm", n2)
        self.assertEqual(c2["catalog_depth"], 2)
        # full matches the frozen 0.4.4 catalog on the original tag set
        # (later samples such as technology objects are checked separately)
        exp = load(os.path.join(HERE, "expected_catalog_full_0.4.4.json"))
        keep = list(exp["tags"][0].keys())
        orig_names = {t["name"] for t in exp["tags"]}
        got_orig = {t["tag_id"]: {k: t.get(k) for k in keep}
                    for t in cf["tags"] if t["name"] in orig_names}
        exp_by = {t["tag_id"]: t for t in exp["tags"]}
        self.assertEqual(got_orig, exp_by)
        self.assertEqual(cf["catalog_mode"], "full")
        self.assertIsNone(cf["catalog_depth"])
        self.assertTrue(orig_names.issubset(nf))
        self.assertIn("PID_1.Setpoint", nf)
        self.assertIn("PID_1.Input", nf)
        self.assertIn("PID_1.Output", nf)
        self.assertIn("PID_1.Disturbance", nf)
        self.assertGreater(len(nf), len(n2))
        self.assertGreater(len(n2), len(n0))

    def test_catalog_array_bounds_not_expanded(self):
        src = os.path.join(self.tmp, "in")
        cpu = os.path.join(src, "ARR_PLC", "Program blocks")
        os.makedirs(cpu)
        # Speeds: Array[0..3] of Int as a single member. Belt[0]/Belt[1]: expanded elements, no parent.
        body = (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            "<Document>\n"
            '  <Engineering version="V19" />\n'
            "  <DocumentInfo><Created>2026-11-20T00:00:00Z</Created></DocumentInfo>\n"
            '  <SW.Blocks.GlobalDB ID="0"><AttributeList>\n'
            '    <Interface><Sections xmlns="http://www.siemens.com/automation/Openness/SW/Interface/v5">\n'
            '      <Section Name="Static">\n'
            '        <Member Name="Speeds" Datatype="Array[0..3] of Int">\n'
            '          <Comment><MultiLanguageText Lang="en-US">line speeds</MultiLanguageText></Comment>\n'
            "        </Member>\n"
            '        <Member Name="Belt[0]" Datatype="Bool">\n'
            '          <Comment><MultiLanguageText Lang="en-US">belt 0</MultiLanguageText></Comment>\n'
            "        </Member>\n"
            '        <Member Name="Belt[1]" Datatype="Bool">\n'
            '          <Comment><MultiLanguageText Lang="en-US">belt 1</MultiLanguageText></Comment>\n'
            "        </Member>\n"
            '        <Member Name="Count" Datatype="Int"/>\n'
            "      </Section>\n"
            "    </Sections></Interface>\n"
            "    <MemoryLayout>Standard</MemoryLayout><Name>DB_Arrays</Name><Number>50</Number>\n"
            "    <ProgrammingLanguage>DB</ProgrammingLanguage>\n"
            "  </AttributeList></SW.Blocks.GlobalDB>\n"
            "</Document>\n"
        )
        wtext(os.path.join(cpu, "DB_Arrays.xml"), body)
        out = os.path.join(self.tmp, "o")
        run(src, out, "--cpu", "ARR_PLC")
        tags = {t["name"]: t for t in load(os.path.join(out, "tags_catalog.json"))["tags"]}
        self.assertIn("DB_Arrays.Speeds", tags)
        self.assertEqual(tags["DB_Arrays.Speeds"]["array_bounds"], "0..3")
        self.assertEqual(tags["DB_Arrays.Speeds"]["member_count"], 4)
        self.assertNotIn("DB_Arrays.Speeds[0]", tags)
        self.assertNotIn("DB_Arrays.Belt[0]", tags)
        self.assertNotIn("DB_Arrays.Belt[1]", tags)
        self.assertIn("DB_Arrays.Belt", tags)
        self.assertEqual(tags["DB_Arrays.Belt"]["array_bounds"], "0..1")
        self.assertEqual(tags["DB_Arrays.Belt"]["member_count"], 2)
        self.assertIn("DB_Arrays.Count", tags)
        # full mode keeps the expanded element rows (old behaviour)
        outf = os.path.join(self.tmp, "f")
        run(src, outf, "--cpu", "ARR_PLC", "--catalog-full")
        fnames = {t["name"] for t in load(os.path.join(outf, "tags_catalog.json"))["tags"]}
        self.assertIn("DB_Arrays.Belt[0]", fnames)
        self.assertIn("DB_Arrays.Belt[1]", fnames)
        self.assertIn("DB_Arrays.Speeds", fnames)
        self.assertNotIn("DB_Arrays.Belt", fnames)  # no synthetic parent in full mode

    def test_catalog_max_rows_truncates(self):
        out = os.path.join(self.tmp, "o")
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            rc = tia2md.main(["convert", "--in", SAMPLE_IN, "--out", out, "--catalog-max-rows", "5"])
        self.assertEqual(rc, 0)
        cat = load(os.path.join(out, "tags_catalog.json"))
        man = load(os.path.join(out, "manifest.json"))
        self.assertEqual(cat["count"], 5)
        self.assertTrue(cat["truncated"])
        self.assertTrue(man["truncated"])
        self.assertEqual(man["catalog_rows"], 5)
        self.assertEqual(man["tag_count"], 5)
        rows = list(csv.DictReader(io.StringIO(rtext(os.path.join(out, "tags_catalog.csv")))))
        self.assertEqual(len(rows), 5)
        self.assertIn("tag catalog truncated at 5 rows", err.getvalue())
        # a low cap must not change block Markdown (only the catalog is truncated)
        out2 = os.path.join(self.tmp, "o2")
        run(SAMPLE_IN, out2)
        a = rtext(os.path.join(out, "cpus/PLC_1/blocks/DB_Machine1.md"))
        b = rtext(os.path.join(out2, "cpus/PLC_1/blocks/DB_Machine1.md"))
        self.assertEqual(a, b)

    def test_progress_flag(self):
        out = os.path.join(self.tmp, "o")
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            rc = tia2md.main(["convert", "--in", SAMPLE_IN, "--out", out, "--progress"])
        self.assertEqual(rc, 0)
        lines = [ln for ln in err.getvalue().splitlines() if ln.startswith("PROGRESS ")]
        self.assertGreater(len(lines), 0)
        first = lines[0].split(None, 3)
        self.assertEqual(first[0], "PROGRESS")
        self.assertEqual(int(first[1]), 1)
        total = int(first[2])
        self.assertEqual(len(lines), total)
        self.assertEqual(int(lines[-1].split()[1]), total)
        # default convert must not emit PROGRESS
        err2 = io.StringIO()
        out2 = os.path.join(self.tmp, "o2")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err2):
            rc2 = tia2md.main(["convert", "--in", SAMPLE_IN, "--out", out2])
        self.assertEqual(rc2, 0)
        self.assertNotIn("PROGRESS ", err2.getvalue())

    def _synthetic_catalog(self, n_leaf, n_db=4, n_cpu=2, with_access=True):
        """Invented catalog only: PLC_A/PLC_B, DB_00.. and Member/Slot/Item names."""
        cat = tia2md.Catalog()
        docs = []
        for ci in range(n_cpu):
            cpu = "PLC_%s" % chr(ord("A") + ci)
            tt = tia2md.SourceDoc()
            tt.cpu, tt.kind, tt.name = cpu, "tag_table", "Tags_%s" % cpu
            tt.doc_id, tt.source_rel, tt.source_sha = cpu + "/tagtable/tags", cpu + "/tags.xml", "a" * 64
            docs.append(tt)
            g = cat.add(cpu, "global_tag", "Flag_%s" % cpu, tt.name, "%M0.0", "Bool", "", None, tt)
            if with_access:
                g["readers"].add("FC_Init#N1")
            for di in range(n_db):
                d = tia2md.SourceDoc()
                d.cpu, d.kind, d.block_type = cpu, "block", "DB"
                d.name, d.number, d.memory_layout = "DB_%02d" % di, 100 + di, "Optimized"
                d.doc_id, d.source_rel, d.source_sha = "%s/block/%s" % (cpu, d.name), "%s/%s.xml" % (cpu, d.name), "b" * 64
                docs.append(d)
                # Array-typed parent (bounds, not expanded)
                e = cat.add(cpu, "db_member", "%s.Speeds" % d.name, d.name,
                            '"%s".Speeds (optimized, symbolic only)' % d.name,
                            "Array[0..3] of Int", "", None, d)
                # Expanded array elements with no parent row (Belt[0], Belt[1] plus a field)
                for idx in (0, 1):
                    e = cat.add(cpu, "db_member", "%s.Belt[%d]" % (d.name, idx), d.name,
                                '"%s".Belt[%d] (optimized, symbolic only)' % (d.name, idx),
                                "Bool", "", None, d)
                    if with_access and idx == 1:
                        e["writers"].add("FB_Seq#N2")
                        e["access_methods"].add("coil")
                    e = cat.add(cpu, "db_member", "%s.Belt[%d].Status" % (d.name, idx), d.name,
                                '"%s".Belt[%d].Status (optimized, symbolic only)' % (d.name, idx),
                                "Int", "", None, d)
                    if with_access and idx == 0:
                        e["readers"].add("FB_Seq#N3")
                        e["access_methods"].add("contact")
                # Nested struct members: Group.Item_k.Value and a mid-level Group.Count
                e = cat.add(cpu, "db_member", "%s.Group" % d.name, d.name,
                            '"%s".Group (optimized, symbolic only)' % d.name,
                            "Struct", "", None, d)
                e = cat.add(cpu, "db_member", "%s.Group.Count" % d.name, d.name,
                            '"%s".Group.Count (optimized, symbolic only)' % d.name,
                            "Int", "", None, d)
                for k in range(n_leaf):
                    e = cat.add(cpu, "db_member", "%s.Group.Item_%04d" % (d.name, k), d.name,
                                '"%s".Group.Item_%04d (optimized, symbolic only)' % (d.name, k),
                                "Struct", "", None, d)
                    e = cat.add(cpu, "db_member", "%s.Group.Item_%04d.Value" % (d.name, k), d.name,
                                '"%s".Group.Item_%04d.Value (optimized, symbolic only)' % (d.name, k),
                                "Int", "", None, d)
                    if with_access and k == 0:
                        e["readers"].add("FC_Step#N1")
                        e["writers"].add("FC_Step#N2")
                        e["access_methods"].add("scl")
        return cat, docs

    def _legacy_select_catalog_entries(self, cat, docs, mode, depth, max_rows, warnings):
        """Copy of the pre-fix O(N^2) selection logic, for output comparison only."""
        globals_ = [tia2md.copy_entry(e) for e in cat.entries.values()
                    if e["kind"] in ("global_tag", "global_constant")]
        if mode == "full":
            members = [tia2md.copy_entry(e) for e in cat.entries.values() if e["kind"] == "db_member"]
            candidates = globals_ + members
            for row in candidates:
                tia2md.annotate_structure(row, cat)
        elif depth == 0:
            dbs = [tia2md.make_db_row(d, cat) for d in docs if d.kind == "block" and d.block_type == "DB"]
            candidates = globals_ + dbs
            for row in candidates:
                if row["kind"] != "db":
                    tia2md.annotate_structure(row, cat)
        else:
            members = []
            for e in cat.entries.values():
                if e["kind"] != "db_member":
                    continue
                if tia2md.is_array_element(e["name"], e.get("container")):
                    continue
                if tia2md.member_depth(e["name"], e.get("container")) <= depth:
                    members.append(tia2md.copy_entry(e))
            members.extend(tia2md.synthesize_array_parents(cat, members, depth))
            candidates = globals_ + members
            for row in candidates:
                tia2md.annotate_structure(row, cat)
        candidates.sort(key=lambda x: (x["cpu"], x["kind"], x["name"]))
        truncated = False
        if max_rows is not None and max_rows >= 0 and len(candidates) > max_rows:
            truncated = True
            warnings.append("tag catalog truncated at %d rows (--catalog-max-rows); remaining members omitted"
                            % max_rows)
            candidates = candidates[:max_rows]
        written_keys = {(e["cpu"], e["name"]) for e in candidates}
        if mode != "full":
            for row in candidates:
                prefix = row["name"] + "."
                for e in cat.entries.values():
                    if e["cpu"] != row["cpu"]:
                        continue
                    if e["name"].startswith(prefix) and (e["cpu"], e["name"]) not in written_keys:
                        row["readers"] |= e["readers"]
                        row["writers"] |= e["writers"]
                        row["access_methods"] |= e["access_methods"]
        return candidates, truncated

    def _row_key(self, row):
        return (
            row["tag_id"], row["cpu"], row["kind"], row["name"], row["container"],
            row["address"], row["datatype"], row["comment"], row["start_value"],
            row["defined_in_doc"], row["source_path"], row["source_sha256"],
            tuple(sorted(row["readers"])), tuple(sorted(row["writers"])),
            tuple(sorted(row["access_methods"])), row.get("note"),
            row.get("member_count"), row.get("array_bounds"), bool(row.get("_synth")),
        )

    def test_catalog_select_matches_legacy_on_synthetic(self):
        cat, docs = self._synthetic_catalog(n_leaf=8)
        cases = (
            ("full", None, None),
            ("compact", 0, None),
            ("compact", 1, None),
            ("compact", 2, None),
            ("compact", 1, 12),
        )
        for mode, depth, max_rows in cases:
            w_new, w_old = [], []
            got, t_new = tia2md.select_catalog_entries(cat, docs, mode, depth, max_rows, w_new)
            exp, t_old = self._legacy_select_catalog_entries(cat, docs, mode, depth, max_rows, w_old)
            self.assertEqual(t_new, t_old, (mode, depth, max_rows))
            self.assertEqual(w_new, w_old, (mode, depth, max_rows))
            self.assertEqual(len(got), len(exp), (mode, depth, max_rows))
            self.assertEqual([self._row_key(r) for r in got], [self._row_key(r) for r in exp],
                             (mode, depth, max_rows))

    def test_catalog_select_is_near_linear_on_large_synthetic(self):
        # Size that made the old O(candidates * entries) loops take many minutes
        # on a full project. Invented names only; must finish in well under a second
        # on a typical machine, with a loose cap for slow CI boxes.
        cat, docs = self._synthetic_catalog(n_leaf=400, n_db=8, n_cpu=2, with_access=True)
        self.assertGreater(len(cat.entries), 12000)
        t0 = time.perf_counter()
        rows, truncated = tia2md.select_catalog_entries(
            cat, docs, "compact", 1, tia2md.DEFAULT_CATALOG_MAX_ROWS, [])
        elapsed = time.perf_counter() - t0
        self.assertFalse(truncated)
        self.assertGreater(len(rows), 10)
        self.assertLess(elapsed, 2.0, "select_catalog_entries took %.3fs on %d entries"
                        % (elapsed, len(cat.entries)))
        # depth 0 and full should also stay well under the cap
        t0 = time.perf_counter()
        r0, _ = tia2md.select_catalog_entries(cat, docs, "compact", 0, tia2md.DEFAULT_CATALOG_MAX_ROWS, [])
        e0 = time.perf_counter() - t0
        t0 = time.perf_counter()
        rf, _ = tia2md.select_catalog_entries(cat, docs, "full", None, tia2md.DEFAULT_CATALOG_MAX_ROWS, [])
        ef = time.perf_counter() - t0
        self.assertGreater(len(r0), 0)
        self.assertEqual(len(rf), len(cat.entries))
        self.assertLess(e0, 2.0, "depth 0 took %.3fs" % e0)
        self.assertLess(ef, 2.0, "full took %.3fs" % ef)


    # -------------------------------------------------- unresolved xref reasons

    def _xref_db(self, cpu, name, members, number=1):
        d = tia2md.SourceDoc()
        d.cpu, d.kind, d.block_type = cpu, "block", "DB"
        d.db_kind = "InstanceDB"
        d.name, d.number, d.memory_layout = name, number, "Optimized"
        d.doc_id = "%s/block/%s" % (cpu, name)
        d.source_rel, d.source_sha = "%s/%s.xml" % (cpu, name), "c" * 64
        d.interface = [("Static", m, dt, "", None) for m, dt in members]
        return d

    def _xref_fc(self, cpu, name, paths):
        d = tia2md.SourceDoc()
        d.cpu, d.kind, d.block_type = cpu, "block", "FC"
        d.name, d.number, d.language = name, 1, "SCL"
        d.doc_id = "%s/block/%s" % (cpu, name)
        d.source_rel, d.source_sha = "%s/%s.xml" % (cpu, name), "d" * 64
        net = tia2md.Network()
        net.number = 1
        net.refs = [tia2md.Ref("GlobalVariable", path, "R", "scl") for path in paths]
        d.networks = [net]
        return d

    def test_bare_db_name_resolves_in_catalog(self):
        """A reference to an exported Instance DB itself should resolve."""
        db = self._xref_db("PLC_A", "DB_Inst", [("Status", "Bool"), ("Count", "Int")])
        fc = self._xref_fc("PLC_A", "FC_Use", ["DB_Inst", "DB_Inst.Status"])
        cat = tia2md.build_catalog([db, fc])
        e = cat.lookup("PLC_A", "DB_Inst")
        self.assertIsNotNone(e)
        self.assertEqual(e["kind"], "db")
        self.assertEqual(e["name"], "DB_Inst")
        unresolved = tia2md.cross_reference([db, fc], cat)
        self.assertNotIn(("PLC_A", "DB_Inst"), unresolved)
        self.assertNotIn(("PLC_A", "DB_Inst.Status"), unresolved)
        self.assertIn("FC_Use#N1", e["readers"])
        # Written compact/full catalogs still omit the container row (depth-0
        # already synthesizes one via make_db_row; other modes list members).
        rows_d1, _ = tia2md.select_catalog_entries(cat, [db, fc], "compact", 1,
                                                   tia2md.DEFAULT_CATALOG_MAX_ROWS, [])
        self.assertNotIn("db", {r["kind"] for r in rows_d1})
        rows_full, _ = tia2md.select_catalog_entries(cat, [db, fc], "full", None,
                                                     tia2md.DEFAULT_CATALOG_MAX_ROWS, [])
        self.assertNotIn("db", {r["kind"] for r in rows_full})
        rows0, _ = tia2md.select_catalog_entries(cat, [db, fc], "compact", 0,
                                                 tia2md.DEFAULT_CATALOG_MAX_ROWS, [])
        db_rows = [r for r in rows0 if r["kind"] == "db" and r["name"] == "DB_Inst"]
        self.assertEqual(len(db_rows), 1)
        self.assertIn("FC_Use#N1", db_rows[0]["readers"])

    def test_unresolved_reason_codes(self):
        db = self._xref_db("PLC_A", "DB_Inst", [("Status", "Bool")])
        fc = self._xref_fc("PLC_A", "FC_Use", [
            "DB_Inst.MissingMember",
            "Missing_DB.Foo",
            "GhostTag",
        ])
        cat = tia2md.build_catalog([db, fc])
        unresolved = tia2md.cross_reference([db, fc], cat)
        self.assertEqual(set(unresolved), {
            ("PLC_A", "DB_Inst.MissingMember"),
            ("PLC_A", "Missing_DB.Foo"),
            ("PLC_A", "GhostTag"),
        })
        self.assertEqual(tia2md.unresolved_reason("PLC_A", "DB_Inst.MissingMember", cat, {}),
                         "member_not_in_export")
        self.assertEqual(tia2md.unresolved_reason("PLC_A", "Missing_DB.Foo", cat, {}),
                         "container_not_in_export")
        self.assertEqual(tia2md.unresolved_reason("PLC_A", "GhostTag", cat, {}),
                         "not_in_export")
        skip = {("PLC_A", "Protected_DB"): "know_how_protected",
                (None, "Protected_DB"): "know_how_protected"}
        self.assertEqual(tia2md.unresolved_reason("PLC_A", "Protected_DB.Bar", cat, skip),
                         "know_how_protected")

    def test_export_log_skip_reasons_and_manifest(self):
        """Invented export + export_log.json: reasons land in the manifest."""
        src = os.path.join(self.tmp, "in")
        blocks = os.path.join(src, "PLC_X", "Program blocks")
        os.makedirs(blocks)
        db = (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            "<Document>\n"
            '  <Engineering version="V19" />\n'
            "  <DocumentInfo><Created>2026-11-24T00:00:00Z</Created></DocumentInfo>\n"
            '  <SW.Blocks.InstanceDB ID="0"><AttributeList>\n'
            '    <Interface><Sections xmlns="http://www.siemens.com/automation/Openness/SW/Interface/v5">\n'
            '      <Section Name="Static">\n'
            '        <Member Name="Status" Datatype="Bool"/>\n'
            "      </Section>\n"
            "    </Sections></Interface>\n"
            "    <Name>DB_Inst</Name><Number>10</Number>\n"
            "    <ProgrammingLanguage>DB</ProgrammingLanguage>\n"
            "  </AttributeList></SW.Blocks.InstanceDB>\n"
            "</Document>\n"
        )
        fc = (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            "<Document>\n"
            '  <Engineering version="V19" />\n'
            "  <DocumentInfo><Created>2026-11-24T00:00:00Z</Created></DocumentInfo>\n"
            '  <SW.Blocks.FC ID="0"><AttributeList>\n'
            '    <Interface><Sections xmlns="http://www.siemens.com/automation/Openness/SW/Interface/v5">\n'
            '      <Section Name="Input"/>\n'
            "    </Sections></Interface>\n"
            "    <Name>FC_Use</Name><Number>1</Number>\n"
            "    <ProgrammingLanguage>SCL</ProgrammingLanguage>\n"
            "  </AttributeList>\n"
            "  <ObjectList>\n"
            '    <SW.Blocks.CompileUnit ID="1" CompositionName="CompileUnits">\n'
            "      <AttributeList>\n"
            "        <NetworkSource>\n"
            '          <StructuredText xmlns="http://www.siemens.com/automation/Openness/SW/NetworkSource/StructuredText/v3">\n'
            '            <Access Scope="GlobalVariable" UId="1">'
            '<Symbol><Component Name="DB_Inst" /></Symbol></Access>\n'
            '            <Access Scope="GlobalVariable" UId="2">'
            '<Symbol><Component Name="DB_Inst" /><Component Name="Status" /></Symbol></Access>\n'
            '            <Access Scope="GlobalVariable" UId="3">'
            '<Symbol><Component Name="DB_Inst" /><Component Name="MissingMember" /></Symbol></Access>\n'
            '            <Access Scope="GlobalVariable" UId="4">'
            '<Symbol><Component Name="Missing_DB" /><Component Name="Foo" /></Symbol></Access>\n'
            '            <Access Scope="GlobalVariable" UId="5">'
            '<Symbol><Component Name="Protected_DB" /><Component Name="Bar" /></Symbol></Access>\n'
            "          </StructuredText>\n"
            "        </NetworkSource>\n"
            "        <ProgrammingLanguage>SCL</ProgrammingLanguage>\n"
            "      </AttributeList>\n"
            "    </SW.Blocks.CompileUnit>\n"
            "  </ObjectList>\n"
            "  </SW.Blocks.FC>\n"
            "</Document>\n"
        )
        wtext(os.path.join(blocks, "DB_Inst.xml"), db)
        wtext(os.path.join(blocks, "FC_Use.xml"), fc)
        log = {
            "ok": 2, "skipped": 1, "errors": 0, "warnings": 0,
            "entries": [
                {"cpu": "PLC_X", "item": "Protected_DB", "kind": "InstanceDB",
                 "message": "Know-how protected", "path": "PLC_X/Protected_DB",
                 "status": "skipped", "time_utc": "2026-11-24T00:00:00Z"},
            ],
        }
        wtext(os.path.join(src, "export_log.json"), json.dumps(log))
        out = os.path.join(self.tmp, "o")
        self.assertEqual(run(src, out, "--cpu", "PLC_X"), 0)
        man = load(os.path.join(out, "manifest.json"))
        by_sym = {u["symbol"]: u for u in man["unresolved_references"]}
        self.assertNotIn("DB_Inst", by_sym)
        self.assertNotIn("DB_Inst.Status", by_sym)
        self.assertEqual(by_sym["DB_Inst.MissingMember"]["reason"], "member_not_in_export")
        self.assertEqual(by_sym["Missing_DB.Foo"]["reason"], "container_not_in_export")
        self.assertEqual(by_sym["Protected_DB.Bar"]["reason"], "know_how_protected")
        self.assertEqual(set(by_sym), {
            "DB_Inst.MissingMember", "Missing_DB.Foo", "Protected_DB.Bar",
        })
        # load_export_skip_reasons itself, including a non-know-how skip
        other = os.path.join(self.tmp, "log2")
        os.makedirs(other)
        wtext(os.path.join(other, "export_log.json"), json.dumps({
            "entries": [
                {"cpu": "PLC_X", "item": "Other_DB", "message": "Access denied",
                 "status": "skipped"},
            ],
        }))
        reasons = tia2md.load_export_skip_reasons(other)
        self.assertEqual(reasons[("PLC_X", "Other_DB")], "export_skipped")
        self.assertEqual(reasons[(None, "Other_DB")], "export_skipped")
        self.assertEqual(tia2md.load_export_skip_reasons(self.tmp), {})

    def test_technology_object_sample(self):
        """Invented PID_1 technology-object XML is catalogued, linked, and rendered."""
        out = os.path.join(self.tmp, "o")
        run(SAMPLE_IN, out)
        page = os.path.join(out, "cpus", "PLC_1", "technology_objects", "PID_1.md")
        self.assertTrue(os.path.isfile(page))
        txt = rtext(page)
        self.assertIn('Technology object 4250 "PID_1"', txt)
        self.assertIn("**Technology object type:** PID_Compact", txt)
        self.assertIn("**Technology object version:** 3.1", txt)
        self.assertIn("Setpoint", txt)
        self.assertIn('db_kind: "TechnologicalInstanceDB"', txt)
        self.assertIn('to_type: "PID_Compact"', txt)
        pid_page = os.path.join(out, "cpus", "PLC_1", "blocks", "FC_Demo_PID.md")
        body = rtext(pid_page)
        self.assertIn("PID_1.Setpoint", body)
        self.assertIn("PID setpoint (SAMPLE)", body)
        # writer is recorded on the TO page; the symbol is not unresolved
        self.assertIn("FC_Demo_PID#N1", txt)
        man = load(os.path.join(out, "manifest.json"))
        unresolved = [u["symbol"] for u in man["unresolved_references"]]
        self.assertNotIn("PID_1.Setpoint", unresolved)
        self.assertNotIn("PID_1", unresolved)
        idx = rtext(os.path.join(out, "index.md"))
        self.assertIn("TO 4250 PID_1", idx)

    def test_technology_object_alternate_root_tags(self):
        """Typo and alternate SimaticML root tags still parse as a TO instance DB."""
        src = os.path.join(self.tmp, "in")
        cpu = os.path.join(src, "TO_PLC", "technology_objects")
        os.makedirs(cpu)
        variants = (
            "SW.TechnologicalObject.TechnologicalInstanceDB",
            "SW.TechnologicalObjects.TechnologicalInstandDB",
            "SW.Blocks.TechnologicalInstanceDB",
        )
        members = (
            '      <Section Name="Static">\n'
            '        <Member Name="Setpoint" Datatype="Real"/>\n'
            "      </Section>\n"
        )
        members = "".join(members)
        for i, tag in enumerate(variants, 1):
            name = "PID_Alt_%d" % i
            xml = (
                '<?xml version="1.0" encoding="utf-8"?>\n'
                "<Document>\n"
                '  <Engineering version="V19" />\n'
                "  <DocumentInfo><Created>2026-11-24T00:00:00Z</Created></DocumentInfo>\n"
                '  <%s ID="0"><AttributeList>\n'
                '    <Interface><Sections xmlns="http://www.siemens.com/automation/Openness/SW/Interface/v5">\n'
                "%s"
                "    </Sections></Interface>\n"
                "    <Name>%s</Name><Number>%d</Number>\n"
                "    <OfSystemLibElement>PID_Compact</OfSystemLibElement>\n"
                "    <OfSystemLibVersion>3.1</OfSystemLibVersion>\n"
                "  </AttributeList></%s>\n"
                "</Document>\n"
            ) % (tag, members, name, 5000 + i, tag)
            with open(os.path.join(cpu, name + ".xml"), "w") as f:
                f.write(xml)
        out = os.path.join(self.tmp, "o")
        run(src, out)
        cat = load(os.path.join(out, "tags_catalog.json"))
        names = {t["name"] for t in cat["tags"]}
        for i in range(1, 4):
            self.assertIn("PID_Alt_%d.Setpoint" % i, names)
            page = os.path.join(out, "cpus", "TO_PLC", "technology_objects",
                                "PID_Alt_%d.md" % i)
            self.assertTrue(os.path.isfile(page), page)
            txt = rtext(page)
            self.assertIn('db_kind: "TechnologicalInstanceDB"', txt)
            self.assertIn("PID_Compact", txt)

if __name__ == "__main__":
    unittest.main()
