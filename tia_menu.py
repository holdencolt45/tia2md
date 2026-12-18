#!/usr/bin/env python3
"""tia_menu - numbered terminal menu for TiaExport and tia2md.

Python 3 standard library only. No network modules. Works on Windows
(cmd/PowerShell) and macOS.

Starts the same two programs as tia_gui.py:
  TiaExport.exe             TIA Portal V19 Openness exporter
  python tia2md.py convert  Markdown converter

Last-used paths are stored in tia_menu_settings.json next to this script.
The last run log is tia_menu_last_run.log in the same folder.
"""
from __future__ import print_function

import os
import queue
import re
import subprocess
import sys
import threading
import time

import tia_gui

SETTINGS_FILENAME = "tia_menu_settings.json"
LOG_FILENAME = "tia_menu_last_run.log"
STALL_SECONDS = 60
SPINNER = "|/-\\"

PROGRESS_RE = re.compile(r"^PROGRESS\s+(\d+)\s+(\d+)\s*(.*)$")
DOCS_TAGS_RE = re.compile(
    r"tia2md:\s*(\d+)\s+docs,\s*(\d+)\s+tags", re.IGNORECASE)
WARNING_LINE_RE = re.compile(r"(?i)\b(error|fatal|warning):")
WARNING_ONLY_RE = re.compile(r"(?i)^warning:\s*(.*)$")
ERROR_OR_FATAL_RE = re.compile(r"(?i)\b(error|fatal):")
NETWORK_WARN_RE = re.compile(r"^.+? network \d+:\s*(.*)$")


def script_dir():
    return os.path.dirname(os.path.abspath(__file__))


def settings_path_for(base_dir):
    return os.path.join(base_dir, SETTINGS_FILENAME)


def log_path_for(base_dir):
    return os.path.join(base_dir, LOG_FILENAME)


def strip_path_quotes(text):
    """Strip surrounding quotes from a pasted path."""
    if text is None:
        return ""
    text = str(text).strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        text = text[1:-1].strip()
    return text


def project_is_ap19(path):
    path = tia_gui._blank(path)
    if not path:
        return False
    return path.lower().endswith(".ap19")


def parse_progress_line(line):
    """Return (done, total, name) or None."""
    if not line:
        return None
    text = line.strip()
    match = PROGRESS_RE.match(text)
    if not match:
        return None
    return int(match.group(1)), int(match.group(2)), (match.group(3) or "").strip()


def extract_docs_tags(text):
    """Return 'N docs, M tags' from tia2md summary output, or None."""
    found = DOCS_TAGS_RE.findall(text or "")
    if not found:
        return None
    docs, tags = found[-1]
    return "%s docs, %s tags" % (docs, tags)


def classify_warning_line(line):
    """Group a converter/exporter warning line by kind, without block names."""
    text = (line or "").strip()
    m = WARNING_ONLY_RE.match(text)
    if m:
        text = m.group(1).strip()
    m = NETWORK_WARN_RE.match(text)
    if m:
        text = m.group(1).strip()
    if text.startswith("STL: unrecognised mnemonic"):
        mm = re.search(r"mnemonic '([^']*)'", text)
        return "STL unrecognised mnemonic '%s'" % (mm.group(1) if mm else "?")
    if text.startswith("STL: unmapped absolute address"):
        return "STL unmapped absolute address"
    if text.startswith("STL: undecoded child element(s)"):
        rest = text[len("STL: undecoded child element(s) "):]
        if rest.endswith(" in CALL"):
            rest = rest[:-len(" in CALL")]
        return "STL undecoded child element(s) %s" % rest
    if text.startswith("STL: "):
        # drop trailing unique detail after a common prefix where useful
        return text
    if text.startswith("tag catalog truncated"):
        return "tag catalog truncated"
    if text.startswith("asset_map.yaml:") or text.startswith("asset '"):
        return "asset map"
    if text.startswith("hardware.json:"):
        return "hardware.json"
    if text.startswith("duplicate doc_id"):
        return "duplicate doc_id"
    if ": XML parse error:" in text:
        return "XML parse error"
    if text:
        return text
    return "warning"


def summarize_warning_lines(output_text):
    """Return (total, [(kind, count), ...]) from captured tool output."""
    counts = {}
    order = []
    for raw in (output_text or "").splitlines():
        if not WARNING_ONLY_RE.match(raw.strip()):
            continue
        kind = classify_warning_line(raw)
        if kind not in counts:
            order.append(kind)
        counts[kind] = counts.get(kind, 0) + 1
    return sum(counts.values()), [(k, counts[k]) for k in order]


def format_warning_groups(groups):
    return "\n".join("  %s: %d" % (kind, n) for kind, n in groups)


def count_files_under(root):
    root = tia_gui._blank(root)
    if not root or not os.path.isdir(root):
        return 0
    total = 0
    try:
        for dirpath, _dirnames, filenames in os.walk(root):
            total += len(filenames)
    except OSError:
        return total
    return total


def newest_mtime_under(root):
    """Newest file mtime under root, or None."""
    root = tia_gui._blank(root)
    if not root or not os.path.isdir(root):
        return None
    newest = None
    try:
        for dirpath, _dirnames, filenames in os.walk(root):
            for name in filenames:
                path = os.path.join(dirpath, name)
                try:
                    mtime = os.path.getmtime(path)
                except OSError:
                    continue
                if newest is None or mtime > newest:
                    newest = mtime
    except OSError:
        return newest
    return newest


def format_bar(done, total, width=14):
    if total and total > 0:
        fraction = max(0.0, min(1.0, float(done) / float(total)))
        filled = int(round(fraction * width))
        filled = max(0, min(width, filled))
        bar = "#" * filled + "-" * (width - filled)
        pct = int(round(fraction * 100))
        return "[%s] %d%%" % (bar, pct), "%d/%d" % (done, total)
    bar = "-" * width
    return "[%s] percentage not available" % bar, None


def format_elapsed(seconds):
    seconds = max(0, int(seconds))
    mins, secs = divmod(seconds, 60)
    if mins:
        return "%dm%02ds" % (mins, secs)
    return "%ds" % secs


def format_status_line(step_label, done, total, elapsed, spinner_char,
                       files_written=None, stall_seconds=None, finished=None,
                       warning_count=None):
    bar, counts = format_bar(done, total)
    parts = [step_label, bar]
    if counts:
        parts.append(counts)
    elif files_written is not None:
        parts.append("%d files written" % files_written)
    parts.append(format_elapsed(elapsed))
    if warning_count:
        parts.append("warnings %d" % warning_count)
    if finished is None:
        parts.append(spinner_char)
    else:
        parts.append(finished)
    if stall_seconds is not None and stall_seconds >= STALL_SECONDS and finished is None:
        parts.append("still running, no new output for %ds" % int(stall_seconds))
    return "  ".join(parts)


def prompt_path(label, default=None, input_fn=None):
    input_fn = input_fn or input
    default = strip_path_quotes(default) if default else ""
    if default:
        prompt = "%s [%s]: " % (label, default)
    else:
        prompt = "%s: " % label
    raw = input_fn(prompt)
    text = strip_path_quotes(raw)
    if not text:
        return default
    return text


def prompt_yes_no(question, default_no=True, input_fn=None):
    input_fn = input_fn or input
    suffix = " [y/N]: " if default_no else " [Y/n]: "
    raw = (input_fn(question + suffix) or "").strip().lower()
    if not raw:
        return not default_no
    return raw in ("y", "yes")


def load_menu_settings(base_dir):
    return tia_gui.load_settings(settings_path_for(base_dir))


def save_menu_settings(base_dir, data):
    tia_gui.save_settings(settings_path_for(base_dir), data)


def ensure_exporter_path(settings, base_dir, input_fn=None):
    """Return a usable TiaExport.exe path, asking once if needed."""
    current = strip_path_quotes(settings.get("exporter_exe") or "")
    if not current:
        current = tia_gui.default_exporter_path(base_dir)
    reason = tia_gui.exporter_exe_refusal(current)
    if reason is None:
        settings["exporter_exe"] = current
        return current
    print(reason)
    asked = prompt_path("Path to TiaExport.exe", current, input_fn=input_fn)
    reason = tia_gui.exporter_exe_refusal(asked)
    if reason is not None:
        print(reason)
        return None
    settings["exporter_exe"] = asked
    return asked


def validate_export_paths(project, out_dir, confirm_copy=False):
    """Return an error string, or None if export may proceed."""
    project = strip_path_quotes(project)
    out_dir = strip_path_quotes(out_dir)
    reason = tia_gui.project_file_refusal(project)
    if reason:
        return reason
    if not project_is_ap19(project):
        return "Project path must end in .ap19: %s" % project
    reason = tia_gui.export_refusal(project, confirm_copy)
    if reason:
        return reason
    reason = tia_gui.output_folder_refusal(out_dir)
    if reason:
        return reason
    return None


def validate_convert_paths(in_dir, out_dir):
    in_dir = strip_path_quotes(in_dir)
    out_dir = strip_path_quotes(out_dir)
    reason = tia_gui.convert_input_refusal(in_dir)
    if reason:
        return reason
    reason = tia_gui.output_folder_refusal(out_dir)
    if reason:
        return reason
    return None


class RunResult(object):
    def __init__(self):
        self.returncode = None
        self.cancelled = False
        self.output = ""
        self.error_lines = []
        self.elapsed = 0.0
        self.done = 0
        self.total = 0
        self.warning_count = 0
        self.warning_groups = []


def _write_status(text, stream=None):
    stream = stream or sys.stdout
    stream.write("\r" + text)
    try:
        cols = max(20, os.get_terminal_size().columns)
    except (OSError, AttributeError, ValueError):
        cols = 100
    pad = max(0, cols - len(text) - 1)
    stream.write(" " * pad)
    stream.flush()


def _end_status_line(stream=None):
    stream = stream or sys.stdout
    stream.write("\n")
    stream.flush()


def run_with_progress(cmd, step_label, dest_dir, log_handle=None,
                      kill_fn=None, poll_interval=0.2):
    """Run cmd, update an in-place status line, return RunResult.

    kill_fn(proc) is used on KeyboardInterrupt (defaults to tia_gui.kill_process_tree).
    """
    kill_fn = kill_fn or tia_gui.kill_process_tree
    result = RunResult()
    started = time.time()
    lines = []
    error_lines = []
    warning_count = 0
    done = 0
    total = 0
    last_activity = started
    last_files = count_files_under(dest_dir)
    last_mtime = newest_mtime_under(dest_dir)
    spin_i = 0

    try:
        proc = subprocess.Popen(
            [str(part) for part in cmd],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            bufsize=1,
            encoding=tia_gui._console_encoding(),
            errors="replace",
            shell=False,
            **tia_gui._hidden_window_kwargs())
    except OSError as exc:
        result.returncode = None
        result.output = "error: could not start: %s\n" % exc
        result.error_lines = [result.output.rstrip()]
        result.elapsed = time.time() - started
        return result

    line_q = queue.Queue()

    def pump(stream, which):
        try:
            for line in iter(stream.readline, ""):
                line_q.put((which, line))
        except Exception as exc:
            line_q.put(("stderr", "error: reading %s: %s\n" % (which, exc)))
        finally:
            try:
                stream.close()
            except Exception:
                pass
            line_q.put((which, None))

    readers = [
        threading.Thread(target=pump, args=(proc.stdout, "stdout")),
        threading.Thread(target=pump, args=(proc.stderr, "stderr")),
    ]
    for reader in readers:
        reader.daemon = True
        reader.start()

    finished_streams = set()
    try:
        while len(finished_streams) < 2 or proc.poll() is None or not line_q.empty():
            try:
                which, line = line_q.get(timeout=poll_interval)
            except queue.Empty:
                which, line = None, False  # timeout sentinel

            now = time.time()
            if line is None and which is not None:
                finished_streams.add(which)
            elif line:
                last_activity = now
                lines.append(line)
                if log_handle is not None:
                    log_handle.write(line)
                    log_handle.flush()
                progress = parse_progress_line(line)
                if progress:
                    done, total, _name = progress
                else:
                    text = line.rstrip("\n")
                    if text:
                        if WARNING_ONLY_RE.match(text):
                            warning_count += 1
                        else:
                            # Keep tool messages above the status line.
                            sys.stdout.write("\r" + " " * 80 + "\r")
                            print(text)
                            if ERROR_OR_FATAL_RE.search(text) or text.lower().startswith("fatal"):
                                error_lines.append(text)

            files_now = count_files_under(dest_dir)
            mtime_now = newest_mtime_under(dest_dir)
            if files_now != last_files or (mtime_now and mtime_now != last_mtime):
                last_activity = now
                last_files = files_now
                last_mtime = mtime_now

            stall = now - last_activity
            spin_i = (spin_i + 1) % len(SPINNER)
            status = format_status_line(
                step_label, done, total, now - started, SPINNER[spin_i],
                files_written=files_now if not total else None,
                stall_seconds=stall if stall >= STALL_SECONDS else None,
                warning_count=warning_count)
            _write_status(status)

            if proc.poll() is not None and len(finished_streams) >= 2 and line_q.empty():
                break
    except KeyboardInterrupt:
        kill_fn(proc)
        result.cancelled = True
        try:
            proc.wait(timeout=5)
        except Exception:
            kill_fn(proc)
        for reader in readers:
            reader.join(timeout=1)
        result.returncode = proc.poll()
        result.output = "".join(lines)
        result.error_lines = error_lines[-8:]
        result.elapsed = time.time() - started
        result.done = done
        result.total = total
        result.warning_count, result.warning_groups = summarize_warning_lines(result.output)
        status = format_status_line(
            step_label, done, total, result.elapsed, " ",
            files_written=count_files_under(dest_dir) if not total else None,
            finished="CANCELLED",
            warning_count=result.warning_count)
        _write_status(status)
        _end_status_line()
        return result

    for reader in readers:
        reader.join(timeout=2)
    code = proc.wait()
    result.returncode = code
    result.output = "".join(lines)
    result.error_lines = error_lines[-8:]
    result.elapsed = time.time() - started
    result.done = done
    result.total = total
    result.warning_count, result.warning_groups = summarize_warning_lines(result.output)

    finished = "OK" if code == 0 else "FAILED"
    if result.cancelled:
        finished = "CANCELLED"
    end_total = total
    end_done = total if (code == 0 and total) else done
    status = format_status_line(
        step_label, end_done, end_total, result.elapsed, " ",
        files_written=count_files_under(dest_dir) if not end_total else None,
        finished=finished,
        warning_count=result.warning_count)
    _write_status(status)
    _end_status_line()
    if finished == "FAILED" and result.error_lines:
        print("Last error lines:")
        for err in result.error_lines[-5:]:
            print("  " + err)
    return result


def build_status_block(ok, elapsed, output_path, log_path, output_text="",
                       export_summary=None, docs_tags=None, stl_line=None,
                       cancelled=False, warning_count=None, warning_groups=None):
    if cancelled:
        state = "CANCELLED"
    elif ok:
        state = "OK"
    else:
        state = "FAILED"
    lines = [
        "--------",
        "Status: %s" % state,
        "Elapsed: %s" % format_elapsed(elapsed),
    ]
    summary = export_summary
    if not summary:
        summary = tia_gui.summary_from_done_line(output_text) or tia_gui.extract_summary(output_text)
    if summary:
        lines.append("Export: %s" % summary)
        if warning_count is None:
            match = re.search(r"warning=(\d+)", summary)
            if match:
                warning_count = int(match.group(1))
    if docs_tags is None:
        docs_tags = extract_docs_tags(output_text)
    if docs_tags:
        lines.append("Convert: %s" % docs_tags)
    if stl_line is None:
        stl_line = tia_gui.extract_stl(output_text)
    if stl_line:
        lines.append("STL: %s" % stl_line)
    if warning_groups is None and output_text:
        derived_count, warning_groups = summarize_warning_lines(output_text)
        if warning_count is None:
            warning_count = derived_count
    if warning_count is not None:
        lines.append("Warnings: %s" % warning_count)
        if warning_groups:
            lines.append(format_warning_groups(warning_groups))
        if output_path and (docs_tags or warning_count):
            lines.append("Full warning list: %s (warnings field)" %
                         os.path.join(output_path, "manifest.json"))
    if output_path:
        lines.append("Output: %s" % output_path)
    if log_path:
        lines.append("Log: %s" % log_path)
    lines.append("--------")
    return "\n".join(lines)


def print_last_run(settings):
    last = settings.get("last_run")
    if not isinstance(last, dict) or not last:
        print("No previous run yet.")
        return
    text = last.get("block")
    if text:
        print(text)
        return
    print(build_status_block(
        ok=bool(last.get("ok")),
        elapsed=float(last.get("elapsed") or 0),
        output_path=last.get("output_path"),
        log_path=last.get("log_path"),
        export_summary=last.get("export_summary"),
        docs_tags=last.get("docs_tags"),
        stl_line=last.get("stl_line"),
        cancelled=bool(last.get("cancelled")),
        warning_count=last.get("warning_count"),
        warning_groups=last.get("warning_groups"),
    ))


def _collect_warning_count(summary_text, output_text):
    if summary_text:
        match = re.search(r"warning=(\d+)", summary_text)
        if match:
            return int(match.group(1))
        match = re.search(r"(\d+)\s+warnings", summary_text, re.I)
        if match:
            return int(match.group(1))
    return len(re.findall(r"(?im)^warning:", output_text or ""))


def run_export(settings, base_dir, input_fn=None, step_label="Step 1/1 Export"):
    input_fn = input_fn or input
    exporter = ensure_exporter_path(settings, base_dir, input_fn=input_fn)
    if not exporter:
        return False
    project = prompt_path("Project (.ap19) path", settings.get("project_path"), input_fn=input_fn)
    out_dir = prompt_path("Export output folder", settings.get("export_out"), input_fn=input_fn)

    confirm_copy = False
    if project and not tia_gui.project_path_is_copy(project):
        print('The project path does not look like a copy (no "copy", "copies", or "_r0").')
        if not prompt_yes_no("Confirm this is a project copy and continue?", input_fn=input_fn):
            print("Export cancelled.")
            return False
        confirm_copy = True

    reason = validate_export_paths(project, out_dir, confirm_copy=confirm_copy)
    if reason:
        print(reason)
        return False

    overwrite = False
    if tia_gui.directory_is_nonempty(out_dir):
        if not prompt_yes_no(
                "Output folder is not empty. Overwrite files in it?",
                input_fn=input_fn):
            print("Export cancelled.")
            return False
        overwrite = True

    try:
        cmd = tia_gui.build_exporter_command(
            exporter, project, out_dir, overwrite=overwrite, progress=True)
    except ValueError as exc:
        print(str(exc))
        return False

    settings["exporter_exe"] = exporter
    settings["project_path"] = project
    settings["export_out"] = out_dir
    settings["convert_in"] = out_dir
    save_menu_settings(base_dir, settings)

    log_path = log_path_for(base_dir)
    os.makedirs(out_dir, exist_ok=True)
    print("Running: %s" % tia_gui.format_command(cmd))
    with open(log_path, "w", encoding="utf-8") as log_handle:
        log_handle.write("EXPORT %s\n" % tia_gui.format_command(cmd))
        result = run_with_progress(cmd, step_label, out_dir, log_handle=log_handle)

    summary = (
        tia_gui.summary_from_done_line(result.output)
        or tia_gui.extract_summary(result.output)
        or tia_gui.read_summary_file(out_dir)
    )
    ok = (not result.cancelled) and result.returncode == 0
    block = build_status_block(
        ok=ok,
        elapsed=result.elapsed,
        output_path=out_dir,
        log_path=log_path,
        output_text=result.output,
        export_summary=summary,
        cancelled=result.cancelled,
        warning_count=_collect_warning_count(summary, result.output),
    )
    print(block)
    settings["last_run"] = {
        "ok": ok,
        "cancelled": result.cancelled,
        "elapsed": result.elapsed,
        "output_path": out_dir,
        "log_path": log_path,
        "export_summary": summary,
        "warning_count": _collect_warning_count(summary, result.output),
        "block": block,
    }
    save_menu_settings(base_dir, settings)
    return ok and not result.cancelled


def run_convert(settings, base_dir, input_fn=None, step_label="Step 1/1 Convert",
                in_dir=None, out_dir=None, append_log=False):
    input_fn = input_fn or input
    if in_dir is None:
        default_in = settings.get("convert_in") or settings.get("export_out") or ""
        in_dir = prompt_path("Export folder (converter input)", default_in, input_fn=input_fn)
    if out_dir is None:
        out_dir = prompt_path("Markdown output folder", settings.get("convert_out"), input_fn=input_fn)

    reason = validate_convert_paths(in_dir, out_dir)
    if reason:
        print(reason)
        return False

    if tia_gui.directory_is_nonempty(out_dir):
        if not prompt_yes_no(
                "Output folder is not empty. Continue and overwrite Markdown files?",
                input_fn=input_fn):
            print("Convert cancelled.")
            return False

    tia2md = tia_gui.default_tia2md_path(base_dir)
    try:
        cmd = tia_gui.build_convert_command(
            sys.executable, tia2md, in_dir, out_dir, progress=True)
    except ValueError as exc:
        print(str(exc))
        return False

    settings["convert_in"] = in_dir
    settings["convert_out"] = out_dir
    save_menu_settings(base_dir, settings)

    log_path = log_path_for(base_dir)
    os.makedirs(out_dir, exist_ok=True)
    print("Running: %s" % tia_gui.format_command(cmd))
    mode = "a" if append_log else "w"
    with open(log_path, mode, encoding="utf-8") as log_handle:
        log_handle.write("CONVERT %s\n" % tia_gui.format_command(cmd))
        result = run_with_progress(cmd, step_label, out_dir, log_handle=log_handle)

    docs_tags = extract_docs_tags(result.output)
    stl_line = tia_gui.extract_stl(result.output)
    ok = (not result.cancelled) and result.returncode == 0
    block = build_status_block(
        ok=ok,
        elapsed=result.elapsed,
        output_path=out_dir,
        log_path=log_path,
        output_text=result.output,
        docs_tags=docs_tags,
        stl_line=stl_line,
        cancelled=result.cancelled,
        warning_count=result.warning_count if result.warning_count or result.warning_groups
        else _collect_warning_count(None, result.output),
        warning_groups=result.warning_groups,
    )
    print(block)
    settings["last_run"] = {
        "ok": ok,
        "cancelled": result.cancelled,
        "elapsed": result.elapsed,
        "output_path": out_dir,
        "log_path": log_path,
        "docs_tags": docs_tags,
        "stl_line": stl_line,
        "warning_count": result.warning_count if result.warning_count or result.warning_groups
        else _collect_warning_count(None, result.output),
        "warning_groups": result.warning_groups,
        "block": block,
    }
    save_menu_settings(base_dir, settings)
    return ok and not result.cancelled


def run_both(settings, base_dir, input_fn=None):
    input_fn = input_fn or input
    print("=== Export ===")
    if not run_export(settings, base_dir, input_fn=input_fn, step_label="Step 1/2 Export"):
        return False
    export_out = settings.get("export_out")
    print("=== Convert ===")
    default_out = settings.get("convert_out") or ""
    out_dir = prompt_path("Markdown output folder", default_out, input_fn=input_fn)
    return run_convert(
        settings, base_dir, input_fn=input_fn,
        step_label="Step 2/2 Convert",
        in_dir=export_out, out_dir=out_dir, append_log=True)


def print_menu():
    print()
    print("TIA easy menu")
    print("1) Export TIA project")
    print("2) Convert export to Markdown")
    print("3) Export + Convert")
    print("4) Show last run status")
    print("5) Quit")


def main(argv=None, input_fn=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    input_fn = input_fn or input
    base_dir = script_dir()
    settings = load_menu_settings(base_dir)
    if not settings.get("exporter_exe"):
        settings["exporter_exe"] = tia_gui.default_exporter_path(base_dir)

    while True:
        print_menu()
        try:
            choice = (input_fn("Choose 1-5: ") or "").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            print("Quit.")
            return 0
        if choice == "1":
            try:
                run_export(settings, base_dir, input_fn=input_fn)
            except KeyboardInterrupt:
                print("\nCancelled.")
        elif choice == "2":
            try:
                run_convert(settings, base_dir, input_fn=input_fn)
            except KeyboardInterrupt:
                print("\nCancelled.")
        elif choice == "3":
            try:
                run_both(settings, base_dir, input_fn=input_fn)
            except KeyboardInterrupt:
                print("\nCancelled.")
        elif choice == "4":
            print_last_run(settings)
        elif choice == "5":
            print("Quit.")
            return 0
        else:
            print("Enter a number from 1 to 5.")


if __name__ == "__main__":
    sys.exit(main() or 0)
