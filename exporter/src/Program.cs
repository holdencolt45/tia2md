// TiaExport - TIA Portal V19 Openness exporter for tia2md (read-only).
// Program.cs must not touch any Siemens.Engineering type: the AssemblyResolve
// handler has to be registered before the JIT compiles a method that uses one.
using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.CompilerServices;
using Microsoft.Win32;

namespace TiaExport
{
    internal static class Program
    {
        internal const string DefaultApiDir = @"C:\Program Files\Siemens\Automation\Portal V19\PublicAPI\V19";
        private static string _apiDir;

        [STAThread]
        private static int Main(string[] args)
        {
            Options opt;
            try { opt = Options.Parse(args); }
            catch (ArgumentException e)
            {
                Console.Error.WriteLine("error: " + e.Message);
                Options.PrintUsage();
                return 2;
            }
            if (opt.Help) { Options.PrintUsage(); return 0; }

            _apiDir = ResolveApiDir(opt.ApiDir);
            Console.WriteLine("Openness API dir: " + _apiDir);
            AppDomain.CurrentDomain.AssemblyResolve += OnAssemblyResolve;
            try
            {
                return Run(opt);
            }
            catch (FileNotFoundException e) when ((e.FileName ?? "").StartsWith("Siemens.Engineering", StringComparison.OrdinalIgnoreCase))
            {
                Console.Error.WriteLine("fatal: could not load " + e.FileName + ". Is TIA Portal V19 + Openness installed? Try --api-dir.");
                return 2;
            }
        }

        [MethodImpl(MethodImplOptions.NoInlining)]
        private static int Run(Options opt)
        {
            return new Exporter(opt).Run();
        }

        /// <summary>--api-dir, then env TIA_OPENNESS_DIR, then the Openness registry key, then the default V19 path.</summary>
        private static string ResolveApiDir(string fromArgs)
        {
            if (!string.IsNullOrEmpty(fromArgs)) return fromArgs;
            var env = Environment.GetEnvironmentVariable("TIA_OPENNESS_DIR");
            if (!string.IsNullOrEmpty(env)) return env;
            try
            {
                // UNVERIFIED: key layout as documented for V15-V18 (HKLM\SOFTWARE\Siemens\Automation\Openness\<ver>\PublicAPI\<asmver>, value "Siemens.Engineering" = full DLL path).
                using (var hklm = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, RegistryView.Registry64))
                using (var api = hklm.OpenSubKey(@"SOFTWARE\Siemens\Automation\Openness\19.0\PublicAPI"))
                {
                    if (api != null)
                    {
                        foreach (var sub in api.GetSubKeyNames().OrderByDescending(s => s))
                        {
                            using (var k = api.OpenSubKey(sub))
                            {
                                var dll = k == null ? null : k.GetValue("Siemens.Engineering") as string;
                                if (!string.IsNullOrEmpty(dll) && File.Exists(dll)) return Path.GetDirectoryName(dll);
                            }
                        }
                    }
                }
            }
            catch (Exception e)
            {
                Console.Error.WriteLine("warning: registry lookup for Openness failed: " + e.Message);
            }
            return DefaultApiDir;
        }

        private static Assembly OnAssemblyResolve(object sender, ResolveEventArgs args)
        {
            var name = new AssemblyName(args.Name).Name;
            if (!name.StartsWith("Siemens.Engineering", StringComparison.OrdinalIgnoreCase)) return null;
            // Some installs place the net48 build in a subfolder; check both.
            foreach (var dir in new[] { _apiDir, Path.Combine(_apiDir, "net48") })
            {
                var path = Path.Combine(dir, name + ".dll");
                if (File.Exists(path)) return Assembly.LoadFrom(path);
            }
            return null;
        }
    }
}
