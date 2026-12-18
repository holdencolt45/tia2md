// All Siemens.Engineering usage lives here. Members marked UNVERIFIED were written from the
// Openness documentation and should be checked against the TIA Portal V19 Siemens.Engineering.dll.
// TiaExport has been tested against TIA Portal V19 Openness. See exporter/README.md.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using Siemens.Engineering;
using Siemens.Engineering.Compiler;
using Siemens.Engineering.HW;
using Siemens.Engineering.HW.Features;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Blocks;
using Siemens.Engineering.SW.ExternalSources;
using Siemens.Engineering.SW.Tags;
using Siemens.Engineering.SW.TechnologicalObjects;
using Siemens.Engineering.SW.Types;

namespace TiaExport
{
    internal sealed class Exporter
    {
        private const string ToolVersion = "TiaExport 0.3.0";
        private const ExportOptions XmlOptions = ExportOptions.WithDefaults | ExportOptions.WithReadOnly;

        private readonly Options _o;
        private ExportLog _log;
        private string _out;
        private readonly List<JObj> _blocks = new List<JObj>();
        private readonly List<JObj> _compile = new List<JObj>();
        private JObj _hashBefore, _hashAfter;
        private string _projectName;
        private int _progressDone;
        private int _progressTotal;

        private sealed class PlcRef
        {
            public Device Device;
            public DeviceItem Item;
            public PlcSoftware Software;
            public string Folder;
        }

        public Exporter(Options o) { _o = o; }

        public int Run()
        {
            _out = Path.GetFullPath(_o.OutDir);
            if (Directory.Exists(_out) && Directory.EnumerateFileSystemEntries(_out).Any() && !_o.Overwrite)
            {
                Console.Error.WriteLine("fatal: output folder is not empty: " + _out + " (use an empty folder or --overwrite)");
                return 2;
            }
            Directory.CreateDirectory(_out);
            _log = new ExportLog(Path.Combine(_out, "export_log.txt"));
            var started = DateTime.UtcNow;

            TiaPortal tia = null;
            Project project = null;
            bool openedByUs = false;
            bool fatal = false;
            try
            {
                if (_o.ProjectPath != null)
                {
                    if (_o.HashProject) _hashBefore = HashProject(_o.ProjectPath, "before_open");
                    _log.Info("Starting TIA Portal (" + (_o.WithUi ? "with" : "without") + " UI) and opening " + _o.ProjectPath);
                    tia = new TiaPortal(_o.WithUi ? TiaPortalMode.WithUserInterface : TiaPortalMode.WithoutUserInterface);
                    // UNVERIFIED for UMAC-protected projects: those need the Open(FileInfo, UmacDelegate) overload.
                    project = tia.Projects.Open(new FileInfo(_o.ProjectPath));
                    openedByUs = true;
                }
                else
                {
                    var procs = TiaPortal.GetProcesses();
                    if (procs.Count == 0) { Console.Error.WriteLine("fatal: no running TIA Portal instance; pass an .ap19 path instead."); return 2; }
                    TiaPortalProcess proc;
                    if (_o.ProcessId.HasValue)
                        proc = procs.FirstOrDefault(p => p.Id == _o.ProcessId.Value);
                    else if (procs.Count == 1)
                        proc = procs[0];
                    else
                    {
                        Console.Error.WriteLine("fatal: several TIA Portal instances are running; choose one with --pid:");
                        foreach (var p in procs)
                            Console.Error.WriteLine("  pid " + p.Id + "  " + (p.ProjectPath != null ? p.ProjectPath.FullName : "(no project)"));
                        return 2;
                    }
                    if (proc == null) { Console.Error.WriteLine("fatal: no TIA Portal process with pid " + _o.ProcessId); return 2; }
                    _log.Info("Attaching to TIA Portal pid " + proc.Id + " (approve the Openness access prompt in TIA if it appears)");
                    tia = proc.Attach();
                    project = tia.Projects.FirstOrDefault();
                    if (project == null) { Console.Error.WriteLine("fatal: the attached TIA instance has no open project."); return 2; }
                    // Attached: the project is already open, so only a single "while_attached" snapshot is possible.
                    if (_o.HashProject && project.Path != null) _hashBefore = HashProject(project.Path.FullName, "while_attached");
                }

                _projectName = project.Name;
                _log.Info("Project: " + project.Name + " (" + (project.Path != null ? project.Path.FullName : "?") + ")");
                var plcs = FindPlcs(project);
                LogDeviceDiscovery(project, plcs);
                if (plcs.Count == 0) _log.Add("warning", null, "project", project.Name, null, "no PlcSoftware found");

                _progressDone = 0;
                _progressTotal = 0;
                if (_o.Progress)
                {
                    foreach (var plc in plcs) _progressTotal += CountPlcItems(plc);
                }

                foreach (var plc in plcs) ExportPlc(plc);

                JObj hw = null;
                if (_o.Hardware)
                {
                    try
                    {
                        hw = BuildHardware(project, plcs);
                        Json.WriteFile(Path.Combine(_out, "hardware.json"), hw);
                        _log.Add("ok", null, "hardware", "hardware.json", "hardware.json", null);
                    }
                    catch (Exception e) { _log.Add("error", null, "hardware", "hardware.json", null, Describe(e)); }
                }

                WriteExportInfo(project, plcs, started);
            }
            catch (Exception e)
            {
                _log.Add("error", null, "fatal", null, null, Describe(e));
                Console.Error.WriteLine("fatal: " + Describe(e));
                fatal = true;
            }
            finally
            {
                // Never Save(): the exporter is read-only. Close only what we opened.
                try { if (openedByUs && project != null) project.Close(); } catch (Exception e) { Console.Error.WriteLine("warning: close failed: " + e.Message); }
                // UNVERIFIED: Dispose() on an attached TiaPortal detaches without closing the user's TIA session.
                try { if (tia != null) tia.Dispose(); } catch (Exception e) { Console.Error.WriteLine("warning: dispose failed: " + e.Message); }
                if (_o.HashProject && openedByUs) _hashAfter = HashProject(_o.ProjectPath, "after_close");
                WriteManifest(started);
            }
            FinishLog(started);
            if (fatal) return 2;
            Console.WriteLine(string.Format("Done: {0} ok, {1} skipped, {2} errors, {3} warnings -> {4}",
                _log.Ok, _log.Skipped, _log.Errors, _log.Warnings, _out));
            return _log.Errors > 0 ? 1 : 0;
        }

        private void FinishLog(DateTime started)
        {
            _log.Save(Path.Combine(_out, "export_log.json"), new JObj()
                .Add2("tool", ToolVersion).Add2("started_utc", Json.Iso(started)).Add2("finished_utc", Json.Iso(DateTime.UtcNow))
                .Add2("ok", _log.Ok).Add2("skipped", _log.Skipped).Add2("errors", _log.Errors).Add2("warnings", _log.Warnings));
        }

        // ------------------------------------------------------------ discovery
        private static IEnumerable<Device> AllDevices(Project project)
        {
            var seen = new HashSet<Device>();
            foreach (Device d in project.Devices) if (seen.Add(d)) yield return d;
            foreach (DeviceUserGroup g in project.DeviceGroups)
                foreach (var d in GroupDevices(g)) if (seen.Add(d)) yield return d;
            // UNVERIFIED: UngroupedDevicesGroup holds unassigned distributed I/O.
            foreach (Device d in project.UngroupedDevicesGroup.Devices) if (seen.Add(d)) yield return d;
        }

        private static IEnumerable<Device> GroupDevices(DeviceUserGroup g)
        {
            foreach (Device d in g.Devices) yield return d;
            foreach (DeviceUserGroup sub in g.Groups)
                foreach (var d in GroupDevices(sub)) yield return d;
        }

        private static IEnumerable<DeviceItem> AllItems(DeviceItemComposition items)
        {
            foreach (DeviceItem i in items)
            {
                yield return i;
                foreach (var c in AllItems(i.DeviceItems)) yield return c;
            }
        }

        private List<PlcRef> FindPlcs(Project project)
        {
            var list = new List<PlcRef>();
            var used = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (var dev in AllDevices(project))
            {
                foreach (var item in AllItems(dev.DeviceItems))
                {
                    SoftwareContainer sc = null;
                    try { sc = item.GetService<SoftwareContainer>(); } catch (Exception) { }
                    var plc = sc == null ? null : sc.Software as PlcSoftware;
                    if (plc == null || list.Any(p => ReferenceEquals(p.Software, plc))) continue;
                    var folder = Safe(plc.Name);
                    var baseName = folder;
                    for (int n = 2; !used.Add(folder); n++) folder = baseName + "_" + n;
                    if (folder != baseName)
                        _log.Add("warning", folder, "plc", plc.Name, null, "duplicate PLC name; exported to folder " + folder);
                    list.Add(new PlcRef { Device = dev, Item = item, Software = plc, Folder = folder });
                }
            }
            return list;
        }

        // --------------------------------------------------------------- export
        private int CountPlcItems(PlcRef p)
        {
            int n = CountBlockGroup(p.Software.BlockGroup);
            if (_o.IncludeSystemBlocks)
            {
                foreach (var sg in p.Software.BlockGroup.SystemBlockGroups)
                {
                    var g = (object)sg as PlcBlockGroup;
                    if (g != null) n += CountBlockGroup(g);
                }
            }
            n += CountTagGroup(p.Software.TagTableGroup);
            n += CountTypeGroup(p.Software.TypeGroup);
            if (_o.TechnologyObjects)
            {
                try { n += CountTechnologicalObjects(p.Software.TechnologicalObjectGroup); }
                catch (Exception) { }
            }
            return n;
        }

        private static int CountBlockGroup(PlcBlockGroup group)
        {
            int n = 0;
            foreach (PlcBlock b in group.Blocks) n++;
            foreach (PlcBlockUserGroup g in group.Groups) n += CountBlockGroup(g);
            return n;
        }

        private static int CountTagGroup(PlcTagTableGroup group)
        {
            int n = 0;
            foreach (PlcTagTable t in group.TagTables) n++;
            foreach (PlcTagTableUserGroup g in group.Groups) n += CountTagGroup(g);
            return n;
        }

        private static int CountTypeGroup(PlcTypeGroup group)
        {
            int n = 0;
            foreach (PlcType t in group.Types) n++;
            foreach (PlcTypeUserGroup g in group.Groups) n += CountTypeGroup(g);
            return n;
        }

        private void EmitProgress(string name)
        {
            if (!_o.Progress) return;
            _progressDone++;
            Console.Error.WriteLine("PROGRESS {0} {1} {2}", _progressDone, _progressTotal, name ?? "");
        }

        private void ExportPlc(PlcRef p)
        {
            _log.Info("== " + p.Folder + " (device " + p.Device.Name + ")");
            var root = Path.Combine(_out, p.Folder);
            if (_o.Compile)
            {
                var entry = new JObj().Add2("cpu", p.Folder).Add2("plc_software", p.Software.Name);
                _compile.Add(entry);
                try
                {
                    var r = p.Software.GetService<ICompilable>().Compile();
                    _log.Add(r.ErrorCount > 0 ? "warning" : "ok", p.Folder, "compile", p.Software.Name, null,
                        "state " + r.State + ", " + r.ErrorCount + " errors, " + r.WarningCount + " warnings");
                    var msgs = new List<JObj>();
                    int total = 0;
                    if (r.Messages != null) WalkCompileMessages(p.Folder, r.Messages, 0, msgs, ref total);
                    bool truncated = total > msgs.Count;
                    if (truncated)
                        _log.Info(p.Folder + ": compile messages truncated, logged " + msgs.Count + " of " + total + " (--max-compile-messages " + _o.MaxCompileMessages + ")");
                    entry.Add2("state", r.State.ToString()).Add2("error_count", r.ErrorCount).Add2("warning_count", r.WarningCount)
                        .Add2("message_total", total).Add2("message_logged", msgs.Count).Add2("truncated", truncated).Add2("messages", msgs);
                }
                catch (Exception e)
                {
                    _log.Add("warning", p.Folder, "compile", p.Software.Name, null, Describe(e));
                    entry.Add2("state", "failed").Add2("exception", Describe(e));
                }
            }
            Try(p.Folder, "blocks", "Program blocks", () => ExportBlockGroup(p, p.Software.BlockGroup, Path.Combine(root, "Program blocks")));
            int systemGroups = CountSystemBlockGroups(p);
            if (_o.IncludeSystemBlocks)
            {
                Try(p.Folder, "blocks", "System blocks", () =>
                {
                    foreach (var sg in p.Software.BlockGroup.SystemBlockGroups)
                    {
                        // UNVERIFIED: PlcSystemBlockGroup derives from PlcBlockGroup.
                        var g = (object)sg as PlcBlockGroup;
                        if (g != null) ExportBlockGroup(p, g, Path.Combine(root, "Program blocks", "System blocks", Safe(g.Name)));
                    }
                });
            }
            else
                _log.Info(p.Folder + ": " + systemGroups + " system block group(s) not exported (--include-system-blocks not given)");
            if (_o.TechnologyObjects)
                Try(p.Folder, "technology-objects", "technology_objects", () => ExportTechnologicalObjects(p, Path.Combine(root, "technology_objects")));
            Try(p.Folder, "tags", "PLC tags", () => ExportTagGroup(p, p.Software.TagTableGroup, Path.Combine(root, "PLC tags")));
            Try(p.Folder, "types", "PLC data types", () => ExportTypeGroup(p, p.Software.TypeGroup, Path.Combine(root, "PLC data types")));
        }

        /// <summary>Depth-first walk of the CompilerResultMessage tree; one log line per message, capped.</summary>
        private void WalkCompileMessages(string cpu, IEnumerable<CompilerResultMessage> messages, int depth, List<JObj> sink, ref int total)
        {
            foreach (CompilerResultMessage m in messages)
            {
                total++;
                if (sink.Count < _o.MaxCompileMessages)
                {
                    var level = Level(m.State);
                    _log.Compile(level, cpu, m.Path, m.Description);
                    sink.Add(new JObj().Add2("level", level).Add2("state", m.State.ToString()).Add2("depth", depth)
                        .Add2("path", m.Path).Add2("description", m.Description)
                        .Add2("error_count", m.ErrorCount).Add2("warning_count", m.WarningCount));
                }
                // Keep walking past the cap so message_total is accurate.
                if (m.Messages != null) WalkCompileMessages(cpu, m.Messages, depth + 1, sink, ref total);
            }
        }

        private static string Level(CompilerResultState s)
        {
            switch (s)
            {
                case CompilerResultState.Error: return "error";
                case CompilerResultState.Warning: return "warning";
                default: return "info";
            }
        }

        private void Block(PlcRef p, PlcBlock b, string kind, string target, string status, string error)
        {
            string lang = null;
            try { lang = b.ProgrammingLanguage.ToString(); } catch (Exception) { }
            string sha = null;
            if (status == "ok") { try { sha = Sha256File(target); } catch (Exception) { } }
            _blocks.Add(new JObj().Add2("cpu", p.Folder).Add2("path", Rel(target)).Add2("name", b.Name).Add2("type", kind)
                .Add2("language", lang).Add2("status", status).Add2("file", status == "ok" ? Rel(target) : null)
                .Add2("sha256", sha).Add2("error", error));
        }

        private void ExportBlockGroup(PlcRef p, PlcBlockGroup group, string dir)
        {
            foreach (PlcBlock b in group.Blocks)
            {
                var kind = b.GetType().Name; // OB, FB, FC, GlobalDB, InstanceDB, ArrayDB
                var target = Path.Combine(dir, Safe(b.Name) + ".xml");
                try
                {
                    if (b.IsKnowHowProtected)
                    {
                        _log.Add("skipped", p.Folder, kind, b.Name, Rel(target), "know-how protected");
                        Block(p, b, kind, target, "skipped", "know-how protected");
                        EmitProgress(Rel(target));
                        continue;
                    }
                    if (!b.IsConsistent)
                    {
                        if (!_o.Compile)
                        {
                            // Openness refuses to export inconsistent blocks; without --compile we do not try.
                            const string why = "block is inconsistent; skipped because compile was off (--compile not given)";
                            _log.Add("skipped", p.Folder, kind, b.Name, Rel(target), why);
                            Block(p, b, kind, target, "skipped", why);
                            EmitProgress(Rel(target));
                            continue;
                        }
                        _log.Add("warning", p.Folder, kind, b.Name, Rel(target), "block still inconsistent after compile; export may fail");
                    }
                    ExportTo(target, fi => b.Export(fi, XmlOptions));
                    _log.Add("ok", p.Folder, kind, b.Name, Rel(target), null);
                    Block(p, b, kind, target, "ok", null);
                    EmitProgress(Rel(target));
                }
                catch (Exception e)
                {
                    _log.Add("error", p.Folder, kind, b.Name, Rel(target), Describe(e));
                    Block(p, b, kind, target, "error", Describe(e));
                    EmitProgress(Rel(target));
                    continue;
                }
                if (_o.Sources) GenerateScl(p, b, dir);
            }
            foreach (PlcBlockUserGroup g in group.Groups)
                ExportBlockGroup(p, g, Path.Combine(dir, Safe(g.Name)));
        }

        // Device / PLC discovery counts (names still appear on the existing "PLC software found" line).
        private void LogDeviceDiscovery(Project project, List<PlcRef> plcs)
        {
            int fromDevices = 0, fromGroups = 0, fromUngrouped = 0, unique = 0;
            try { foreach (Device d in project.Devices) fromDevices++; } catch (Exception) { }
            try { foreach (DeviceUserGroup g in project.DeviceGroups) fromGroups += CountGroupedDevices(g); } catch (Exception) { }
            try { foreach (Device d in project.UngroupedDevicesGroup.Devices) fromUngrouped++; } catch (Exception) { }
            try { foreach (var d in AllDevices(project)) unique++; } catch (Exception) { }
            _log.Info(string.Format("Device discovery: {0} from project.Devices, {1} from DeviceGroups, {2} from UngroupedDevicesGroup ({3} unique)",
                fromDevices, fromGroups, fromUngrouped, unique));
            _log.Info("PLC software found: " + plcs.Count + " (" + string.Join(", ", plcs.Select(p => p.Folder)) + ")");
        }

        private static int CountGroupedDevices(DeviceUserGroup g)
        {
            int n = 0;
            foreach (Device d in g.Devices) n++;
            foreach (DeviceUserGroup sub in g.Groups) n += CountGroupedDevices(sub);
            return n;
        }

        private static int CountSystemBlockGroups(PlcRef p)
        {
            int n = 0;
            try { foreach (var sg in p.Software.BlockGroup.SystemBlockGroups) n++; } catch (Exception) { }
            return n;
        }

        // Technology objects: documented V19/V20 Openness API.
        //   PlcSoftware.TechnologicalObjectGroup (TechnologicalInstanceDBGroup)
        //   .TechnologicalObjects (TechnologicalInstanceDBComposition) and
        //   .Groups (TechnologicalInstanceDBUserGroupComposition), recursively.
        // Docs:
        //   https://docs.tia.siemens.cloud/r/en-us/v20/technology-objects/querying-the-composition-of-technology-objects
        //   https://docs.tia.siemens.cloud/r/en-us/v20/technology-objects/enumerating-technology-object
        //   https://docs.tia.siemens.cloud/r/en-us/v20/technology-objects/enumerating-groups-for-technology-objects
        // Export: TechnologicalInstanceDB.Export(FileInfo, ExportOptions); only consistent TOs;
        // some TO types throw. See "Esportazione di oggetti tecnologici" / English export page.
        // UNVERIFIED against the TIA Portal V19 Siemens.Engineering.dll:
        //   namespace Siemens.Engineering.SW.TechnologicalObjects (documented for V21 as the
        //   home of these types; assumed present in the V19 Engineering.dll);
        //   TechnologicalInstanceDBUserGroup.TechnologicalObjects (objects in a user group;
        //   analogous to PlcBlockUserGroup.Blocks, not shown as a snippet in the group docs).
        private void ExportTechnologicalObjects(PlcRef p, string dir)
        {
            var sys = p.Software.TechnologicalObjectGroup;
            if (sys == null)
            {
                _log.Info(p.Folder + ": no TechnologicalObjectGroup");
                return;
            }
            ExportTechnologicalObjectComposition(p, sys.TechnologicalObjects, sys.Groups, dir);
        }

        private void ExportTechnologicalObjectComposition(PlcRef p,
            TechnologicalInstanceDBComposition objects,
            TechnologicalInstanceDBUserGroupComposition groups,
            string dir)
        {
            if (objects != null)
            {
                foreach (TechnologicalInstanceDB to in objects)
                    ExportOneTechnologicalObject(p, to, dir);
            }
            if (groups != null)
            {
                foreach (TechnologicalInstanceDBUserGroup g in groups)
                    ExportTechnologicalObjectComposition(p, g.TechnologicalObjects, g.Groups,
                        Path.Combine(dir, Safe(g.Name)));
            }
        }

        private void ExportOneTechnologicalObject(PlcRef p, TechnologicalInstanceDB to, string dir)
        {
            var kind = "TechnologicalInstanceDB";
            var name = "?";
            try { kind = to.GetType().Name; } catch (Exception) { }
            try { name = to.Name; } catch (Exception) { }
            var target = Path.Combine(dir, Safe(name) + ".xml");
            try
            {
                bool kh = false, consistent = true;
                try { kh = to.IsKnowHowProtected; } catch (Exception) { }
                if (kh)
                {
                    _log.Add("skipped", p.Folder, kind, name, Rel(target), "know-how protected");
                    EmitProgress(Rel(target));
                    return;
                }
                try { consistent = to.IsConsistent; } catch (Exception) { }
                if (!consistent)
                {
                    if (!_o.Compile)
                    {
                        const string why = "technology object is inconsistent; skipped because compile was off (--compile not given)";
                        _log.Add("skipped", p.Folder, kind, name, Rel(target), why);
                        EmitProgress(Rel(target));
                        return;
                    }
                    _log.Add("warning", p.Folder, kind, name, Rel(target),
                        "technology object still inconsistent after compile; export may fail");
                }
                // Some TO types or versions do not support Export and throw; log and continue.
                ExportTo(target, fi => to.Export(fi, XmlOptions));
                _log.Add("ok", p.Folder, kind, name, Rel(target), null);
                EmitProgress(Rel(target));
            }
            catch (Exception e)
            {
                _log.Add("error", p.Folder, kind, name, Rel(target), Describe(e));
                EmitProgress(Rel(target));
            }
        }

        private static int CountTechnologicalObjects(TechnologicalInstanceDBGroup group)
        {
            if (group == null) return 0;
            return CountTechnologicalObjectComposition(group.TechnologicalObjects, group.Groups);
        }

        private static int CountTechnologicalObjectComposition(
            TechnologicalInstanceDBComposition objects,
            TechnologicalInstanceDBUserGroupComposition groups)
        {
            int n = 0;
            if (objects != null)
                foreach (TechnologicalInstanceDB to in objects) n++;
            if (groups != null)
                foreach (TechnologicalInstanceDBUserGroup g in groups)
                    n += CountTechnologicalObjectComposition(g.TechnologicalObjects, g.Groups);
            return n;
        }

        private void GenerateScl(PlcRef p, PlcBlock b, string blockDir)
        {
            bool isScl;
            try { isScl = b.ProgrammingLanguage == ProgrammingLanguage.SCL; } catch (Exception) { return; }
            if (!isScl) return;
            var programRoot = Path.Combine(_out, p.Folder, "Program blocks");
            var sub = blockDir.Length > programRoot.Length ? blockDir.Substring(programRoot.Length).TrimStart('\\', '/') : "";
            var target = Path.Combine(_out, p.Folder, "External sources", sub, Safe(b.Name) + ".scl");
            try
            {
                // UNVERIFIED: V19 signature GenerateSource(IEnumerable<IGenerateSource>, FileInfo, GenerateOptions)
                // and PlcBlock implementing IGenerateSource.
                var src = (object)b as IGenerateSource;
                if (src == null) { _log.Add("warning", p.Folder, "scl-source", b.Name, Rel(target), "block does not support GenerateSource"); return; }
                ExportTo(target, fi => p.Software.ExternalSourceGroup.GenerateSource(new List<IGenerateSource> { src }, fi, GenerateOptions.None));
                _log.Add("ok", p.Folder, "scl-source", b.Name, Rel(target), null);
            }
            catch (Exception e) { _log.Add("warning", p.Folder, "scl-source", b.Name, Rel(target), Describe(e)); }
        }

        private void ExportTagGroup(PlcRef p, PlcTagTableGroup group, string dir)
        {
            foreach (PlcTagTable t in group.TagTables)
            {
                var target = Path.Combine(dir, Safe(t.Name) + ".xml");
                try
                {
                    // Tag-table export contains the table's tags and user constants (SW.Tags.PlcUserConstant).
                    ExportTo(target, fi => t.Export(fi, XmlOptions));
                    _log.Add("ok", p.Folder, "PlcTagTable", t.Name, Rel(target), null);
                }
                catch (Exception e) { _log.Add("error", p.Folder, "PlcTagTable", t.Name, Rel(target), Describe(e)); }
                EmitProgress(Rel(target));
            }
            foreach (PlcTagTableUserGroup g in group.Groups)
                ExportTagGroup(p, g, Path.Combine(dir, Safe(g.Name)));
        }

        private void ExportTypeGroup(PlcRef p, PlcTypeGroup group, string dir)
        {
            foreach (PlcType t in group.Types)
            {
                var target = Path.Combine(dir, Safe(t.Name) + ".xml");
                try
                {
                    if (t.IsKnowHowProtected)
                    {
                        _log.Add("skipped", p.Folder, "PlcType", t.Name, Rel(target), "know-how protected");
                        EmitProgress(Rel(target));
                        continue;
                    }
                    ExportTo(target, fi => t.Export(fi, XmlOptions));
                    _log.Add("ok", p.Folder, "PlcType", t.Name, Rel(target), null);
                }
                catch (Exception e) { _log.Add("error", p.Folder, "PlcType", t.Name, Rel(target), Describe(e)); }
                EmitProgress(Rel(target));
            }
            foreach (PlcTypeUserGroup g in group.Groups)
                ExportTypeGroup(p, g, Path.Combine(dir, Safe(g.Name)));
        }

        /// <summary>Openness Export/GenerateSource throw if the file exists; only our own target is removed.</summary>
        private static void ExportTo(string target, Action<FileInfo> export)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(target));
            if (File.Exists(target)) File.Delete(target);
            export(new FileInfo(target));
        }

        // ------------------------------------------------------------- hardware
        private JObj BuildHardware(Project project, List<PlcRef> plcs)
        {
            var devices = new List<JObj>();
            foreach (var dev in AllDevices(project))
            {
                var items = new List<JObj>();
                try
                {
                    foreach (var item in AllItems(dev.DeviceItems))
                    {
                        try { items.Add(DescribeItem(item)); }
                        catch (Exception e) { _log.Add("warning", null, "hw-item", dev.Name, null, Describe(e)); }
                    }
                }
                catch (Exception e) { _log.Add("warning", null, "hw-device", dev.Name, null, Describe(e)); }
                devices.Add(new JObj().Add2("name", dev.Name).Add2("type_identifier", Safe(() => dev.TypeIdentifier))
                    .Add2("items", items));
            }
            var plcList = plcs.Select(p => (object)new JObj()
                .Add2("cpu", p.Folder).Add2("plc_software", p.Software.Name).Add2("device", p.Device.Name)
                .Add2("device_item", p.Item.Name).Add2("order_number", Attr(p.Item, "OrderNumber"))
                .Add2("firmware_version", Attr(p.Item, "FirmwareVersion"))).ToList();
            return new JObj().Add2("schema", "tia-export.hardware/1").Add2("project", project.Name)
                .Add2("exported_utc", Json.Iso(DateTime.UtcNow)).Add2("plcs", plcList).Add2("devices", devices);
        }

        private static JObj DescribeItem(DeviceItem item)
        {
            var o = new JObj()
                .Add2("name", item.Name)
                .Add2("type_identifier", Safe(() => item.TypeIdentifier))
                .Add2("classification", Safe(() => item.Classification.ToString()))
                .Add2("position_number", Safe(() => (object)item.PositionNumber))
                .Add2("order_number", Attr(item, "OrderNumber"))
                .Add2("firmware_version", Attr(item, "FirmwareVersion"));
            NetworkInterface ni = null;
            try { ni = item.GetService<NetworkInterface>(); } catch (Exception) { }
            if (ni != null)
            {
                var nodes = new List<JObj>();
                foreach (Node n in ni.Nodes)
                {
                    // UNVERIFIED attribute names: Address, SubnetMask, PnDeviceName, PnDeviceNameAutoGeneration.
                    nodes.Add(new JObj()
                        .Add2("node", n.Name)
                        .Add2("ip", Attr(n, "Address"))
                        .Add2("subnet_mask", Attr(n, "SubnetMask"))
                        .Add2("pn_device_name", Attr(n, "PnDeviceName"))
                        .Add2("pn_device_name_auto", Attr(n, "PnDeviceNameAutoGeneration"))
                        .Add2("subnet", Safe(() => n.ConnectedSubnet == null ? null : n.ConnectedSubnet.Name)));
                }
                var ioSystems = new List<object>();
                try { foreach (IoController c in ni.IoControllers) if (c.IoSystem != null) ioSystems.Add(new JObj().Add2("role", "controller").Add2("io_system", c.IoSystem.Name)); } catch (Exception) { }
                try { foreach (IoConnector c in ni.IoConnectors) if (c.ConnectedToIoSystem != null) ioSystems.Add(new JObj().Add2("role", "device").Add2("io_system", c.ConnectedToIoSystem.Name)); } catch (Exception) { }
                o.Add2("interface_type", Safe(() => ni.InterfaceType.ToString())).Add2("nodes", nodes).Add2("io_systems", ioSystems);
            }
            return o;
        }

        // ------------------------------------------------------------ export_info
        private void WriteExportInfo(Project project, List<PlcRef> plcs, DateTime started)
        {
            var cpus = new JObj();
            foreach (var p in plcs)
                cpus[p.Folder] = new JObj()
                    .Add2("model", Attr(p.Item, "OrderNumber") ?? Safe(() => p.Item.TypeIdentifier))
                    .Add2("device", p.Device.Name).Add2("device_item", p.Item.Name)
                    .Add2("plc_software", p.Software.Name).Add2("firmware_version", Attr(p.Item, "FirmwareVersion"));
            var asm = typeof(TiaPortal).Assembly.GetName().Version;
            object lastMod = AttrRaw(project, "LastModified");
            if (!(lastMod is DateTime) && project.Path != null && project.Path.Exists) lastMod = project.Path.LastWriteTimeUtc;
            var info = new JObj()
                .Add2("project", project.Name)
                .Add2("project_path", project.Path != null ? project.Path.FullName : null)
                .Add2("project_version", _o.ProjectVersion ?? Attr(project, "Version"))
                .Add2("project_author", Attr(project, "Author"))
                .Add2("project_last_modified", lastMod is DateTime ? Json.Iso((DateTime)lastMod) : null)
                .Add2("tia_version", "V" + asm.Major)
                .Add2("openness_assembly_version", asm.ToString())
                .Add2("export_time", Json.Iso(started))
                .Add2("exporter", ToolVersion)
                .Add2("export_options", "WithDefaults|WithReadOnly")
                .Add2("cpus", cpus)
                .Add2("counts", new JObj().Add2("ok", _log.Ok).Add2("skipped", _log.Skipped).Add2("errors", _log.Errors).Add2("warnings", _log.Warnings));
            Json.WriteFile(Path.Combine(_out, "export_info.json"), info);
        }

        // ------------------------------------------------------------- manifest
        private void WriteManifest(DateTime started)
        {
            try
            {
                if (_o.Compile)
                    Json.WriteFile(Path.Combine(_out, "compile_messages.json"), new JObj()
                        .Add2("schema", "tia-export.compile_messages/1").Add2("tool", ToolVersion)
                        .Add2("max_compile_messages", _o.MaxCompileMessages).Add2("plcs", _compile));
                string tiaVersion = null;
                try { tiaVersion = "V" + typeof(TiaPortal).Assembly.GetName().Version.Major; } catch (Exception) { }
                var compile = new JObj().Add2("enabled", _o.Compile);
                if (_o.Compile)
                    compile.Add2("max_messages", _o.MaxCompileMessages).Add2("messages_file", "compile_messages.json")
                        .Add2("plcs", _compile.Select(c => (object)new JObj().Add2("cpu", c["cpu"]).Add2("state", c["state"])
                            .Add2("error_count", c["error_count"]).Add2("warning_count", c["warning_count"])
                            .Add2("message_total", c["message_total"]).Add2("truncated", c["truncated"])).ToList());
                var m = new JObj()
                    .Add2("schema", "tia-export.manifest/1")
                    .Add2("tool_version", ToolVersion)
                    .Add2("tia_version", tiaVersion)
                    .Add2("timestamp", Json.IsoLocal(DateTime.Now))
                    .Add2("started", Json.IsoLocal(started))
                    .Add2("project_name", _projectName) // placeholder: null if the project never opened
                    .Add2("compile", compile)
                    .Add2("blocks", _blocks)
                    .Add2("totals", new JObj()
                        .Add2("blocks", _blocks.Count)
                        .Add2("blocks_ok", _blocks.Count(b => (string)b["status"] == "ok"))
                        .Add2("blocks_skipped", _blocks.Count(b => (string)b["status"] == "skipped"))
                        .Add2("blocks_error", _blocks.Count(b => (string)b["status"] == "error"))
                        .Add2("log_ok", _log.Ok).Add2("log_skipped", _log.Skipped).Add2("log_errors", _log.Errors).Add2("log_warnings", _log.Warnings));
                if (_o.HashProject)
                    m.Add2("project_hash", new JObj().Add2("before", _hashBefore).Add2("after", _hashAfter)
                        .Add2("unchanged", _hashBefore != null && _hashAfter != null
                            ? (object)((string)_hashBefore["tree_sha256"] == (string)_hashAfter["tree_sha256"]) : null));
                Json.WriteFile(Path.Combine(_out, "manifest.json"), m);
            }
            catch (Exception e) { _log.Add("error", null, "manifest", "manifest.json", null, Describe(e)); }
        }

        /// <summary>Read-only: list every file under the project folder (relative path + size) and sha256 the .ap19.
        /// tree_sha256 = sha256 over "relpath\tsize\tsha256\n" lines, sorted ordinally.</summary>
        private JObj HashProject(string ap19, string when)
        {
            try
            {
                var file = Path.GetFullPath(ap19);
                var dir = Path.GetDirectoryName(file);
                var lines = new List<string>();
                var files = new List<object>();
                foreach (var f in Directory.EnumerateFiles(dir, "*", SearchOption.AllDirectories).OrderBy(x => x, StringComparer.Ordinal))
                {
                    var rel = f.Substring(dir.Length).TrimStart('\\', '/').Replace('\\', '/');
                    long size = -1; string h = null;
                    try { size = new FileInfo(f).Length; h = Sha256File(f); } catch (Exception) { h = "unreadable"; }
                    lines.Add(rel + "\t" + size + "\t" + h);
                    files.Add(new JObj().Add2("path", rel).Add2("size", size).Add2("sha256", h));
                }
                string tree;
                using (var sha = SHA256.Create())
                    tree = Hex(sha.ComputeHash(System.Text.Encoding.UTF8.GetBytes(string.Join("\n", lines) + "\n")));
                return new JObj().Add2("when", when).Add2("time", Json.IsoLocal(DateTime.Now))
                    .Add2("project_file", Path.GetFileName(file)).Add2("project_file_sha256", Sha256File(file))
                    .Add2("tree_sha256", tree).Add2("file_count", files.Count).Add2("files", files);
            }
            catch (Exception e)
            {
                _log.Add("warning", null, "project-hash", when, null, Describe(e));
                return new JObj().Add2("when", when).Add2("error", Describe(e));
            }
        }

        private static string Sha256File(string path)
        {
            // FileShare.ReadWrite so a file TIA has open can still be read without disturbing it.
            using (var fs = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
            using (var sha = SHA256.Create())
                return Hex(sha.ComputeHash(fs));
        }

        private static string Hex(byte[] b)
        {
            return BitConverter.ToString(b).Replace("-", "").ToLowerInvariant();
        }

        // -------------------------------------------------------------- helpers
        private void Try(string cpu, string kind, string what, Action a)
        {
            try { a(); }
            catch (Exception e) { _log.Add("error", cpu, kind, what, null, Describe(e)); }
        }

        private static object AttrRaw(IEngineeringObject o, string name)
        {
            try { return o.GetAttribute(name); } catch (Exception) { return null; }
        }

        private static string Attr(IEngineeringObject o, string name)
        {
            var v = AttrRaw(o, name);
            if (v == null) return null;
            if (v is DateTime) return Json.Iso((DateTime)v);
            return Convert.ToString(v, System.Globalization.CultureInfo.InvariantCulture);
        }

        private static T Safe<T>(Func<T> f) where T : class
        {
            try { return f(); } catch (Exception) { return null; }
        }

        private string Rel(string path)
        {
            return path.StartsWith(_out, StringComparison.OrdinalIgnoreCase) ? path.Substring(_out.Length).TrimStart('\\', '/').Replace('\\', '/') : path;
        }

        internal static string Safe(string name)
        {
            if (string.IsNullOrWhiteSpace(name)) return "_";
            var bad = Path.GetInvalidFileNameChars();
            var chars = name.Select(c => bad.Contains(c) || c == '/' || c == '\\' ? '_' : c).ToArray();
            var s = new string(chars).Trim().TrimEnd('.');
            return s.Length == 0 ? "_" : s;
        }

        private static string Describe(Exception e)
        {
            var msg = e.GetType().Name + ": " + e.Message;
            var inner = e.InnerException;
            while (inner != null) { msg += " | " + inner.GetType().Name + ": " + inner.Message; inner = inner.InnerException; }
            return msg.Replace("\r", " ").Replace("\n", " ");
        }
    }
}
