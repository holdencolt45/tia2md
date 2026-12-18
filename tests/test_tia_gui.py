"""Command lines and the copy-name guard for tia_gui. No window is opened."""
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import tia_gui  # noqa: E402


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_exporter_command(self):
        cmd = tia_gui.build_exporter_command(
            r"C:\tools\TiaExport.exe",
            r"D:\TIA\Copies\SampleProject_copy.ap19",
            r"C:\out\export",
            compile=True,
            hash_project=True,
            no_sources=True,
            overwrite=False,
        )
        self.assertEqual(cmd, [
            r"C:\tools\TiaExport.exe",
            r"D:\TIA\Copies\SampleProject_copy.ap19",
            "--out", r"C:\out\export",
            "--compile",
            "--hash-project",
            "--no-sources",
        ])
        self.assertIsInstance(cmd, list)
        flags = [part for part in cmd if str(part).startswith("-")]
        self.assertEqual(flags, ["--out", "--compile", "--hash-project", "--no-sources"])

        minimal = tia_gui.build_exporter_command(
            "TiaExport.exe", "plant_copy.ap19", "out", overwrite=True)
        self.assertEqual(minimal, [
            "TiaExport.exe", "plant_copy.ap19", "--out", "out", "--overwrite"])
        for absent in ("--compile", "--hash-project", "--no-sources", "--progress"):
            self.assertNotIn(absent, minimal)

        with_progress = tia_gui.build_exporter_command(
            "TiaExport.exe", "plant_copy.ap19", "out", progress=True)
        self.assertIn("--progress", with_progress)

    def test_exporter_command_each_option(self):
        base = ["TiaExport.exe", "plant_copy.ap19", "--out", "out"]
        self.assertEqual(tia_gui.build_exporter_command("TiaExport.exe", "plant_copy.ap19", "out"), base)
        cases = [
            ({"include_system_blocks": True}, ["--include-system-blocks"]),
            ({"no_technology_objects": True}, ["--no-technology-objects"]),
            ({"no_hardware": True}, ["--no-hardware"]),
            ({"with_ui": True}, ["--with-ui"]),
            ({"overwrite": True}, ["--overwrite"]),
            ({"project_version": " 2026.12-r1 "}, ["--project-version", "2026.12-r1"]),
            ({"max_compile_messages": 50}, ["--max-compile-messages", "50"]),
            ({"max_compile_messages": "0"}, ["--max-compile-messages", "0"]),
            ({"api_dir": r"C:\Siemens\PublicAPI\V19"}, ["--api-dir", r"C:\Siemens\PublicAPI\V19"]),
        ]
        for kwargs, extra in cases:
            cmd = tia_gui.build_exporter_command("TiaExport.exe", "plant_copy.ap19", "out", **kwargs)
            self.assertEqual(cmd, base + extra, kwargs)
        for blank in ({"project_version": "  "}, {"max_compile_messages": ""},
                      {"max_compile_messages": None}, {"api_dir": ""}, {"api_dir": None}):
            self.assertEqual(
                tia_gui.build_exporter_command("TiaExport.exe", "plant_copy.ap19", "out", **blank), base)
        for bad in ("-1", "many"):
            with self.assertRaises(ValueError):
                tia_gui.build_exporter_command("TiaExport.exe", "plant_copy.ap19", "out",
                                               max_compile_messages=bad)
        everything = tia_gui.build_exporter_command(
            "TiaExport.exe", "plant_copy.ap19", "out", compile=True, hash_project=True,
            no_sources=True, include_system_blocks=True, no_technology_objects=True,
            no_hardware=True, with_ui=True, project_version="v1", max_compile_messages=10,
            api_dir="api", overwrite=True, progress=True)
        self.assertEqual(everything, base + [
            "--compile", "--hash-project", "--no-sources", "--include-system-blocks",
            "--no-technology-objects", "--no-hardware", "--with-ui", "--project-version", "v1",
            "--max-compile-messages", "10", "--api-dir", "api", "--overwrite", "--progress"])

    def test_exporter_flags_match_options_cs(self):
        """Every flag the GUI can emit is one TiaExport parses."""
        with open(os.path.join(ROOT, "exporter", "src", "Options.cs"), encoding="utf-8") as f:
            known = set(re.findall(r'case "(--[a-z-]+)"', f.read()))
        cmd = tia_gui.build_exporter_command(
            "TiaExport.exe", "plant_copy.ap19", "out", compile=True, hash_project=True,
            no_sources=True, include_system_blocks=True, no_technology_objects=True,
            no_hardware=True, with_ui=True, project_version="v1", max_compile_messages=10,
            api_dir="api", overwrite=True, progress=True)
        emitted = {part for part in cmd if part.startswith("--")}
        self.assertTrue(emitted <= known, emitted - known)
        # Only attach mode, help and the positional project switch are not offered.
        self.assertEqual(known - emitted, {"--help", "--project", "--attach", "--pid"})

        for kwargs in (
            {"exporter": "  ", "project": "a_copy.ap19", "out_dir": "out"},
            {"exporter": "TiaExport.exe", "project": "  ", "out_dir": "out"},
            {"exporter": "TiaExport.exe", "project": "a_copy.ap19", "out_dir": ""},
        ):
            with self.assertRaises(ValueError):
                tia_gui.build_exporter_command(**kwargs)

    def test_convert_command(self):
        script = os.path.join(ROOT, "tia2md.py")
        cmd = tia_gui.build_convert_command(
            sys.executable, script, "samples/input", "out",
            project="Demo", cpu="CPU_1", asset_map="asset_map.yaml",
            catalog_depth=0, catalog_full=False, catalog_max_rows=1000,
        )
        self.assertEqual(cmd, [
            sys.executable, script, "convert",
            "--in", "samples/input", "--out", "out",
            "--project", "Demo", "--cpu", "CPU_1", "--asset-map", "asset_map.yaml",
            "--catalog-depth", "0", "--catalog-max-rows", "1000",
        ])
        full = tia_gui.build_convert_command(
            sys.executable, script, "in", "out",
            project="  ", cpu="", asset_map=None,
            catalog_depth=4, catalog_full=True, catalog_max_rows=None,
        )
        self.assertIn("--catalog-full", full)
        self.assertNotIn("--catalog-depth", full)
        self.assertNotIn("--catalog-max-rows", full)
        self.assertNotIn("--project", full)
        self.assertNotIn("--cpu", full)
        self.assertNotIn("--asset-map", full)
        self.assertEqual(full[0], sys.executable)
        self.assertEqual(full[2], "convert")

        depth_default = tia_gui.build_convert_command(
            sys.executable, script, "in", "out")
        self.assertEqual(depth_default[depth_default.index("--catalog-depth") + 1], "1")
        self.assertNotIn("--progress", depth_default)
        self.assertNotIn("--sqlite", depth_default)
        with_db = tia_gui.build_convert_command(
            sys.executable, script, "in", "out", sqlite=True, progress=True)
        self.assertIn("--sqlite", with_db)
        self.assertLess(with_db.index("--sqlite"), with_db.index("--progress"))
        self.assertNotIn("--lean", with_db)
        lean = tia_gui.build_convert_command(
            sys.executable, script, "in", "out", lean=True, sqlite=True, progress=True)
        self.assertIn("--lean", lean)
        self.assertLess(lean.index("--lean"), lean.index("--progress"))

        with_progress = tia_gui.build_convert_command(
            sys.executable, script, "in", "out", progress=True)
        self.assertIn("--progress", with_progress)

        with self.assertRaises(ValueError):
            tia_gui.build_convert_command(sys.executable, script, "", "out")

    def test_tooltip_text_for_every_option(self):
        keys = set(tia_gui.EXPORT_TOOLTIP_KEYS) | set(tia_gui.CONVERT_TOOLTIP_KEYS)
        self.assertEqual(keys, set(tia_gui.TOOLTIPS))
        for key, text in tia_gui.TOOLTIPS.items():
            self.assertGreater(len(text.strip()), 20, key)
            self.assertTrue(all(32 <= ord(c) < 127 for c in text), key)
        # Every exporter/converter option that the commands accept has a tooltip.
        for opt in ("compile", "hash_project", "no_sources", "include_system_blocks",
                    "no_technology_objects", "no_hardware", "with_ui", "api_dir",
                    "max_compile_messages", "sqlite", "lean", "catalog_full", "catalog_depth",
                    "catalog_max_rows", "asset_map", "cpu", "project_name"):
            self.assertIn(opt, tia_gui.TOOLTIPS)

    def test_gui_widgets_all_have_tooltips(self):
        try:
            import tkinter as tk
            from tkinter import ttk, filedialog, messagebox, scrolledtext
            root = tk.Tk()
        except Exception as exc:  # no display / no Tk
            self.skipTest("Tk not available: %s" % exc)
        try:
            root.withdraw()
            app = tia_gui.App(root, tk, ttk, filedialog, messagebox, scrolledtext,
                              os.path.join(self.tmp, "s.json"), self.tmp)
            self.assertEqual(set(app.tooltip_keys), set(tia_gui.TOOLTIPS))
            tipped = set(id(w) for ws in app.tooltip_keys.values() for w in ws)
            missing = []

            def walk(w):
                if w.winfo_class() in ("TCheckbutton", "TEntry", "TButton", "TSpinbox") and id(w) not in tipped:
                    missing.append(w.winfo_class() + ":" + str(w.cget("text") if w.winfo_class() != "TEntry" else w))
                for child in w.winfo_children():
                    walk(child)
            walk(root)
            self.assertEqual(missing, [])
            tip = tia_gui.Tooltip(app.convert_run, "hello tooltip", tk, delay_ms=1)
            tip._show()
            self.assertIsNotNone(tip.tip)
            tip._hide()
            self.assertIsNone(tip.tip)
        finally:
            root.destroy()

    def test_copy_name_guard(self):
        self.assertTrue(tia_gui.project_path_is_copy(r"D:\TIA\Copies\Test_Project.ap19"))
        self.assertTrue(tia_gui.project_path_is_copy("sampleproject_COPY.ap19"))
        self.assertTrue(tia_gui.project_path_is_copy("SAMPLEPROJECT_R0.ap19"))
        self.assertTrue(tia_gui.project_path_is_copy(os.path.join("revs", "proj_r0", "plant.ap19")))
        self.assertFalse(tia_gui.project_path_is_copy(r"D:\TIA\SampleProject\SampleProject.ap19"))
        self.assertFalse(tia_gui.project_path_is_copy("r0.ap19"))
        self.assertFalse(tia_gui.project_path_is_copy(""))

        self.assertIsNone(tia_gui.export_refusal(r"D:\TIA\Copies\SampleProject.ap19", False))
        self.assertIsNone(tia_gui.export_refusal("  SampleProject_copy.ap19  ", False))
        self.assertIsNone(tia_gui.export_refusal(r"D:\TIA\SampleProject\SampleProject.ap19", True))

        refused = tia_gui.export_refusal(r"D:\TIA\SampleProject\SampleProject.ap19", False)
        self.assertIsNotNone(refused)
        self.assertIn("copy", refused.lower())
        self.assertIn("copies", refused.lower())
        self.assertIn("_r0", refused)
        self.assertFalse(tia_gui.project_path_is_copy("copper.ap19"))
        self.assertIsNotNone(tia_gui.export_refusal("   ", True))
        self.assertIsNotNone(tia_gui.export_refusal("", False))

    def test_status_messages(self):
        summary = "SUMMARY ok=1 skipped=0 error=2 warning=4"
        msg = tia_gui.exporter_result_message(1, summary, False)
        self.assertIn("finished with export errors", msg.lower())
        self.assertIn(summary, msg)
        self.assertNotIn("crash", msg.lower())
        self.assertNotIn("fatal", msg.lower())

        ok = tia_gui.exporter_result_message(0, "SUMMARY ok=3 skipped=0 error=0 warning=1")
        self.assertIn("Export finished.", ok)
        self.assertNotIn("export errors", ok.lower())

        fatal = tia_gui.exporter_result_message(2, None)
        self.assertIn("fatal", fatal.lower())
        self.assertEqual(tia_gui.exporter_result_message(None, None, True), "Cancelled.")

        blob = "noise\ntia2md: STL networks decoded: 2, with warnings: 1 (observed TIA Portal V19 Openness XML format; XML authoritative)\n"
        self.assertEqual(tia_gui.extract_stl(blob), "STL networks decoded: 2, with warnings: 1")
        self.assertEqual(tia_gui.extract_summary("x\n" + summary + "\n"), summary)
        done = r"Done: 4 ok, 5 skipped, 6 errors, 7 warnings -> C:\out"
        self.assertEqual(
            tia_gui.summary_from_done_line(done),
            "SUMMARY ok=4 skipped=5 error=6 warning=7")
        self.assertIsNone(tia_gui.summary_from_done_line("nothing"))
        converted = tia_gui.convert_result_message(0, tia_gui.extract_stl(blob))
        self.assertIn("STL networks decoded: 2, with warnings: 1", converted)
        self.assertIn("Convert finished.", converted)

    def test_folders_settings_and_defaults(self):
        missing = os.path.join(self.tmp, "new-out")
        self.assertFalse(tia_gui.directory_is_nonempty(missing))
        self.assertIsNone(tia_gui.output_folder_refusal(missing))
        empty = os.path.join(self.tmp, "empty")
        os.makedirs(empty)
        self.assertFalse(tia_gui.directory_is_nonempty(empty))
        marker = os.path.join(empty, "already.txt")
        with open(marker, "w", encoding="utf-8") as handle:
            handle.write("x")
        self.assertTrue(tia_gui.directory_is_nonempty(empty))
        as_file = os.path.join(self.tmp, "not-a-dir")
        with open(as_file, "w", encoding="utf-8") as handle:
            handle.write("x")
        self.assertIn("file", tia_gui.output_folder_refusal(as_file))
        self.assertIn("required", tia_gui.output_folder_refusal("  ").lower())
        self.assertIn("not found", tia_gui.exporter_exe_refusal(os.path.join(self.tmp, "missing.exe")).lower())
        self.assertIsNone(tia_gui.exporter_exe_refusal(marker))
        self.assertIn("not found", tia_gui.project_file_refusal(os.path.join(self.tmp, "missing.ap19")).lower())
        self.assertIn("not found", tia_gui.convert_input_refusal(missing).lower())
        self.assertIsNone(tia_gui.convert_input_refusal(empty))

        opened, err = tia_gui.open_output_folder(os.path.join(self.tmp, "no-such-folder"))
        self.assertFalse(opened)
        self.assertIn("does not exist", err)
        opened, err = tia_gui.open_output_folder("  ")
        self.assertFalse(opened)

        base = os.path.join(self.tmp, "tree")
        os.makedirs(base)
        release = tia_gui.default_exporter_path(base)
        self.assertEqual(
            release,
            os.path.join(base, "exporter", "bin", "Release", "TiaExport.exe"))
        sibling = os.path.join(base, "TiaExport.exe")
        with open(sibling, "w", encoding="utf-8") as handle:
            handle.write("")
        self.assertEqual(tia_gui.default_exporter_path(base), sibling)
        release_dir = os.path.join(base, "exporter", "bin", "Release")
        os.makedirs(release_dir)
        release_exe = os.path.join(release_dir, "TiaExport.exe")
        with open(release_exe, "w", encoding="utf-8") as handle:
            handle.write("")
        self.assertEqual(tia_gui.default_exporter_path(base), release_exe)
        self.assertEqual(tia_gui.default_tia2md_path(base), os.path.join(base, "tia2md.py"))
        self.assertEqual(tia_gui.script_dir(), ROOT)
        self.assertEqual(
            tia_gui.settings_path_for(ROOT),
            os.path.join(ROOT, "tia_gui_settings.json"))

        settings = os.path.join(self.tmp, "tia_gui_settings.json")
        data = {
            "exporter_exe": sibling,
            "project_path": os.path.join(self.tmp, "SampleProject_copy.ap19"),
            "export_out": empty,
            "convert_in": empty,
            "convert_out": os.path.join(self.tmp, "md"),
            "asset_map": os.path.join(self.tmp, "asset_map.yaml"),
            "project_name": "SampleProject",
            "cpu": "PLC_1",
            "catalog_depth": 1,
            "last_export_out": empty,
        }
        tia_gui.save_settings(settings, data)
        loaded = tia_gui.load_settings(settings)
        for key, value in data.items():
            self.assertEqual(loaded[key], value)
        self.assertNotIn("confirm_copy", loaded)
        self.assertEqual(tia_gui.load_settings(os.path.join(self.tmp, "missing.json")), {})
        with open(settings, "w", encoding="utf-8") as handle:
            handle.write("[]")
        self.assertEqual(tia_gui.load_settings(settings), {})
        with open(settings, "w", encoding="utf-8") as handle:
            handle.write("{")
        self.assertEqual(tia_gui.load_settings(settings), {})

        out = os.path.join(self.tmp, "exp")
        os.makedirs(out)
        with open(os.path.join(out, "export_log.txt"), "w", encoding="utf-8") as handle:
            handle.write("x" * 20000)
            handle.write("\nSUMMARY ok=9 skipped=8 error=7 warning=6\n")
        self.assertEqual(
            tia_gui.read_summary_file(out),
            "SUMMARY ok=9 skipped=8 error=7 warning=6")
        self.assertIsNone(tia_gui.read_summary_file(os.path.join(self.tmp, "missing")))

    def test_job_reports_exit_code_1(self):
        out_q = queue.Queue()
        job = tia_gui.ProcessJob()
        code = (
            "import sys\n"
            "sys.stdout.write('SUMMARY ok=2 skipped=1 error=3 warning=4\\n')\n"
            "sys.stderr.write('warning: sample\\n')\n"
            "sys.exit(1)\n"
        )
        job.run([sys.executable, "-c", code], out_q)
        lines = []
        done = None
        while True:
            item = out_q.get(timeout=15)
            if item[0] == "line":
                lines.append(item[2])
            else:
                done = item
                break
        text = "".join(lines)
        self.assertIn("warning: sample", text)
        summary = tia_gui.extract_summary(text)
        self.assertEqual(summary, "SUMMARY ok=2 skipped=1 error=3 warning=4")
        self.assertEqual(done[1], 1)
        self.assertFalse(done[2])
        message = tia_gui.exporter_result_message(done[1], summary, done[2])
        self.assertIn("finished with export errors", message.lower())
        self.assertIn(summary, message)
        self.assertNotIn("crash", message.lower())

    def test_cancel_kills_subprocess(self):
        out_q = queue.Queue()
        job = tia_gui.ProcessJob()
        cmd = [sys.executable, "-c",
               "import sys, time\n"
               "sys.stdout.write('ready\\n')\n"
               "sys.stdout.flush()\n"
               "time.sleep(60)\n"]
        worker = threading.Thread(target=job.run, args=(cmd, out_q))
        worker.start()
        try:
            saw_ready = False
            deadline = time.time() + 15
            while time.time() < deadline and not saw_ready:
                try:
                    item = out_q.get(timeout=0.2)
                except queue.Empty:
                    continue
                if item[0] == "line" and "ready" in item[2]:
                    saw_ready = True
                elif item[0] == "done":
                    break
            self.assertTrue(saw_ready, "child did not start")
            job.cancel()
            worker.join(timeout=15)
            self.assertFalse(worker.is_alive())
            cancelled = False
            deadline = time.time() + 5
            while time.time() < deadline:
                try:
                    item = out_q.get(timeout=0.2)
                except queue.Empty:
                    break
                if item[0] == "done":
                    cancelled = bool(item[2])
                    break
            self.assertTrue(cancelled)
        finally:
            job.cancel()
            worker.join(timeout=5)

    def test_convert_samples_input(self):
        out = os.path.join(self.tmp, "md")
        src = os.path.join(ROOT, "samples", "input")
        script = os.path.join(ROOT, "tia2md.py")
        cmd = tia_gui.build_convert_command(
            sys.executable, script, src, out,
            catalog_depth=1, catalog_full=False, catalog_max_rows=200000,
        )
        self.assertEqual(cmd[0], sys.executable)
        self.assertIn(src, cmd)
        self.assertIn(out, cmd)
        self.assertIn("--catalog-depth", cmd)
        proc = subprocess.run(
            cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            universal_newlines=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        stl = tia_gui.extract_stl(proc.stdout + "\n" + proc.stderr)
        self.assertIsNotNone(stl)
        self.assertRegex(stl, r"STL networks decoded: \d+, with warnings: \d+")
        message = tia_gui.convert_result_message(proc.returncode, stl)
        self.assertIn(stl, message)
        manifest_path = os.path.join(out, "manifest.json")
        self.assertTrue(os.path.isfile(manifest_path))
        self.assertTrue(os.path.isfile(os.path.join(out, "index.md")))
        with open(manifest_path, encoding="utf-8") as handle:
            manifest = json.load(handle)
        match = re.search(r"STL networks decoded: (\d+), with warnings: (\d+)", stl)
        self.assertIsNotNone(match)
        self.assertEqual(int(match.group(1)), manifest["stl_networks"]["decoded"])
        self.assertEqual(int(match.group(2)), manifest["stl_networks"]["with_warnings"])

    def test_source_is_subprocess_only(self):
        path = os.path.join(ROOT, "tia_gui.py")
        with open(path, encoding="utf-8") as handle:
            src = handle.read()
        for banned in ("import tia2md", "from tia2md", "import urllib", "import socket",
                       "import http", "shell=True"):
            self.assertNotIn(banned, src)
        self.assertIn("subprocess.Popen", src)
        self.assertIn("os.startfile", src)
        self.assertIn("--compile", src)
        self.assertIn("--hash-project", src)
        self.assertIn("--no-sources", src)
        self.assertIn("I confirm this is a copy", src)
