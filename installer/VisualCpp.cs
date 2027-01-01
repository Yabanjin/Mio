using System;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;

// The Microsoft Visual C++ libraries, needed by the voice, the transcription and the memory. Most computers have them. When
// they are missing or too old, Microsoft's own installer is opened: the user reads its license, accepts it, and Windows
// asks for its permission. Nothing is accepted in the user's place.
static class VisualCpp {
    static readonly Version Oldest = new Version(14, 40);  // programs built with recent tools can stop with an older one
    static readonly string[] Libraries = { "msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll" };

    internal const string Question = "Mio needs the Microsoft Visual C++ libraries. They are missing on this computer, or too old.\n\n" +
        "Microsoft's installer, supplied with Mio, will open. Read its license, accept it if you agree, then click Install: " +
        "Windows will ask for your permission.\n\nOpen it now?";
    internal const string Refused = "Mio cannot run without the Microsoft Visual C++ libraries. Click Install Mio again when you are ready.";

    internal static bool Missing(string folder) {
        foreach (string name in Libraries) {
            string path = Path.Combine(folder, name);
            if (!File.Exists(path)) return true;
            var found = FileVersionInfo.GetVersionInfo(path);
            if (new Version(found.FileMajorPart, found.FileMinorPart) < Oldest) return true;
        }
        return false;
    }

    internal static void Install(string root, Action<string> show) {
        string program = Path.Combine(root, "installer", "redist", "VC_redist.x64.exe");
        show("> VC_redist.x64.exe /install /norestart");
        int code;
        try {
            using (var child = Process.Start(new ProcessStartInfo(program, "/install /norestart") { UseShellExecute = true })) {
                child.WaitForExit();
                code = child.ExitCode;
            }
        } catch (Win32Exception) { throw new Exception(Refused); }  // the permission was refused
        show("Microsoft Visual C++ libraries: code " + code);
        if (Missing(Environment.SystemDirectory))
            throw new Exception(code == 3010 ? "Restart Windows to finish installing the Microsoft Visual C++ libraries, then run this installer again." : Refused);
    }
}
