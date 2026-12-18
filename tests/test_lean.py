"""tia2md --lean: compact Markdown with the same files and doc_ids (synthetic samples only)."""
import contextlib, io, json, os, re, shutil, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import tia2md  # noqa: E402

SAMPLE_IN = os.path.join(ROOT, "samples", "input")


def run(inp, out, *extra):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
        code = tia2md.main(["convert", "--in", inp, "--out", out] + list(extra))
    return code, buf.getvalue()


def rtext(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def md_files(root):
    out = []
    for dp, _, fs in os.walk(root):
        for f in fs:
            if f.endswith(".md"):
                out.append(os.path.relpath(os.path.join(dp, f), root).replace(os.sep, "/"))
    return sorted(out)


def fm_doc_id(text):
    m = re.search(r'^doc_id: "?([^"\n]+)"?$', text.split("---\n")[1], re.M)
    return m.group(1) if m else None


class Lean(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.full = os.path.join(cls.tmp, "full")
        cls.lean = os.path.join(cls.tmp, "lean")
        cls.code_full, cls.out_full = run(SAMPLE_IN, cls.full)
        cls.code_lean, cls.out_lean = run(SAMPLE_IN, cls.lean, "--lean")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_same_files_and_doc_ids(self):
        self.assertEqual((self.code_full, self.code_lean), (0, 0))
        files = md_files(self.full)
        self.assertEqual(files, md_files(self.lean))
        for f in files:
            self.assertEqual(fm_doc_id(rtext(os.path.join(self.full, f))),
                             fm_doc_id(rtext(os.path.join(self.lean, f))), f)
        mf, ml = load(os.path.join(self.full, "manifest.json")), load(os.path.join(self.lean, "manifest.json"))
        self.assertEqual([(d["doc_id"], d["path"]) for d in mf["docs"]],
                         [(d["doc_id"], d["path"]) for d in ml["docs"]])

    def test_manifest_and_summary_line(self):
        mf, ml = load(os.path.join(self.full, "manifest.json")), load(os.path.join(self.lean, "manifest.json"))
        self.assertEqual(mf["markdown_mode"], "full")
        self.assertEqual(ml["markdown_mode"], "lean")
        self.assertEqual(ml["lean_max_rows"], tia2md.LEAN_MAX_ROWS)
        self.assertNotIn("lean_max_rows", mf)
        self.assertLess(ml["markdown_chars"], mf["markdown_chars"] * 0.8)
        self.assertNotEqual(mf["revision_id"], ml["revision_id"])
        self.assertIn("markdown full: %d chars" % mf["markdown_chars"], self.out_full)
        self.assertIn("markdown lean: %d chars" % ml["markdown_chars"], self.out_lean)
        total = sum(len(rtext(os.path.join(self.lean, f))) for f in md_files(self.lean))
        self.assertEqual(total, ml["markdown_chars"])

    def test_block_summary_header(self):
        txt = rtext(os.path.join(self.lean, "cpus/PLC_2/blocks/FB_Demo_Valve.md"))
        self.assertIn('markdown_mode: "lean"', txt)
        for line in ("- **Purpose:** SAMPLE: generic valve with travel-time monitor.",
                     "- **Inputs:** Open_Cmd (Bool), Close_Cmd (Bool)",
                     "- **Outputs:** Is_Open (Bool), Fault (Bool)",
                     "- **Other members:** static 2, temp 1, constant 1",
                     "- **Instructions:** TON",
                     "- **Called by:** FC_Demo_Valves#N1, FC_Demo_Valves#N2",
                     "- **Instances:** Valve1_DB, Valve2_DB"):
            self.assertIn(line, txt)
        seq = rtext(os.path.join(self.lean, "cpus/PLC_1/blocks/FB_Machine1_Seq.md"))
        self.assertIn("- **Calls:** FC_Machine1_Step", seq)
        step = rtext(os.path.join(self.lean, "cpus/PLC_1/blocks/FC_Machine1_Step.md"))
        self.assertIn("- **Called by:** FB_Machine1_Seq#N4", step)

    def test_boilerplate_and_empty_networks_removed_logic_kept(self):
        full = rtext(os.path.join(self.full, "cpus/PLC_2/blocks/FC_Demo_Valves.md"))
        lean = rtext(os.path.join(self.lean, "cpus/PLC_2/blocks/FC_Demo_Valves.md"))
        self.assertIn("Network 6", full)
        self.assertNotIn("Network 6", lean)               # empty network dropped
        self.assertEqual(lean.count("> Cite:"), 1)
        self.assertNotIn("Network comment:", lean)
        self.assertNotIn("provenance_note", lean)
        for line in ('SD "Demo_T_Travel" [T 326]', 'OPN "Valve1_DB" [DB 301]',
                     'Coil[30]: in = Contact NO[26].out; operand = "Valve1_DB".Close_Cmd'):
            self.assertIn(line, full)
            self.assertIn(line, lean)
        self.assertIn("_Token map:_", lean)
        self.assertLess(len(lean), len(full) * 0.6)

    def test_long_tables_are_capped(self):
        src = os.path.join(self.tmp, "big")
        os.makedirs(os.path.join(src, "CPU_X", "PLC tags"))
        tags = "".join(
            '<SW.Tags.PlcTag ID="%d" CompositionName="Tags"><AttributeList><DataTypeName>Bool</DataTypeName>'
            '<LogicalAddress>%%M%d.%d</LogicalAddress><Name>Big_%03d</Name></AttributeList></SW.Tags.PlcTag>'
            % (i + 1, i // 8, i % 8, i) for i in range(tia2md.LEAN_MAX_ROWS + 10))
        with open(os.path.join(src, "CPU_X", "PLC tags", "Big.xml"), "w", encoding="utf-8") as f:
            f.write('<?xml version="1.0" encoding="utf-8"?><Document><Engineering version="V19" />'
                    '<SW.Tags.PlcTagTable ID="0"><AttributeList><Name>Big</Name></AttributeList>'
                    '<ObjectList>%s</ObjectList></SW.Tags.PlcTagTable></Document>' % tags)
        out = os.path.join(self.tmp, "big_out")
        self.assertEqual(run(src, out, "--lean")[0], 0)
        txt = rtext(os.path.join(out, "cpus/CPU_X/tags/Big.md"))
        self.assertIn("Big_%03d" % (tia2md.LEAN_MAX_ROWS - 1), txt)
        self.assertNotIn("Big_%03d" % tia2md.LEAN_MAX_ROWS, txt)
        self.assertIn("_10 more rows omitted (lean mode). Full detail: tia2md.db", txt)
        self.assertIn("- **Tags:** %d" % (tia2md.LEAN_MAX_ROWS + 10), txt)




class LeanPipelineSwitch(unittest.TestCase):
    def test_run_pipeline_has_lean_switch(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "run_pipeline.ps1"), encoding="ascii") as handle:
            text = handle.read()
        self.assertIn("[switch]$Lean", text)
        self.assertIn('if ($Lean) { $t2m += "--lean" }', text)


if __name__ == "__main__":
    unittest.main()
