using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;

[assembly: AssemblyTitle("Mad TTS Widget")]
[assembly: AssemblyDescription("Mad TTS Widget")]
[assembly: AssemblyProduct("Mad TTS Widget")]
[assembly: AssemblyCompany("Mad Software")]
[assembly: AssemblyVersion("3.4.0.0")]

internal static class Program
{
    [STAThread]
    private static int Main(string[] args)
    {
        string baseDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        string pyw = Path.Combine(baseDir, ".venv", "Scripts", "pythonw.exe");
        string py = Path.Combine(baseDir, ".venv", "Scripts", "python.exe");
        string app = Path.Combine(baseDir, "app.py");
        string hook = Path.Combine(baseDir, "stop_hook.py");

        bool isStopHook = false;
        if (args != null)
        {
            foreach (string a in args)
            {
                if (string.Equals(a, "--stop-hook", StringComparison.OrdinalIgnoreCase))
                {
                    isStopHook = true;
                    break;
                }
            }
        }

        if (isStopHook)
        {
            string pyExe = File.Exists(py) ? py : pyw;
            if (!File.Exists(pyExe) || !File.Exists(hook))
            {
                Console.Write("{}");
                return 0;
            }
            var hookPsi = new ProcessStartInfo
            {
                FileName = pyExe,
                Arguments = "\"" + hook + "\"",
                WorkingDirectory = baseDir,
                UseShellExecute = false,
                CreateNoWindow = true
            };
            using (var proc = Process.Start(hookPsi))
            {
                if (proc == null)
                {
                    Console.Write("{}");
                    return 0;
                }
                proc.WaitForExit();
                return proc.ExitCode;
            }
        }

        if (!File.Exists(pyw) || !File.Exists(app))
        {
            return 1;
        }
        string extraArgs = "";
        if (args != null && args.Length > 0)
        {
            extraArgs = " " + string.Join(" ", args);
        }
        var psi = new ProcessStartInfo
        {
            FileName = pyw,
            Arguments = "\"" + app + "\"" + extraArgs,
            WorkingDirectory = baseDir,
            UseShellExecute = false,
            CreateNoWindow = true
        };
        Process.Start(psi);
        return 0;
    }
}
