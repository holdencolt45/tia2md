"""tia2md --sqlite: schema, content and determinism on the synthetic samples only."""
import contextlib, io, json, os, shutil, sqlite3, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import tia2md  # noqa: E402

SAMPLE_IN = os.path.join(ROOT, "samples", "input")
TABLES = ("blocks", "interface", "tags", "xrefs")


def run(inp, out, *extra):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return tia2md.main(["convert", "--in", inp, "--out", out] + list(extra))


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


class SqliteExport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.out = os.path.join(cls.tmp, "o")
        assert run(SAMPLE_IN, cls.out, "--sqlite", "--catalog-full") == 0
        cls.db = os.path.join(cls.out, tia2md.SQLITE_FILENAME)
        cls.con = sqlite3.connect(cls.db)

    @classmethod
    def tearDownClass(cls):
        cls.con.close()
        shutil.rmtree(cls.tmp)

    def q(self, sql, *args):
        return self.con.execute(sql, args).fetchall()

    def meta(self):
        return dict(self.q("SELECT key, value FROM meta"))

    def test_not_written_by_default(self):
        out = os.path.join(self.tmp, "plain")
        self.assertEqual(run(SAMPLE_IN, out), 0)
        self.assertFalse(os.path.exists(os.path.join(out, tia2md.SQLITE_FILENAME)))
        self.assertNotIn("sqlite", load(os.path.join(out, "manifest.json")))

    def test_schema(self):
        names = {r[0] for r in self.q("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertEqual(names, {"meta"} | set(TABLES))
        cols = {t: [r[1] for r in self.q("PRAGMA table_info(%s)" % t)] for t in TABLES}
        for c in ("block_id", "plc", "name", "type", "language", "interface_summary", "folder",
                  "md_path", "content_sha256", "row_hash"):
            self.assertIn(c, cols["blocks"])
        for c in ("tag_id", "plc", "name", "kind", "datatype", "address", "comment", "tag_table",
                  "db_name", "row_hash"):
            self.assertIn(c, cols["tags"])
        for c in ("plc", "source_block", "network", "location", "target", "target_kind", "access",
                  "resolved", "resolved_id", "row_hash"):
            self.assertIn(c, cols["xrefs"])
        idx = {r[0] for r in self.q("SELECT name FROM sqlite_master WHERE type='index'")}
        for i in ("ix_tags_name", "ix_xrefs_target", "ix_xrefs_resolved", "ix_blocks_name"):
            self.assertIn(i, idx)
        self.assertEqual(self.q("PRAGMA user_version")[0][0], tia2md.SQLITE_USER_VERSION)
        m = self.meta()
        self.assertEqual(m["schema"], tia2md.SQLITE_SCHEMA)
        self.assertEqual(m["generator_version"], tia2md.GENERATOR_VERSION)
        manifest = load(os.path.join(self.out, "manifest.json"))
        self.assertEqual(m["revision_id"], manifest["revision_id"])
        self.assertEqual(m["tia_project"], "SAMPLE_Project")
        self.assertEqual(json.loads(m["cpus"]), ["PLC_1", "PLC_2"])
        self.assertIn("created_utc", m)
        self.assertEqual(manifest["sqlite"]["content_sha256"], m["content_sha256"])
        for t in TABLES:
            self.assertEqual(manifest["sqlite"]["rows"][t], self.q("SELECT COUNT(*) FROM %s" % t)[0][0])

    def test_blocks_match_docs(self):
        manifest = load(os.path.join(self.out, "manifest.json"))
        want = sorted(d["doc_id"] for d in manifest["docs"] if d["doc_type"] in ("block", "udt"))
        self.assertEqual([r[0] for r in self.q("SELECT block_id FROM blocks ORDER BY block_id")], want)
        row = self.q("SELECT plc, type, number, language, folder, md_path FROM blocks "
                     "WHERE name='FB_Machine1_Seq'")[0]
        self.assertEqual(row[:4], ("PLC_1", "FB", 210, "LAD"))
        self.assertEqual(row[4], "Program blocks/Machine1")
        self.assertTrue(os.path.isfile(os.path.join(self.out, row[5])))
        for (md,) in self.q("SELECT md_path FROM blocks"):
            self.assertTrue(os.path.isfile(os.path.join(self.out, md)), md)
        self.assertEqual(self.q("SELECT type FROM blocks WHERE name='UDT_Machine1Timeouts'"), [("UDT",)])
        summ = self.q("SELECT interface_summary FROM blocks WHERE name='FC_Machine1_Step'")[0][0]
        self.assertIn("Input: Reset_In (Bool)", summ)
        self.assertIn("Output: Step_Out (Int)", summ)
        n_if = self.q("SELECT COUNT(*) FROM interface i JOIN blocks b USING (block_id) "
                      "WHERE b.name='FC_Machine1_Step'")[0][0]
        self.assertEqual(n_if, self.q("SELECT member_count FROM blocks WHERE name='FC_Machine1_Step'")[0][0])

    def test_tags_cover_full_catalog(self):
        cat = load(os.path.join(self.out, "tags_catalog.json"))
        rows = cat["tags"] if isinstance(cat, dict) else cat
        ids = {r[0] for r in self.q("SELECT tag_id FROM v_tags")}
        for r in rows:
            self.assertIn(r["tag_id"], ids)
        plc_tags = self.q("SELECT tag_table, db_name FROM tags WHERE kind='global_tag'")
        self.assertTrue(plc_tags)
        self.assertTrue(all(t and d is None for t, d in plc_tags))
        members = self.q("SELECT tag_table, db_name FROM tags WHERE kind='db_member'")
        self.assertTrue(members)
        self.assertTrue(all(t is None and d for t, d in members))

    def test_xrefs_match_catalog_readers_writers(self):
        cat = load(os.path.join(self.out, "tags_catalog.json"))
        rows = cat["tags"] if isinstance(cat, dict) else cat
        checked = 0
        for r in rows:
            for access, key in (("read", "read_by_networks"), ("write", "written_by_networks")):
                got = sorted({x[0] for x in self.q(
                    "SELECT x.location FROM xrefs x JOIN v_tags t ON t.tag_id = x.resolved_id "
                    "WHERE x.access=? AND t.tag_id=?", access, r["tag_id"])})
                want = r.get(key) or []
                self.assertEqual(got, sorted(want), (r["tag_id"], access))
                checked += len(want)
        self.assertGreater(checked, 10)

    def test_calls(self):
        rows = self.q("SELECT plc, source_block, network, target, how, instance, resolved, resolved_id "
                      "FROM xrefs WHERE access='call' AND target_kind='block' ORDER BY source_block")
        self.assertIn(("PLC_1", "FB_Machine1_Seq", 4, "FC_Machine1_Step", "call:FC", None, 1,
                       "PLC_1/block/FC_Machine1_Step"), rows)
        self.assertIn(("PLC_1", "FC_Demo_Pump_Start", 2, "Demo_Pump_Timer", "call:FB",
                       "Demo_Pump_Timer_DB", 0, None), rows)

    def test_unresolved_flagged(self):
        manifest = load(os.path.join(self.out, "manifest.json"))
        want = {(u["cpu"], u["symbol"]) for u in manifest["unresolved_references"]}
        got = {(p, t) for p, t in self.q(
            "SELECT plc, target FROM xrefs WHERE target_kind='tag' AND resolved=0")}
        self.assertEqual(got, want)

    def test_row_hashes(self):
        for t in TABLES:
            hs = [r[0] for r in self.q("SELECT row_hash FROM %s" % t)]
            self.assertTrue(hs)
            self.assertTrue(all(len(h) == 64 for h in hs), t)
        self.assertEqual(len({r[0] for r in self.q("SELECT row_hash FROM blocks")}),
                         self.q("SELECT COUNT(*) FROM blocks")[0][0])

    def test_deterministic_and_overwrite(self):
        out = os.path.join(self.tmp, "again")
        os.makedirs(out)
        db = os.path.join(out, tia2md.SQLITE_FILENAME)
        with open(db, "wb") as f:
            f.write(b"not a database")
        with open(db + ".tmp", "wb") as f:
            f.write(b"stale temp")
        self.assertEqual(run(SAMPLE_IN, out, "--sqlite", "--catalog-full"), 0)
        self.assertFalse(os.path.exists(db + ".tmp"))
        self.assertEqual(run(SAMPLE_IN, out, "--sqlite", "--catalog-full"), 0)
        con = sqlite3.connect(db)
        try:
            for t in TABLES:
                a = self.q("SELECT * FROM %s ORDER BY 1, 2, 3, 4" % t)
                b = con.execute("SELECT * FROM %s ORDER BY 1, 2, 3, 4" % t).fetchall()
                self.assertEqual(a, b, t)
            ma = {k: v for k, v in self.meta().items() if k != "created_utc"}
            mb = {k: v for k, v in con.execute("SELECT key, value FROM meta") if k != "created_utc"}
            self.assertEqual(ma, mb)
        finally:
            con.close()

    def test_catalog_depth_does_not_limit_tags(self):
        out = os.path.join(self.tmp, "compact")
        self.assertEqual(run(SAMPLE_IN, out, "--sqlite"), 0)
        con = sqlite3.connect(os.path.join(out, tia2md.SQLITE_FILENAME))
        try:
            n = con.execute("SELECT COUNT(*) FROM tags").fetchone()[0]
        finally:
            con.close()
        self.assertEqual(n, self.q("SELECT COUNT(*) FROM tags")[0][0])

    def test_source_date_epoch(self):
        out = os.path.join(self.tmp, "sde")
        old = os.environ.get("SOURCE_DATE_EPOCH")
        os.environ["SOURCE_DATE_EPOCH"] = "1700000000"
        try:
            self.assertEqual(run(SAMPLE_IN, out, "--sqlite"), 0)
        finally:
            if old is None:
                del os.environ["SOURCE_DATE_EPOCH"]
            else:
                os.environ["SOURCE_DATE_EPOCH"] = old
        con = sqlite3.connect(os.path.join(out, tia2md.SQLITE_FILENAME))
        try:
            v = con.execute("SELECT value FROM meta WHERE key='created_utc'").fetchone()[0]
        finally:
            con.close()
        self.assertEqual(v, "2023-11-14T22:13:20Z")

    def test_scripts_ascii_only(self):
        for name in ("tia2md.py", "tia_gui.py", "run_pipeline.ps1", os.path.join("tests", "test_sqlite.py")):
            with open(os.path.join(ROOT, name), "rb") as f:
                data = f.read()
            self.assertTrue(all(b < 128 for b in data), name)


class SqliteSlim(unittest.TestCase):
    """Schema 2: instance DBs store only what differs from their FB; views restore the rest."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.out = os.path.join(cls.tmp, "o")
        assert run(SAMPLE_IN, cls.out, "--sqlite") == 0
        cls.con = sqlite3.connect(os.path.join(cls.out, tia2md.SQLITE_FILENAME))
        # full (non-slim) rows straight from the converter internals, for comparison
        docs, cat = cls._parse()
        cls.full = tia2md.sqlite_rows(docs, cat, {}, {}, "rev-x", slim=False)

    @staticmethod
    def _parse():
        docs = []
        for full, rel, cpu in tia2md.discover(SAMPLE_IN, None):
            d = tia2md.parse_file(full, rel, cpu)
            if d is None:
                continue
            d.doc_id = "%s/%s/%s" % (tia2md.slug(d.cpu), tia2md.DOC_KIND_ID[d.kind], tia2md.slug(d.name))
            d.out_path = tia2md.doc_paths(d)
            docs.append(d)
        docs.sort(key=lambda x: x.doc_id)
        cat = tia2md.build_catalog(docs)
        tia2md.cross_reference(docs, cat)
        return docs, cat

    @classmethod
    def tearDownClass(cls):
        cls.con.close()
        shutil.rmtree(cls.tmp)

    def q(self, sql, *args):
        return self.con.execute(sql, args).fetchall()

    def test_schema_2_and_views(self):
        self.assertEqual(tia2md.SQLITE_SCHEMA, "tia2md.sqlite/2")
        self.assertEqual(self.q("PRAGMA user_version")[0][0], 2)
        views = {r[0] for r in self.q("SELECT name FROM sqlite_master WHERE type='view'")}
        self.assertEqual(views, {"v_tags", "v_interface"})
        self.assertEqual(dict(self.q("SELECT key, value FROM meta"))["slim"], "1")

    def test_instance_dbs_link_to_fb(self):
        rows = self.q("SELECT name, instance_of_id FROM blocks WHERE instance_of_id IS NOT NULL ORDER BY name")
        self.assertEqual(rows, [("Valve1_DB", "PLC_2/block/FB_Demo_Valve"),
                                ("Valve2_DB", "PLC_2/block/FB_Demo_Valve")])
        own = {r[0] for r in self.q("SELECT name FROM tags WHERE db_name='Valve2_DB'")}
        self.assertIn("Valve2_DB.Travel_ms", own)            # start value differs from the FB
        self.assertIn("Valve2_DB.Travel_Timer.PT", own)      # multi-instance member not in the FB
        self.assertNotIn("Valve2_DB.Open_Cmd", own)          # same as the FB: not stored
        self.assertNotIn("Valve1_DB.Travel_ms", {r[0] for r in self.q("SELECT name FROM tags")})

    def _strip(self, rows, drop_last=1):
        return sorted(tuple(r[:-drop_last]) for r in rows)

    def test_v_tags_is_lossless(self):
        got = self._strip(self.q("SELECT tag_id, plc, name, kind, datatype, address, comment, start_value, "
                                 "tag_table, db_name, defined_in, source_path, note, row_hash FROM v_tags"))
        want = self._strip(self.full["tags"])
        self.assertEqual(got, want)
        self.assertLess(self.q("SELECT COUNT(*) FROM tags")[0][0], len(want))

    def test_v_interface_is_lossless(self):
        cols = "block_id, plc, block_name, section, name, datatype, start_value, comment"
        got = sorted(self.q("SELECT %s FROM v_interface" % cols))
        want = sorted((r[0], r[1], r[2], r[4], r[5], r[6], r[7], r[8]) for r in self.full["interface"])
        self.assertEqual(got, want)
        self.assertLess(self.q("SELECT COUNT(*) FROM interface")[0][0], len(want))

    def test_who_writes_instance_member(self):
        rows = self.q("SELECT x.location, x.how FROM xrefs x JOIN v_tags t ON t.tag_id = x.resolved_id "
                      "WHERE t.name = 'Valve1_DB.Close_Cmd' AND x.access = 'write'")
        self.assertEqual(rows, [("FC_Demo_Valves#N3", "coil:Coil")])
        rows = self.q("SELECT x.location FROM xrefs x JOIN v_tags t ON t.tag_id = x.resolved_id "
                      "WHERE t.name = 'Valve2_DB.Travel_Timer.Q' AND x.access = 'read'")
        self.assertEqual(rows, [("FC_Demo_Valves#N4",)])

    def test_instruction_and_type_xrefs(self):
        rows = self.q("SELECT source_block, target, how, instance FROM xrefs WHERE target_kind='instruction' "
                      "ORDER BY source_block, target")
        self.assertIn(("FB_Demo_Valve", "TON", "box:TON", "#Travel_Timer"), rows)
        self.assertIn(("FB_Machine1_Seq", "Move", "box:Move", None), rows)
        self.assertFalse([r for r in rows if r[1] in ("Contact", "Coil")])
        rows = self.q("SELECT source_block, location, target, resolved, resolved_id FROM xrefs "
                      "WHERE access='uses_type' ORDER BY source_block")
        self.assertIn(("DB_Machine1", "DB_Machine1.Timeouts", "UDT_Machine1Timeouts", 1,
                       "PLC_1/udt/UDT_Machine1Timeouts"), rows)
        self.assertIn(("DB_Machine1Recipe", "DB_Machine1Recipe.Active", "UDT_Machine1Timeouts", 1,
                       "PLC_1/udt/UDT_Machine1Timeouts"), rows)

    def test_full_mode_has_no_instance_links(self):
        self.assertTrue(all(r[19] is None for r in self.full["blocks"]))


if __name__ == "__main__":
    unittest.main()
