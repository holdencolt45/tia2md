"""Helpers and status parsing for tia_menu. No interactive menu is driven."""
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import tia_gui  # noqa: E402
import tia_menu  # noqa: E402


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_strip_path_quotes(self):
        self.assertEqual(tia_menu.strip_path_quotes('  "C:\\out\\export"  '), r"C:\out\export")
        self.assertEqual(tia_menu.strip_path_quotes("' /tmp/a '"), "/tmp/a")
        self.assertEqual(tia_menu.strip_path_quotes("plain"), "plain")
        self.assertEqual(tia_menu.strip_path_quotes(""), "")
        self.assertEqual(tia_menu.strip_path_quotes(None), "")

    def test_project_is_ap19(self):
        self.assertTrue(tia_menu.project_is_ap19(r"D:\TIA\Copies\SampleProject_copy.ap19"))
        self.assertTrue(tia_menu.project_is_ap19("x.AP19"))
        self.assertFalse(tia_menu.project_is_ap19("x.xml"))
        self.assertFalse(tia_menu.project_is_ap19(""))

    def test_validate_export_paths(self):
        project = os.path.join(self.tmp, "SampleProject_copy.ap19")
        with open(project, "w", encoding="utf-8") as handle:
            handle.write("x")
        out = os.path.join(self.tmp, "out")
        self.assertIsNone(tia_menu.validate_export_paths(project, out))

        bad_ext = os.path.join(self.tmp, "SampleProject_copy.xml")
        with open(bad_ext, "w", encoding="utf-8") as handle:
            handle.write("x")
        self.assertIn(".ap19", tia_menu.validate_export_paths(bad_ext, out).lower())

        plain = os.path.join(self.tmp, "SampleProject.ap19")
        with open(plain, "w", encoding="utf-8") as handle:
            handle.write("x")
        refused = tia_menu.validate_export_paths(plain, out, confirm_copy=False)
        self.assertIsNotNone(refused)
        self.assertIn("copy", refused.lower())
        self.assertIsNone(tia_menu.validate_export_paths(plain, out, confirm_copy=True))

    def test_validate_convert_paths(self):
        in_dir = os.path.join(self.tmp, "export")
        os.makedirs(in_dir)
        out = os.path.join(self.tmp, "md")
        self.assertIsNone(tia_menu.validate_convert_paths(in_dir, out))
        self.assertIn("not found", tia_menu.validate_convert_paths(
            os.path.join(self.tmp, "missing"), out).lower())

    def test_settings_round_trip(self):
        data = {
            "exporter_exe": os.path.join(self.tmp, "TiaExport.exe"),
            "project_path": os.path.join(self.tmp, "SampleProject_copy.ap19"),
            "export_out": os.path.join(self.tmp, "export"),
            "convert_in": os.path.join(self.tmp, "export"),
            "convert_out": os.path.join(self.tmp, "md"),
            "last_run": {"ok": True, "block": "Status: OK"},
        }
        tia_menu.save_menu_settings(self.tmp, data)
        loaded = tia_menu.load_menu_settings(self.tmp)
        self.assertEqual(loaded["project_path"], data["project_path"])
        self.assertEqual(loaded["last_run"]["ok"], True)
        self.assertTrue(os.path.isfile(tia_menu.settings_path_for(self.tmp)))

    def test_parse_progress_and_docs_tags(self):
        self.assertEqual(
            tia_menu.parse_progress_line("PROGRESS 3 10 PLC_1/blocks/FB.xml"),
            (3, 10, "PLC_1/blocks/FB.xml"))
        self.assertIsNone(tia_menu.parse_progress_line("Done: 1 ok"))
        text = "tia2md: 12 docs, 340 tags (catalog compact depth=1), revision rev-abc -> /out\n"
        self.assertEqual(tia_menu.extract_docs_tags(text), "12 docs, 340 tags")
        self.assertIsNone(tia_menu.extract_docs_tags("nope"))

    def test_format_status_line(self):
        line = tia_menu.format_status_line(
            "Step 1/1 Convert", 3, 10, 5, "|")
        self.assertIn("Step 1/1 Convert", line)
        self.assertIn("30%", line)
        self.assertIn("3/10", line)
        self.assertIn("|", line)
        fallback = tia_menu.format_status_line(
            "Step 1/1 Export", 0, 0, 12, "/", files_written=4)
        self.assertIn("percentage not available", fallback)
        self.assertIn("4 files written", fallback)
        stall = tia_menu.format_status_line(
            "Step 1/1 Export", 1, 2, 70, "-", stall_seconds=65)
        self.assertIn("still running, no new output for 65s", stall)
        done = tia_menu.format_status_line(
            "Step 1/1 Convert", 10, 10, 3, " ", finished="OK")
        self.assertIn("OK", done)
        self.assertIn("100%", done)

    def test_build_status_block(self):
        block = tia_menu.build_status_block(
            ok=True, elapsed=12.4, output_path="/tmp/out", log_path="/tmp/log",
            output_text="tia2md: 2 docs, 5 tags (catalog compact)\nSTL networks decoded: 1, with warnings: 0\n",
            export_summary="SUMMARY ok=3 skipped=0 error=0 warning=1",
        )
        self.assertIn("Status: OK", block)
        self.assertIn("Export: SUMMARY", block)
        self.assertIn("2 docs, 5 tags", block)
        self.assertIn("STL networks decoded", block)
        self.assertIn("Warnings: 1", block)
        self.assertIn("Output: /tmp/out", block)
        self.assertIn("Log: /tmp/log", block)

    def test_prompt_path_reuses_default(self):
        answers = iter([""])
        got = tia_menu.prompt_path("Path", r'"C:\last"', input_fn=lambda _p: next(answers))
        self.assertEqual(got, r"C:\last")
        answers = iter([r"'D:\new'"])
        got = tia_menu.prompt_path("Path", r"C:\last", input_fn=lambda _p: next(answers))
        self.assertEqual(got, r"D:\new")

    def test_run_with_progress_mock_subprocess(self):
        dest = os.path.join(self.tmp, "dest")
        os.makedirs(dest)
        script = os.path.join(self.tmp, "fake_tool.py")
        with open(script, "w", encoding="utf-8") as handle:
            handle.write(
                "import sys, time\n"
                "sys.stderr.write('PROGRESS 1 2 a.xml\\n'); sys.stderr.flush()\n"
                "time.sleep(0.05)\n"
                "sys.stderr.write('PROGRESS 2 2 b.xml\\n'); sys.stderr.flush()\n"
                "sys.stdout.write('tia2md: 2 docs, 3 tags (catalog compact), revision rev-x -> out\\n')\n"
                "sys.stdout.write('tia2md: STL networks decoded: 0, with warnings: 0\\n')\n"
            )
        log_path = os.path.join(self.tmp, "run.log")
        with open(log_path, "w", encoding="utf-8") as log_handle:
            result = tia_menu.run_with_progress(
                [sys.executable, script],
                "Step 1/1 Convert",
                dest,
                log_handle=log_handle,
                poll_interval=0.05,
            )
        self.assertEqual(result.returncode, 0)
        self.assertFalse(result.cancelled)
        self.assertEqual(result.done, 2)
        self.assertEqual(result.total, 2)
        self.assertIn("PROGRESS 2 2", result.output)
        self.assertIn("2 docs, 3 tags", tia_menu.extract_docs_tags(result.output))
        with open(log_path, encoding="utf-8") as handle:
            self.assertIn("PROGRESS", handle.read())

    def test_run_with_progress_failed_shows_errors(self):
        dest = os.path.join(self.tmp, "dest")
        os.makedirs(dest)
        script = os.path.join(self.tmp, "fail_tool.py")
        with open(script, "w", encoding="utf-8") as handle:
            handle.write(
                "import sys\n"
                "sys.stderr.write('fatal: boom\\n')\n"
                "sys.exit(2)\n"
            )
        result = tia_menu.run_with_progress(
            [sys.executable, script],
            "Step 1/1 Export",
            dest,
            poll_interval=0.05,
        )
        self.assertEqual(result.returncode, 2)
        self.assertTrue(any("fatal" in line.lower() for line in result.error_lines))

    def test_classify_and_summarize_warning_lines(self):
        self.assertEqual(
            tia_menu.classify_warning_line(
                "warning: FB_Demo network 3: STL: unrecognised mnemonic 'Assign' (rendered as-is)"),
            "STL unrecognised mnemonic 'Assign'")
        self.assertEqual(
            tia_menu.classify_warning_line(
                "warning: FC_Demo network 1: STL: unmapped absolute address [Area=DB Type=Struct BitOffset=0] (rendered raw)"),
            "STL unmapped absolute address")
        self.assertEqual(
            tia_menu.classify_warning_line(
                "warning: FC_Demo network 2: STL: undecoded child element(s) Access[Scope=Call] without CallInfo"),
            "STL undecoded child element(s) Access[Scope=Call] without CallInfo")
        total, groups = tia_menu.summarize_warning_lines(
            "PROGRESS 1 2 a.xml\n"
            "warning: FB_Demo network 1: STL: unrecognised mnemonic 'Assign' (rendered as-is)\n"
            "warning: FB_Demo network 2: STL: unrecognised mnemonic 'Assign' (rendered as-is)\n"
            "warning: FC_Demo network 1: STL: unmapped absolute address [Area=None Type=Real BlockNumber=2 BitOffset=8] (rendered raw)\n"
            "tia2md: 2 docs, 3 tags (catalog compact)\n")
        self.assertEqual(total, 3)
        self.assertEqual(groups, [
            ("STL unrecognised mnemonic 'Assign'", 2),
            ("STL unmapped absolute address", 1),
        ])

    def test_format_status_line_shows_running_warning_count(self):
        line = tia_menu.format_status_line(
            "Step 1/1 Convert", 3, 10, 5, "|", warning_count=12)
        self.assertIn("30%", line)
        self.assertIn("3/10", line)
        self.assertIn("warnings 12", line)
        quiet = tia_menu.format_status_line(
            "Step 1/1 Convert", 3, 10, 5, "|", warning_count=0)
        self.assertNotIn("warnings", quiet)

    def test_build_status_block_groups_warnings_and_points_at_manifest(self):
        output = (
            "warning: FB_Demo network 1: STL: unrecognised mnemonic 'Assign' (rendered as-is)\n"
            "warning: FC_Demo network 1: STL: unmapped absolute address [Area=DB Type=Struct BitOffset=0] (rendered raw)\n"
            "tia2md: 2 docs, 5 tags (catalog compact)\n"
        )
        block = tia_menu.build_status_block(
            ok=True, elapsed=12.4, output_path="/tmp/out", log_path="/tmp/log",
            output_text=output,
            docs_tags="2 docs, 5 tags",
            warning_count=2,
        )
        self.assertIn("Warnings: 2", block)
        self.assertIn("STL unrecognised mnemonic 'Assign': 1", block)
        self.assertIn("STL unmapped absolute address: 1", block)
        expected_manifest = "Full warning list: %s (warnings field)" % (
            os.path.join("/tmp/out", "manifest.json"))
        self.assertIn(expected_manifest, block)

    def test_run_with_progress_does_not_echo_warning_lines(self):
        dest = os.path.join(self.tmp, "dest")
        os.makedirs(dest)
        script = os.path.join(self.tmp, "warn_tool.py")
        with open(script, "w", encoding="utf-8") as handle:
            handle.write(
                "import sys, time\n"
                "sys.stderr.write('PROGRESS 1 2 a.xml\\n'); sys.stderr.flush()\n"
                "sys.stderr.write(\"warning: FB_Demo network 1: STL: unrecognised mnemonic 'Assign' (rendered as-is)\\n\"); sys.stderr.flush()\n"
                "sys.stderr.write(\"warning: FC_Demo network 1: STL: unmapped absolute address [Area=DB Type=Struct BitOffset=0] (rendered raw)\\n\"); sys.stderr.flush()\n"
                "time.sleep(0.05)\n"
                "sys.stderr.write('PROGRESS 2 2 b.xml\\n'); sys.stderr.flush()\n"
                "sys.stdout.write('tia2md: 2 docs, 3 tags (catalog compact), revision rev-x -> out\\n')\n"
            )
        log_path = os.path.join(self.tmp, "run.log")
        buf = io.StringIO()
        with open(log_path, "w", encoding="utf-8") as log_handle:
            with contextlib.redirect_stdout(buf):
                result = tia_menu.run_with_progress(
                    [sys.executable, script],
                    "Step 1/1 Convert",
                    dest,
                    log_handle=log_handle,
                    poll_interval=0.05,
                )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.done, 2)
        self.assertEqual(result.total, 2)
        self.assertEqual(result.warning_count, 2)
        self.assertEqual([k for k, _n in result.warning_groups], [
            "STL unrecognised mnemonic 'Assign'",
            "STL unmapped absolute address",
        ])
        printed = buf.getvalue()
        self.assertNotIn("unrecognised mnemonic 'Assign' (rendered as-is)", printed)
        self.assertNotIn("unmapped absolute address [Area=DB", printed)
        self.assertIn("warnings 2", printed)
        self.assertIn("100%", printed)
        self.assertIn("tia2md: 2 docs, 3 tags", printed)
        with open(log_path, encoding="utf-8") as handle:
            logged = handle.read()
        self.assertIn("warning: FB_Demo network 1:", logged)
        self.assertIn("PROGRESS 2 2", logged)


    def test_menu_does_not_import_tia2md(self):
        path = os.path.join(ROOT, "tia_menu.py")
        with open(path, encoding="utf-8") as handle:
            source = handle.read()
        self.assertNotRegex(source, r"(?m)^\s*import\s+tia2md\b")
        self.assertNotRegex(source, r"(?m)^\s*from\s+tia2md\b")
        self.assertNotIn("shell=True", source)

    def test_convert_via_menu_helpers(self):
        """End-to-end convert using build_convert_command + real tia2md, no menu prompts."""
        sample = os.path.join(ROOT, "samples", "input")
        out = os.path.join(self.tmp, "md")
        cmd = tia_gui.build_convert_command(
            sys.executable, os.path.join(ROOT, "tia2md.py"),
            sample, out, progress=True)
        self.assertIn("--progress", cmd)
        completed = subprocess.run(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            universal_newlines=True, check=False)
        self.assertEqual(completed.returncode, 0)
        self.assertIn("PROGRESS ", completed.stderr)
        self.assertTrue(os.path.isfile(os.path.join(out, "index.md")))


if __name__ == "__main__":
    unittest.main()
