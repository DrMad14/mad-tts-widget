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
    private static void Main()
    {
        string baseDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        string pyw = Path.Combine(baseDir, ".venv", "Scripts", "pythonw.exe");
        string app = Path.Combine(baseDir, "app.py");
        if (!File.Exists(pyw) || !File.Exists(app))
        {
            return;
        }
        var psi = new ProcessStartInfo
        {
            FileName = pyw,
            Arguments = "\"" + app + "\"",
            WorkingDirectory = baseDir,
            UseShellExecute = false,
            CreateNoWindow = true
        };
        Process.Start(psi);
    }
}
