using System;
using System.Collections.Generic;
using System.IO;

namespace TiaExport
{
    internal sealed class ExportLog
    {
        private readonly List<JObj> _entries = new List<JObj>();
        private readonly StreamWriter _text;
        private readonly List<string> _errorLines = new List<string>();
        private readonly string _dir;
        public int Ok, Skipped, Errors, Warnings;

        public ExportLog(string textPath)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(textPath)));
            _dir = Path.GetDirectoryName(Path.GetFullPath(textPath));
            _text = new StreamWriter(textPath, false) { AutoFlush = true };
        }

        public void Add(string status, string cpu, string kind, string item, string path, string message)
        {
            switch (status)
            {
                case "ok": Ok++; break;
                case "skipped": Skipped++; break;
                case "error": Errors++; break;
                default: Warnings++; break;
            }
            var e = new JObj().Add2("time_utc", Json.Iso(DateTime.UtcNow)).Add2("status", status).Add2("cpu", cpu)
                .Add2("kind", kind).Add2("item", item).Add2("path", path).Add2("message", message);
            _entries.Add(e);
            var line = string.Format("{0} [{1,-7}] {2} {3} {4}{5}", DateTime.Now.ToString("HH:mm:ss"), status, cpu ?? "-",
                kind ?? "", item ?? "", string.IsNullOrEmpty(message) ? "" : " :: " + message);
            _text.WriteLine(line);
            if (status == "error") _errorLines.Add(line);
            if (status != "ok") Console.WriteLine(line);
        }

        /// <summary>One compiler message line. Not counted in Ok/Skipped/Errors/Warnings (those count export items);
        /// error-level compiler messages still go to errors.txt.</summary>
        public void Compile(string level, string cpu, string path, string description)
        {
            var line = string.Format("{0} [{1,-7}] {2} compile-msg {3} :: {4}", DateTime.Now.ToString("HH:mm:ss"), level, cpu ?? "-",
                string.IsNullOrEmpty(path) ? "-" : path, OneLine(description));
            _text.WriteLine(line);
            if (level == "error") _errorLines.Add(line);
        }

        internal static string OneLine(string s)
        {
            return (s ?? "").Replace("\r", " ").Replace("\n", " ");
        }

        public void Info(string msg)
        {
            _text.WriteLine(DateTime.Now.ToString("HH:mm:ss") + " [info   ] " + msg);
            Console.WriteLine(msg);
        }

        public void Save(string jsonPath, JObj summary)
        {
            summary["entries"] = _entries;
            Json.WriteFile(jsonPath, summary);
            // Unpadded, grep-friendly totals (the per-line levels above are padded, e.g. "[error  ]").
            _text.WriteLine(string.Format("SUMMARY ok={0} skipped={1} error={2} warning={3}", Ok, Skipped, Errors, Warnings));
            _text.Dispose();
            File.WriteAllLines(Path.Combine(_dir, "errors.txt"), _errorLines);
        }
    }
}
