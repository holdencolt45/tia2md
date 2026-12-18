using System;
using System.Collections.Generic;
using System.IO;

namespace TiaExport
{
    internal sealed class Options
    {
        public string ProjectPath;          // .ap19 to open; null = attach to a running TIA instance
        public int? ProcessId;              // choose among several running instances
        public string OutDir = "tia_export";
        public string ApiDir;
        public string ProjectVersion;       // free text, copied into export_info.json
        public bool WithUi;                 // open the .ap19 with the TIA user interface
        public bool Overwrite;              // allow a non-empty output dir
        public bool IncludeSystemBlocks;
        public bool TechnologyObjects = true; // export PlcSoftware.TechnologicalObjectGroup (off: --no-technology-objects)
        public bool Sources = true;         // GenerateSource for SCL blocks
        public bool Hardware = true;
        public bool Compile;                // compile each PLC before export (changes the in-memory project; never saved)
        public int MaxCompileMessages = 500; // cap on logged compiler messages per PLC (--max-compile-messages)
        public bool HashProject;            // record file list + sha256 of the project before open / after close
        public bool Progress;               // emit PROGRESS done total name on stderr per block/tag/type
        public bool Help;

        public static Options Parse(string[] args)
        {
            var o = new Options();
            var q = new Queue<string>(args);
            Func<string, string> next = flag =>
            {
                if (q.Count == 0) throw new ArgumentException(flag + " needs a value");
                return q.Dequeue();
            };
            while (q.Count > 0)
            {
                var a = q.Dequeue();
                switch (a)
                {
                    case "-h": case "--help": case "/?": o.Help = true; break;
                    case "--project": o.ProjectPath = next(a); break;
                    case "--attach": o.ProjectPath = null; break;
                    case "--pid": int pid; if (!int.TryParse(next(a), out pid)) throw new ArgumentException("--pid must be a number"); o.ProcessId = pid; break;
                    case "--out": o.OutDir = next(a); break;
                    case "--api-dir": o.ApiDir = next(a); break;
                    case "--project-version": o.ProjectVersion = next(a); break;
                    case "--with-ui": o.WithUi = true; break;
                    case "--overwrite": o.Overwrite = true; break;
                    case "--include-system-blocks": o.IncludeSystemBlocks = true; break;
                    case "--no-technology-objects": o.TechnologyObjects = false; break;
                    case "--no-sources": o.Sources = false; break;
                    case "--no-hardware": o.Hardware = false; break;
                    case "--compile": o.Compile = true; break;
                    case "--max-compile-messages": int m; if (!int.TryParse(next(a), out m) || m < 0) throw new ArgumentException("--max-compile-messages must be a number >= 0"); o.MaxCompileMessages = m; break;
                    case "--hash-project": o.HashProject = true; break;
                    case "--progress": o.Progress = true; break;
                    default:
                        if (!a.StartsWith("-") && a.EndsWith(".ap19", StringComparison.OrdinalIgnoreCase)) { o.ProjectPath = a; break; }
                        throw new ArgumentException("unknown argument: " + a);
                }
            }
            if (o.ProjectPath != null && !File.Exists(o.ProjectPath))
                throw new ArgumentException("project file not found: " + o.ProjectPath);
            return o;
        }

        public static void PrintUsage()
        {
            Console.WriteLine(@"TiaExport (TIA Portal V19 Openness, read-only)

  TiaExport.exe [<project.ap19> | --project <path.ap19> | --attach] [options]

  No project path      attach to the running TIA Portal instance (use --pid if several)
  --out <dir>          output root (default .\tia_export); must be empty unless --overwrite
  --pid <id>           TIA process id to attach to
  --with-ui            when opening an .ap19, start TIA with its user interface
  --project-version s  free-text project version recorded in export_info.json
  --api-dir <dir>      folder containing Siemens.Engineering.dll
  --include-system-blocks   also export system block groups
  --no-technology-objects   skip technology objects (PID, axes, ...); they are exported by default
  --no-sources         skip GenerateSource (.scl) for SCL blocks
  --no-hardware        skip hardware.json
  --compile            compile each PLC software before export (in-memory only, never saved;
                       affects the open session when attached - see README)
  --max-compile-messages n  cap on compiler messages logged per PLC (default 500)
  --hash-project       record project folder file list + sha256 of the .ap19 in manifest.json
                       (read-only, before open and after close)
  --progress           print PROGRESS <done> <total> <name> on stderr for each block, tag table, and type

Exit codes: 0 ok, 1 finished with item errors (see export_log.json), 2 fatal.");
        }
    }
}
