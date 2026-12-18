#!/usr/bin/env python3
"""tia_gui - offline desktop window for TiaExport and tia2md.

Python 3 and tkinter (standard library only). No packages are installed and
the window makes no network connection.

It starts two existing programs as subprocesses:
  TiaExport.exe             TIA Portal V19 Openness exporter
  python tia2md.py convert  Markdown converter

Command lines are built by the pure functions in this file so tests can run
them without opening a window. Last-used paths are stored in
tia_gui_settings.json next to this script.

The exporter does not save the TIA project. This window does not connect
to a PLC.
"""
import json
import locale
import os
import queue
import re
import subprocess
import sys
import threading

SETTINGS_FILENAME = "tia_gui_settings.json"
# Same defaults as tia2md.py. Kept here so this file does not load that program.
DEFAULT_CATALOG_DEPTH = 1
DEFAULT_CATALOG_MAX_ROWS = 200000

SUMMARY_RE = re.compile(r"SUMMARY ok=\d+ skipped=\d+ error=\d+ warning=\d+")
STL_RE = re.compile(r"STL networks decoded: \d+, with warnings: \d+")
# Exporter.Run writes this to stdout. The SUMMARY line itself goes to export_log.txt.
DONE_RE = re.compile(
    r"Done:\s*(\d+)\s+ok,\s*(\d+)\s+skipped,\s*(\d+)\s+errors,\s*(\d+)\s+warnings"
)


def script_dir():
    return os.path.dirname(os.path.abspath(__file__))


def settings_path_for(base_dir):
    return os.path.join(base_dir, SETTINGS_FILENAME)


def default_tia2md_path(base_dir):
    return os.path.join(base_dir, "tia2md.py")


def default_exporter_path(base_dir):
    """exporter/bin/Release/TiaExport.exe, or TiaExport.exe beside this script.

    The Release path is returned when neither file exists yet, so the field
    shows the conventional location.
    """
    release = os.path.join(base_dir, "exporter", "bin", "Release", "TiaExport.exe")
    sibling = os.path.join(base_dir, "TiaExport.exe")
    if os.path.isfile(release):
        return release
    if os.path.isfile(sibling):
        return sibling
    return release


def _blank(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def coerce_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return False


# Hover help: plain-English text for every option, field and button (both tabs).
TOOLTIPS = {
    # Export tab
    "exporter_exe": "TiaExport.exe, the exporter built from the exporter folder. Browse to pick it.",
    "project_path": "The .ap19 project to export. Use a copy of the project, never the live original.",
    "export_out": "Empty folder where TiaExport writes the XML export, hardware.json and the logs.",
    "compile": "Compile each PLC before exporting so uncompiled or inconsistent blocks export too. "
               "In memory only: the project is never saved.",
    "hash_project": "Record the project folder file list and a SHA-256 of the .ap19 before opening and "
                    "after closing, to prove the export did not change it.",
    "no_sources": "Skip the .scl source files for SCL blocks. The XML export still has the SCL logic. "
                  "Use it to save time and disk space.",
    "include_system_blocks": "Also export system block groups. Use it when the converter reports "
                             "unresolved system or technology block references.",
    "no_technology_objects": "Skip technology objects (PID, axes, ...). They are exported by default.",
    "no_hardware": "Skip hardware.json (devices, modules, IP addresses). The converter then writes no hw.md pages.",
    "with_ui": "Open the project with the TIA Portal window visible. Slower; use it to watch or troubleshoot.",
    "export_overwrite": "Write into an output folder that is not empty, without asking first. "
                        "Leave it off to be asked.",
    "export_project_version": "Optional free text (for example 2026.12-r1) recorded in export_info.json "
                              "and carried into the Markdown.",
    "max_compile_messages": "With --compile: the most compiler messages to log per PLC. Blank = 500.",
    "api_dir": "Folder that contains Siemens.Engineering.dll. Leave blank to let TiaExport find it.",
    "confirm_copy": "Tick to confirm the project is a copy when its path does not contain copy, copies or _r0.",
    "run_export": "Start TiaExport with the options above. Output streams into the log below.",
    "cancel": "Stop the running program (and on Windows the programs it started).",
    "open_export_out": "Open the exporter output folder in the file browser.",
    # Convert tab
    "convert_in": "The folder TiaExport wrote (one subfolder per CPU). Defaults to the last export.",
    "convert_out": "Folder for the Markdown, tag catalog, manifest.json and, with --sqlite, tia2md.db.",
    "project_name": "Optional project name for the Markdown. Blank = the name in export_info.json.",
    "cpu": "Only needed when the export folder is flat (no CPU subfolders): the CPU name to use.",
    "asset_map": "Optional asset_map.yaml that groups blocks and tags into machine/asset pages.",
    "catalog_depth": "How deep the tag catalog lists DB members. 1 = PLC tags and DB top-level members.",
    "catalog_full": "List every struct, UDT and array member in the tag catalog. Can be very large.",
    "sqlite": "Also write tia2md.db: blocks, interfaces, tags and who-reads/writes/calls, for tools "
              "and AI retrieval. Takes longer and needs disk space on a big project.",
    "lean": "Compact Markdown: a summary at the top of each block, no repeated boilerplate or empty "
            "networks, long tables cut short. Same file names and doc_ids. Use it to shrink what an AI reads.",
    "catalog_max_rows": "Safety cap on tag catalog rows. Blank = converter default (200000).",
    "run_convert": "Start the converter with the options above. Output streams into the log below.",
    "open_convert_out": "Open the converter output folder in the file browser.",
}
EXPORT_TOOLTIP_KEYS = ("exporter_exe", "project_path", "export_out", "compile", "hash_project", "no_sources",
                       "include_system_blocks", "no_technology_objects", "no_hardware", "with_ui",
                       "export_overwrite", "export_project_version", "max_compile_messages", "api_dir",
                       "confirm_copy", "run_export", "cancel", "open_export_out")
CONVERT_TOOLTIP_KEYS = ("convert_in", "convert_out", "project_name", "cpu", "asset_map", "catalog_depth",
                        "catalog_full", "sqlite", "lean", "catalog_max_rows", "run_convert", "cancel",
                        "open_convert_out")


class Tooltip(object):
    """Minimal stdlib tooltip: shows text in a small borderless window after a hover delay."""

    def __init__(self, widget, text, tk, delay_ms=500, wraplength=360):
        self.widget, self.text, self.tk = widget, text, tk
        self.delay_ms, self.wraplength = delay_ms, wraplength
        self._after = None
        self.tip = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _event=None):
        self._cancel()
        self._after = self.widget.after(self.delay_ms, self._show)

    def _cancel(self):
        if self._after is not None:
            try:
                self.widget.after_cancel(self._after)
            except Exception:
                pass
            self._after = None

    def _show(self):
        self._after = None
        if self.tip is not None or not self.text:
            return
        x = self.widget.winfo_rootx() + 16
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.tip = tw = self.tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry("+%d+%d" % (x, y))
        self.tk.Label(tw, text=self.text, justify="left", background="#ffffe0", relief="solid",
                      borderwidth=1, wraplength=self.wraplength, padx=6, pady=3).pack()

    def _hide(self, _event=None):
        self._cancel()
        if self.tip is not None:
            try:
                self.tip.destroy()
            except Exception:
                pass
            self.tip = None



def build_exporter_command(exporter, project, out_dir, compile=False, hash_project=False,
                           no_sources=False, overwrite=False, progress=False,
                           include_system_blocks=False, no_technology_objects=False,
                           no_hardware=False, with_ui=False, project_version=None,
                           max_compile_messages=None, api_dir=None):
    """Argument list for TiaExport.exe. Flags match exporter/src/Options.cs.

    Every option defaults to off/blank, which leaves it out of the command so
    TiaExport uses its own default. Attach mode (--attach/--pid) is not offered:
    the GUI always exports a named .ap19 so the copy guard can check the path.
    """
    exporter = _blank(exporter)
    project = _blank(project)
    out_dir = _blank(out_dir)
    if not exporter:
        raise ValueError("TiaExport.exe path is required.")
    if not project:
        raise ValueError("Project path is required.")
    if not out_dir:
        raise ValueError("Output folder is required.")
    cmd = [exporter, project, "--out", out_dir]
    if compile:
        cmd.append("--compile")
    if hash_project:
        cmd.append("--hash-project")
    if no_sources:
        cmd.append("--no-sources")
    if include_system_blocks:
        cmd.append("--include-system-blocks")
    if no_technology_objects:
        cmd.append("--no-technology-objects")
    if no_hardware:
        cmd.append("--no-hardware")
    if with_ui:
        cmd.append("--with-ui")
    project_version = _blank(project_version)
    if project_version:
        cmd.extend(["--project-version", project_version])
    if max_compile_messages is not None and str(max_compile_messages).strip() != "":
        cmd.extend(["--max-compile-messages", str(parse_nonneg_int(max_compile_messages, "--max-compile-messages"))])
    api_dir = _blank(api_dir)
    if api_dir:
        cmd.extend(["--api-dir", api_dir])
    if overwrite:
        cmd.append("--overwrite")
    if progress:
        cmd.append("--progress")
    return cmd


def build_convert_command(python_exe, tia2md, in_dir, out_dir, project=None, cpu=None,
                          asset_map=None, catalog_depth=DEFAULT_CATALOG_DEPTH,
                          catalog_full=False, catalog_max_rows=None, progress=False, sqlite=False,
                          lean=False):
    """Argument list for `python tia2md.py convert`. Blank optional fields are omitted."""
    python_exe = _blank(python_exe)
    tia2md = _blank(tia2md)
    in_dir = _blank(in_dir)
    out_dir = _blank(out_dir)
    if not python_exe:
        raise ValueError("Python executable is required.")
    if not tia2md:
        raise ValueError("tia2md.py path is required.")
    if not in_dir:
        raise ValueError("Export folder is required.")
    if not out_dir:
        raise ValueError("Output folder is required.")
    cmd = [python_exe, tia2md, "convert", "--in", in_dir, "--out", out_dir]
    project = _blank(project)
    cpu = _blank(cpu)
    asset_map = _blank(asset_map)
    if project:
        cmd.extend(["--project", project])
    if cpu:
        cmd.extend(["--cpu", cpu])
    if asset_map:
        cmd.extend(["--asset-map", asset_map])
    if catalog_full:
        cmd.append("--catalog-full")
    else:
        if catalog_depth is None:
            catalog_depth = DEFAULT_CATALOG_DEPTH
        cmd.extend(["--catalog-depth", str(int(catalog_depth))])
    if catalog_max_rows is not None and str(catalog_max_rows).strip() != "":
        cmd.extend(["--catalog-max-rows", str(int(catalog_max_rows))])
    if sqlite:
        cmd.append("--sqlite")
    if lean:
        cmd.append("--lean")
    if progress:
        cmd.append("--progress")
    return cmd


def project_path_is_copy(path):
    """True when the project path contains 'copy', 'copies', or '_r0'.

    The check is case-insensitive and uses the whole path, so both a file name
    and a folder count. 'copies' is its own marker: the letters 'copy' are not
    a substring of 'copies'.
    """
    text = str(path or "").lower()
    return "copy" in text or "copies" in text or "_r0" in text


def export_refusal(project_path, confirm_copy):
    """None when the exporter may start. Otherwise a reason to refuse.

    A path with neither marker is refused unless the operator ticks
    "I confirm this is a copy". An empty path is refused either way.
    """
    path = _blank(project_path)
    if not path:
        return "Project path is required."
    if confirm_copy or project_path_is_copy(path):
        return None
    return ("Refusing to export: the project path has neither \"copy\", \"copies\", nor \"_r0\". "
            "Point at a project copy, or tick \"I confirm this is a copy\".")


def exporter_exe_refusal(path):
    path = _blank(path)
    if not path:
        return "TiaExport.exe path is required."
    if not os.path.isfile(path):
        return "TiaExport.exe was not found: %s" % path
    return None


def project_file_refusal(path):
    path = _blank(path)
    if not path:
        return "Project path is required."
    if not os.path.isfile(path):
        return "Project file not found: %s" % path
    return None


def output_folder_refusal(path):
    path = _blank(path)
    if not path:
        return "Output folder is required."
    if os.path.isfile(path):
        return "Output path is a file, not a folder: %s" % path
    return None


def convert_input_refusal(path):
    path = _blank(path)
    if not path:
        return "Export folder is required."
    if not os.path.isdir(path):
        return "Export folder was not found: %s" % path
    return None


def directory_is_nonempty(path):
    path = _blank(path)
    if not path or not os.path.isdir(path):
        return False
    try:
        with os.scandir(path) as entries:
            return next(entries, None) is not None
    except OSError:
        return False


def parse_nonneg_int(value, label):
    text = str(value).strip()
    if not text:
        raise ValueError("%s is required." % label)
    try:
        number = int(text)
    except ValueError:
        raise ValueError("%s must be an integer." % label)
    if number < 0:
        raise ValueError("%s must be >= 0." % label)
    return number


def optional_nonneg_int(value, label):
    if value is None or str(value).strip() == "":
        return None
    return parse_nonneg_int(value, label)


def extract_summary(text):
    found = SUMMARY_RE.findall(text or "")
    return found[-1] if found else None


def extract_stl(text):
    found = STL_RE.findall(text or "")
    return found[-1] if found else None


def summary_from_done_line(text):
    """Build a SUMMARY line from the exporter's stdout Done: line."""
    found = list(DONE_RE.finditer(text or ""))
    if not found:
        return None
    match = found[-1]
    return "SUMMARY ok=%s skipped=%s error=%s warning=%s" % (
        match.group(1), match.group(2), match.group(3), match.group(4))


def read_summary_file(out_dir):
    """Last SUMMARY line from <out>/export_log.txt, or None.

    ExportLog.Save writes SUMMARY to that file. It is not printed on stdout.
    """
    path = os.path.join(out_dir or "", "export_log.txt")
    try:
        with open(path, "rb") as handle:
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            handle.seek(max(0, size - 16384))
            raw = handle.read()
    except OSError:
        return None
    found = SUMMARY_RE.findall(raw.decode("utf-8", "replace"))
    return found[-1] if found else None


def exporter_result_message(returncode, summary, cancelled=False):
    """Status text for a finished exporter process.

    Exit code 1 means the run finished with export errors. It is not a crash.
    """
    if cancelled:
        msg = "Cancelled."
    elif returncode == 0:
        msg = "Export finished."
    elif returncode == 1:
        msg = "Finished with export errors."
    elif returncode == 2:
        msg = "Export failed (fatal)."
    elif returncode is None:
        msg = "Export could not start."
    else:
        msg = "Export failed (exit %s)." % returncode
    if summary:
        msg = "%s %s" % (msg, summary)
    return msg


def convert_result_message(returncode, stl_line, cancelled=False):
    if cancelled:
        msg = "Cancelled."
    elif returncode == 0:
        msg = "Convert finished."
    elif returncode is None:
        msg = "Convert could not start."
    else:
        msg = "Convert failed (exit %s)." % returncode
    if stl_line:
        msg = "%s %s" % (msg, stl_line)
    return msg


def format_command(cmd):
    return subprocess.list2cmdline([str(part) for part in cmd])


def open_output_folder(path):
    """Open a folder in the file manager. os.startfile on Windows."""
    path = _blank(path)
    if not path:
        return False, "No output folder is set."
    path = os.path.abspath(path)
    if not os.path.isdir(path):
        return False, "Folder does not exist: %s" % path
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # noqa: Windows only
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except OSError as exc:
        return False, "Could not open folder: %s" % exc
    return True, ""


def load_settings(path):
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return data


def save_settings(path, data):
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    temporary = path + ".tmp"
    try:
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
            handle.write("\n")
        os.replace(temporary, path)
    except Exception:
        try:
            os.remove(temporary)
        except OSError:
            pass
        raise


def _console_encoding():
    return locale.getpreferredencoding(False) or "utf-8"


def _hidden_window_kwargs():
    if not sys.platform.startswith("win"):
        return {}
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if not flags:
        return {}
    return {"creationflags": flags}


def kill_process_tree(proc):
    """Stop proc. On Windows, also stop children (the TIA instance it opened)."""
    if proc is None or proc.poll() is not None:
        return
    if sys.platform.startswith("win"):
        try:
            subprocess.call(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                **_hidden_window_kwargs())
        except OSError:
            pass
    try:
        if proc.poll() is None:
            proc.kill()
    except OSError:
        pass


class ProcessJob(object):
    """One subprocess, with lines posted to a queue. Safe to call off the UI thread."""

    def __init__(self):
        self._proc = None
        self._lock = threading.Lock()
        self._cancel = False

    def cancel(self):
        with self._lock:
            self._cancel = True
            proc = self._proc
        kill_process_tree(proc)

    def run(self, cmd, out_q):
        """Run cmd. Queue items are ("line", stream, text) and ("done", code, cancelled)."""
        queued_done = False
        try:
            queued_done = self._run(cmd, out_q)
        except Exception as exc:
            with self._lock:
                self._proc = None
                self._cancel = False
            if not queued_done:
                out_q.put(("line", "stderr", "error: %s\n" % exc))
                out_q.put(("done", None, False))

    def _run(self, cmd, out_q):
        if not isinstance(cmd, (list, tuple)) or not cmd:
            with self._lock:
                self._cancel = False
                self._proc = None
            out_q.put(("line", "stderr", "error: command must be an argument list\n"))
            out_q.put(("done", None, False))
            return True
        cmd = [str(part) for part in cmd]
        with self._lock:
            if self._cancel:
                self._cancel = False
                self._proc = None
                out_q.put(("done", None, True))
                return True
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                stdin=subprocess.DEVNULL,
                bufsize=1,
                encoding=_console_encoding(),
                errors="replace",
                shell=False,
                **_hidden_window_kwargs())
        except OSError as exc:
            with self._lock:
                self._cancel = False
                self._proc = None
            out_q.put(("line", "stderr", "error: could not start: %s\n" % exc))
            out_q.put(("done", None, False))
            return True
        with self._lock:
            self._proc = proc
            cancel_now = self._cancel
        if cancel_now:
            kill_process_tree(proc)

        def pump(stream, which):
            try:
                for line in iter(stream.readline, ""):
                    out_q.put(("line", which, line))
            except Exception as exc:
                out_q.put(("line", "stderr", "error: reading %s: %s\n" % (which, exc)))
            finally:
                try:
                    stream.close()
                except Exception:
                    pass

        readers = [
            threading.Thread(target=pump, args=(proc.stdout, "stdout")),
            threading.Thread(target=pump, args=(proc.stderr, "stderr")),
        ]
        for reader in readers:
            reader.daemon = True
            reader.start()
        code = proc.wait()
        for reader in readers:
            reader.join()
        with self._lock:
            was_cancelled = self._cancel
            self._proc = None
            self._cancel = False
        out_q.put(("done", code, was_cancelled))
        return True


class App(object):
    def __init__(self, root, tk, ttk, filedialog, messagebox, scrolledtext,
                 settings_file=None, base_dir=None):
        self.root = root
        self.tk = tk
        self.ttk = ttk
        self.filedialog = filedialog
        self.messagebox = messagebox
        self.scrolledtext = scrolledtext
        self.base_dir = base_dir or script_dir()
        self.settings_file = settings_file or settings_path_for(self.base_dir)
        self.tia2md = default_tia2md_path(self.base_dir)
        self.q = queue.Queue()
        self.job = ProcessJob()
        self.running = False
        self._kind = None
        self._summary = None
        self._stl = None
        self._run_lines = []
        self._last_export_out = ""

        root.title("tia2md")
        root.geometry("900x680")
        root.minsize(760, 560)

        self.status_var = tk.StringVar(master=root, value="Ready.")
        ttk.Label(root, textvariable=self.status_var, relief="sunken", anchor="w",
                  padding=(6, 3)).pack(side="bottom", fill="x")

        top = ttk.Frame(root, padding=8)
        top.pack(side="top", fill="both", expand=True)
        ttk.Label(
            top,
            wraplength=860,
            text=("Local files only. The exporter does not save the TIA project, "
                  "and this window does not connect to a PLC."),
        ).pack(anchor="w")

        self.tooltip_keys = {}
        self.nb = ttk.Notebook(top)
        self.nb.pack(fill="x", pady=(6, 6))
        self._build_export_tab()
        self._build_convert_tab()

        log_frame = ttk.LabelFrame(top, text="Log", padding=4)
        log_frame.pack(fill="both", expand=True)
        self.log = scrolledtext.ScrolledText(log_frame, height=14, wrap="word",
                                              font="TkFixedFont")
        self.log.pack(fill="both", expand=True)
        self.log.tag_configure("err", foreground="#9b1c1c")

        self._load()
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        root.after(100, self._poll)

    def _tip(self, widget, key):
        """Attach the hover tooltip TOOLTIPS[key] to widget; returns the widget."""
        Tooltip(widget, TOOLTIPS[key], self.tk)
        self.tooltip_keys.setdefault(key, []).append(widget)
        return widget

    def _check(self, parent, text, variable, key, command=None, padx=(0, 14)):
        kw = {"text": text, "variable": variable}
        if command is not None:
            kw["command"] = command
        w = self._tip(self.ttk.Checkbutton(parent, **kw), key)
        w.pack(side="left", padx=padx)
        return w

    def _build_export_tab(self):
        tab = self.ttk.Frame(self.nb, padding=8)
        tab.columnconfigure(1, weight=1)
        self.nb.add(tab, text="Export")
        self.exporter_exe = self.tk.StringVar(master=self.root, value=default_exporter_path(self.base_dir))
        self.project_path = self.tk.StringVar(master=self.root)
        self.export_out = self.tk.StringVar(master=self.root)
        self.compile = self.tk.BooleanVar(master=self.root, value=False)
        self.hash_project = self.tk.BooleanVar(master=self.root, value=False)
        self.no_sources = self.tk.BooleanVar(master=self.root, value=False)
        self.include_system_blocks = self.tk.BooleanVar(master=self.root, value=False)
        self.no_technology_objects = self.tk.BooleanVar(master=self.root, value=False)
        self.no_hardware = self.tk.BooleanVar(master=self.root, value=False)
        self.with_ui = self.tk.BooleanVar(master=self.root, value=False)
        self.export_overwrite = self.tk.BooleanVar(master=self.root, value=False)
        self.export_project_version = self.tk.StringVar(master=self.root)
        self.max_compile_messages = self.tk.StringVar(master=self.root)
        self.api_dir = self.tk.StringVar(master=self.root)
        self.confirm_copy = self.tk.BooleanVar(master=self.root, value=False)

        self._path_row(tab, 0, "TiaExport.exe", self.exporter_exe, self._browse_exe, "exporter_exe")
        self._path_row(tab, 1, "Project (.ap19)", self.project_path, self._browse_project, "project_path")
        self._path_row(tab, 2, "Output folder", self.export_out,
                       lambda: self._browse_dir(self.export_out, "Exporter output folder"), "export_out")

        flags = self.ttk.Frame(tab)
        flags.grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 2))
        self._check(flags, "--compile", self.compile, "compile")
        self._check(flags, "--hash-project", self.hash_project, "hash_project")
        self._check(flags, "--no-sources", self.no_sources, "no_sources", padx=0)

        flags2 = self.ttk.Frame(tab)
        flags2.grid(row=4, column=0, columnspan=3, sticky="w", pady=2)
        self._check(flags2, "--include-system-blocks", self.include_system_blocks, "include_system_blocks")
        self._check(flags2, "--no-technology-objects", self.no_technology_objects, "no_technology_objects")
        self._check(flags2, "--no-hardware", self.no_hardware, "no_hardware", padx=0)

        flags3 = self.ttk.Frame(tab)
        flags3.grid(row=5, column=0, columnspan=3, sticky="w", pady=2)
        self._check(flags3, "--with-ui (open TIA with its window)", self.with_ui, "with_ui")
        self._check(flags3, "--overwrite (allow a non-empty output folder)", self.export_overwrite,
                    "export_overwrite", padx=0)

        values = self.ttk.Frame(tab)
        values.grid(row=6, column=0, columnspan=3, sticky="w", pady=(4, 2))
        self._tip(self.ttk.Label(values, text="--project-version"), "export_project_version").pack(side="left")
        self._tip(self.ttk.Entry(values, textvariable=self.export_project_version, width=18),
                  "export_project_version").pack(side="left", padx=(6, 14))
        self._tip(self.ttk.Label(values, text="--max-compile-messages"), "max_compile_messages").pack(side="left")
        self._tip(self.ttk.Entry(values, textvariable=self.max_compile_messages, width=8),
                  "max_compile_messages").pack(side="left", padx=6)

        self._path_row(tab, 7, "--api-dir", self.api_dir,
                       lambda: self._browse_dir(self.api_dir, "Folder with Siemens.Engineering.dll"), "api_dir")

        self._tip(self.ttk.Checkbutton(
            tab, text="I confirm this is a copy", variable=self.confirm_copy,
        ), "confirm_copy").grid(row=8, column=0, columnspan=3, sticky="w", pady=(4, 2))
        self.ttk.Label(
            tab, wraplength=820,
            text=("Export starts when the project path contains \"copy\", \"copies\", or \"_r0\" "
                  "(any case), or when the box above is ticked. "
                  "--compile changes the project in memory only and does not save it. "
                  "Blank fields use the exporter defaults (max compile messages 500). "
                  "Hover over any option for a short explanation."),
        ).grid(row=9, column=0, columnspan=3, sticky="w", pady=(0, 6))

        bar = self.ttk.Frame(tab)
        bar.grid(row=10, column=0, columnspan=3, sticky="w")
        self.export_run = self._tip(self.ttk.Button(bar, text="Run export", command=self._run_export), "run_export")
        self.export_run.pack(side="left")
        self.export_cancel = self._tip(
            self.ttk.Button(bar, text="Cancel", command=self._cancel, state="disabled"), "cancel")
        self.export_cancel.pack(side="left", padx=6)
        self._tip(self.ttk.Button(bar, text="Open output folder",
                                  command=lambda: self._open_out("export")), "open_export_out").pack(side="left")

    def _build_convert_tab(self):
        tab = self.ttk.Frame(self.nb, padding=8)
        tab.columnconfigure(1, weight=1)
        self.nb.add(tab, text="Convert")
        self.convert_in = self.tk.StringVar(master=self.root)
        self.convert_out = self.tk.StringVar(master=self.root)
        self.project_name = self.tk.StringVar(master=self.root)
        self.cpu = self.tk.StringVar(master=self.root)
        self.asset_map = self.tk.StringVar(master=self.root)
        self.catalog_depth = self.tk.StringVar(master=self.root, value=str(DEFAULT_CATALOG_DEPTH))
        self.catalog_full = self.tk.BooleanVar(master=self.root, value=False)
        self.write_sqlite = self.tk.BooleanVar(master=self.root, value=False)
        self.lean = self.tk.BooleanVar(master=self.root, value=False)
        self.catalog_max_rows = self.tk.StringVar(master=self.root, value=str(DEFAULT_CATALOG_MAX_ROWS))

        self._path_row(tab, 0, "Export folder (--in)", self.convert_in,
                       lambda: self._browse_dir(self.convert_in, "Export folder"), "convert_in")
        self._path_row(tab, 1, "Output folder (--out)", self.convert_out,
                       lambda: self._browse_dir(self.convert_out, "Markdown output folder"), "convert_out")
        self._path_row(tab, 2, "--project", self.project_name, None, "project_name")
        self._path_row(tab, 3, "--cpu", self.cpu, None, "cpu")
        self._path_row(tab, 4, "--asset-map", self.asset_map, self._browse_asset_map, "asset_map")

        depth_row = self.ttk.Frame(tab)
        depth_row.grid(row=5, column=0, columnspan=3, sticky="w", pady=(6, 2))
        self._tip(self.ttk.Label(depth_row, text="--catalog-depth"), "catalog_depth").pack(side="left")
        self.depth_spin = self._tip(self.ttk.Spinbox(
            depth_row, from_=0, to=64, width=6, textvariable=self.catalog_depth), "catalog_depth")
        self.depth_spin.pack(side="left", padx=6)
        self._check(depth_row, "--catalog-full", self.catalog_full, "catalog_full",
                    command=self._toggle_depth, padx=(12, 0))

        out_row = self.ttk.Frame(tab)
        out_row.grid(row=6, column=0, columnspan=3, sticky="w", pady=2)
        self._check(out_row, "--sqlite (also write tia2md.db)", self.write_sqlite, "sqlite")
        self._check(out_row, "--lean (compact Markdown)", self.lean, "lean", padx=0)

        self._tip(self.ttk.Label(tab, text="--catalog-max-rows"), "catalog_max_rows").grid(
            row=7, column=0, sticky="w", pady=3)
        self._tip(self.ttk.Entry(tab, textvariable=self.catalog_max_rows, width=14), "catalog_max_rows").grid(
            row=7, column=1, sticky="w", pady=3)
        self.ttk.Label(
            tab, wraplength=820,
            text=("Export folder defaults to the last exporter output. "
                  "Depth 1 is the compact catalog (PLC tags and DB top-level members). "
                  "Leave max rows blank to use the converter default. "
                  "Hover over any option for a short explanation."),
        ).grid(row=8, column=0, columnspan=3, sticky="w", pady=(0, 6))

        bar = self.ttk.Frame(tab)
        bar.grid(row=9, column=0, columnspan=3, sticky="w")
        self.convert_run = self._tip(self.ttk.Button(bar, text="Run convert", command=self._run_convert),
                                     "run_convert")
        self.convert_run.pack(side="left")
        self.convert_cancel = self._tip(
            self.ttk.Button(bar, text="Cancel", command=self._cancel, state="disabled"), "cancel")
        self.convert_cancel.pack(side="left", padx=6)
        self._tip(self.ttk.Button(bar, text="Open output folder",
                                  command=lambda: self._open_out("convert")), "open_convert_out").pack(side="left")

    def _path_row(self, parent, row, label, variable, browse_cmd, key=None):
        lab = self.ttk.Label(parent, text=label)
        lab.grid(row=row, column=0, sticky="w", padx=(0, 6), pady=3)
        entry = self.ttk.Entry(parent, textvariable=variable)
        entry.grid(row=row, column=1, sticky="ew", pady=3)
        btn = None
        if browse_cmd is not None:
            btn = self.ttk.Button(parent, text="Browse...", command=browse_cmd)
            btn.grid(row=row, column=2, padx=(6, 0), pady=3)
        if key is not None:
            self._tip(lab, key)
            self._tip(entry, key)
            if btn is not None:
                self._tip(btn, key)
        return entry

    def _initial_dir(self, path):
        path = _blank(path)
        if path and os.path.isdir(path):
            return path
        if path:
            parent = os.path.dirname(path)
            if parent and os.path.isdir(parent):
                return parent
        return self.base_dir

    def _browse_exe(self):
        path = self.filedialog.askopenfilename(
            title="TiaExport.exe",
            initialdir=self._initial_dir(self.exporter_exe.get()),
            filetypes=[("Executable", "*.exe"), ("All files", "*.*")],
        )
        if path:
            self.exporter_exe.set(path)

    def _browse_project(self):
        path = self.filedialog.askopenfilename(
            title="TIA project copy (.ap19)",
            initialdir=self._initial_dir(self.project_path.get()),
            filetypes=[("TIA Portal V19 project", "*.ap19"), ("All files", "*.*")],
        )
        if path:
            self.project_path.set(path)

    def _browse_asset_map(self):
        path = self.filedialog.askopenfilename(
            title="asset_map.yaml",
            initialdir=self._initial_dir(self.asset_map.get()),
            filetypes=[("YAML", "*.yaml *.yml"), ("All files", "*.*")],
        )
        if path:
            self.asset_map.set(path)

    def _browse_dir(self, variable, title):
        path = self.filedialog.askdirectory(title=title, initialdir=self._initial_dir(variable.get()))
        if path:
            variable.set(path)

    def _toggle_depth(self):
        state = "disabled" if self.catalog_full.get() else "normal"
        self.depth_spin.configure(state=state)

    def _load(self):
        data = load_settings(self.settings_file)
        exe = _blank(data.get("exporter_exe")) or default_exporter_path(self.base_dir)
        self.exporter_exe.set(exe)
        self.project_path.set(data.get("project_path") or "")
        self.export_out.set(data.get("export_out") or "")
        self.compile.set(coerce_bool(data.get("compile")))
        self.hash_project.set(coerce_bool(data.get("hash_project")))
        self.no_sources.set(coerce_bool(data.get("no_sources")))
        self.include_system_blocks.set(coerce_bool(data.get("include_system_blocks")))
        self.no_technology_objects.set(coerce_bool(data.get("no_technology_objects")))
        self.no_hardware.set(coerce_bool(data.get("no_hardware")))
        self.with_ui.set(coerce_bool(data.get("with_ui")))
        self.export_overwrite.set(coerce_bool(data.get("export_overwrite")))
        self.export_project_version.set(data.get("export_project_version") or "")
        mcm = data.get("max_compile_messages")
        self.max_compile_messages.set("" if mcm is None else str(mcm))
        self.api_dir.set(data.get("api_dir") or "")
        # The confirm tick is a fresh choice every time the window opens.
        self.confirm_copy.set(False)
        self._last_export_out = _blank(data.get("last_export_out")) or ""
        convert_in = _blank(data.get("convert_in")) or ""
        if not convert_in:
            convert_in = self._last_export_out
        self.convert_in.set(convert_in)
        self.convert_out.set(data.get("convert_out") or "")
        self.project_name.set(data.get("project_name") or "")
        self.cpu.set(data.get("cpu") or "")
        self.asset_map.set(data.get("asset_map") or "")
        depth = data.get("catalog_depth", DEFAULT_CATALOG_DEPTH)
        self.catalog_depth.set(str(DEFAULT_CATALOG_DEPTH if depth is None or depth == "" else depth))
        self.catalog_full.set(coerce_bool(data.get("catalog_full")))
        self.write_sqlite.set(coerce_bool(data.get("sqlite")))
        self.lean.set(coerce_bool(data.get("lean")))
        rows = data.get("catalog_max_rows", DEFAULT_CATALOG_MAX_ROWS)
        self.catalog_max_rows.set("" if rows is None else str(rows))
        self._toggle_depth()

    def _collect_settings(self):
        return {
            "exporter_exe": self.exporter_exe.get().strip(),
            "project_path": self.project_path.get().strip(),
            "export_out": self.export_out.get().strip(),
            "compile": bool(self.compile.get()),
            "hash_project": bool(self.hash_project.get()),
            "no_sources": bool(self.no_sources.get()),
            "include_system_blocks": bool(self.include_system_blocks.get()),
            "no_technology_objects": bool(self.no_technology_objects.get()),
            "no_hardware": bool(self.no_hardware.get()),
            "with_ui": bool(self.with_ui.get()),
            "export_overwrite": bool(self.export_overwrite.get()),
            "export_project_version": self.export_project_version.get().strip(),
            "max_compile_messages": self.max_compile_messages.get().strip(),
            "api_dir": self.api_dir.get().strip(),
            "last_export_out": self._last_export_out or "",
            "convert_in": self.convert_in.get().strip(),
            "convert_out": self.convert_out.get().strip(),
            "project_name": self.project_name.get().strip(),
            "cpu": self.cpu.get().strip(),
            "asset_map": self.asset_map.get().strip(),
            "catalog_depth": self.catalog_depth.get().strip() or str(DEFAULT_CATALOG_DEPTH),
            "catalog_full": bool(self.catalog_full.get()),
            "sqlite": bool(self.write_sqlite.get()),
            "lean": bool(self.lean.get()),
            "catalog_max_rows": self.catalog_max_rows.get().strip(),
        }

    def _save(self):
        try:
            save_settings(self.settings_file, self._collect_settings())
        except OSError as exc:
            try:
                self._append_log("warning: could not save settings: %s\n" % exc, "stderr")
            except Exception:
                pass

    def _append_log(self, text, stream):
        if not text:
            return
        if stream == "stderr":
            self.log.insert("end", text, ("err",))
        else:
            self.log.insert("end", text)
        self.log.see("end")

    def _refuse(self, message, dialog=True):
        self.status_var.set(message)
        self._append_log(message + "\n", "stderr")
        if dialog:
            self.messagebox.showwarning("tia2md", message, parent=self.root)

    def _set_busy(self, busy):
        run_state = "disabled" if busy else "normal"
        cancel_state = "normal" if busy else "disabled"
        self.export_run.configure(state=run_state)
        self.convert_run.configure(state=run_state)
        self.export_cancel.configure(state=cancel_state)
        self.convert_cancel.configure(state=cancel_state)

    def _start(self, kind, cmd):
        self._kind = kind
        self._summary = None
        self._stl = None
        self._run_lines = []
        self.running = True
        self._set_busy(True)
        self._append_log("\n$ %s\n" % format_command(cmd), "stdout")
        self.status_var.set("Running %s..." % kind)
        self._save()
        worker = threading.Thread(target=self.job.run, args=(cmd, self.q))
        worker.daemon = True
        worker.start()

    def _run_export(self):
        if self.running:
            return
        project = self.project_path.get()
        out = self.export_out.get()
        exe = self.exporter_exe.get()
        reason = export_refusal(project, bool(self.confirm_copy.get()))
        if reason is None:
            reason = exporter_exe_refusal(exe)
        if reason is None:
            reason = project_file_refusal(project)
        if reason is None:
            reason = output_folder_refusal(out)
        max_msgs = None
        if reason is None:
            try:
                max_msgs = optional_nonneg_int(self.max_compile_messages.get(), "--max-compile-messages")
            except ValueError as exc:
                reason = str(exc)
        if reason:
            self._refuse(reason)
            return
        overwrite = bool(self.export_overwrite.get())
        if not overwrite and directory_is_nonempty(out):
            allowed = self.messagebox.askyesno(
                "Output folder is not empty",
                "The output folder is not empty:\n%s\n\n"
                "Continue and pass --overwrite? TiaExport will write into that folder. "
                "It does not save the TIA project." % out.strip(),
                parent=self.root, icon="warning")
            if not allowed:
                self._refuse("Not started. The output folder is not empty.", dialog=False)
                return
            overwrite = True
        try:
            cmd = build_exporter_command(
                exe, project, out,
                compile=bool(self.compile.get()),
                hash_project=bool(self.hash_project.get()),
                no_sources=bool(self.no_sources.get()),
                overwrite=overwrite,
                include_system_blocks=bool(self.include_system_blocks.get()),
                no_technology_objects=bool(self.no_technology_objects.get()),
                no_hardware=bool(self.no_hardware.get()),
                with_ui=bool(self.with_ui.get()),
                project_version=self.export_project_version.get(),
                max_compile_messages=max_msgs,
                api_dir=self.api_dir.get())
        except ValueError as exc:
            self._refuse(str(exc))
            return
        self._start("export", cmd)

    def _run_convert(self):
        if self.running:
            return
        src = self.convert_in.get()
        out = self.convert_out.get()
        reason = convert_input_refusal(src)
        if reason is None:
            reason = output_folder_refusal(out)
        if reason is None and not os.path.isfile(self.tia2md):
            reason = "tia2md.py was not found: %s" % self.tia2md
        full = bool(self.catalog_full.get())
        depth = DEFAULT_CATALOG_DEPTH
        max_rows = None
        if reason is None and not full:
            try:
                depth = parse_nonneg_int(self.catalog_depth.get(), "--catalog-depth")
            except ValueError as exc:
                reason = str(exc)
        if reason is None:
            try:
                max_rows = optional_nonneg_int(self.catalog_max_rows.get(), "--catalog-max-rows")
            except ValueError as exc:
                reason = str(exc)
        if reason:
            self._refuse(reason)
            return
        if directory_is_nonempty(out):
            allowed = self.messagebox.askyesno(
                "Output folder is not empty",
                "The output folder is not empty:\n%s\n\n"
                "Continue? The converter may overwrite files in that folder." % out.strip(),
                parent=self.root, icon="warning")
            if not allowed:
                self._refuse("Not started. The output folder is not empty.", dialog=False)
                return
        try:
            cmd = build_convert_command(
                sys.executable, self.tia2md, src, out,
                project=self.project_name.get(),
                cpu=self.cpu.get(),
                asset_map=self.asset_map.get(),
                catalog_depth=depth,
                catalog_full=full,
                catalog_max_rows=max_rows,
                sqlite=bool(self.write_sqlite.get()),
                lean=bool(self.lean.get()))
        except ValueError as exc:
            self._refuse(str(exc))
            return
        self._start("convert", cmd)

    def _cancel(self):
        if not self.running:
            return
        self._append_log("Cancel requested.\n", "stdout")
        self.status_var.set("Cancelling...")
        self.job.cancel()

    def _open_out(self, which):
        path = self.export_out.get() if which == "export" else self.convert_out.get()
        ok, err = open_output_folder(path)
        if not ok:
            self._refuse(err)

    def _note_export_output(self, out):
        previous = self._last_export_out
        self._last_export_out = out
        current = self.convert_in.get().strip()
        if not current or (previous and current == previous):
            self.convert_in.set(out)

    def _finish(self, code, cancelled):
        self.running = False
        self._set_busy(False)
        if self._kind == "export":
            summary = self._summary
            if not summary and not cancelled:
                summary = read_summary_file(self.export_out.get().strip())
                if summary:
                    self._append_log(summary + "\n", "stdout")
            if not summary and not cancelled:
                summary = summary_from_done_line("".join(self._run_lines))
            self._summary = summary
            message = exporter_result_message(code, summary, cancelled)
            if not cancelled and code in (0, 1):
                noted = self.export_out.get().strip()
                if noted:
                    self._note_export_output(noted)
        else:
            message = convert_result_message(code, self._stl, cancelled)
        self._append_log(message + "\n", "stdout")
        self.status_var.set(message)
        self._save()

    def _handle(self, item):
        if item[0] == "line":
            _which, line = item[1], item[2]
            self._run_lines.append(line)
            self._append_log(line, item[1])
            if self._kind == "export":
                found = extract_summary(line)
                if found:
                    self._summary = found
                    self.status_var.set(found)
            elif self._kind == "convert":
                found = extract_stl(line)
                if found:
                    self._stl = found
                    self.status_var.set(found)
        elif item[0] == "done":
            self._finish(item[1], item[2])

    def _poll(self):
        try:
            if not self.root.winfo_exists():
                return
        except Exception:
            return
        try:
            while True:
                self._handle(self.q.get_nowait())
        except queue.Empty:
            pass
        try:
            self.root.after(100, self._poll)
        except Exception:
            return

    def _on_close(self):
        if self.running:
            if not self.messagebox.askyesno(
                    "Quit", "A tool is still running. Stop it and quit?", parent=self.root):
                return
            self.job.cancel()
        self._save()
        self.root.destroy()


def main():
    import tkinter as tk
    from tkinter import filedialog, messagebox, scrolledtext, ttk
    root = tk.Tk()
    App(root, tk, ttk, filedialog, messagebox, scrolledtext)
    root.mainloop()


if __name__ == "__main__":
    main()
