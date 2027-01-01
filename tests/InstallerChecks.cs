using System;
using System.Threading;

// Runs the installer's own classes without its window, for test_installer.py.
static class InstallerChecks {
    static int Main(string[] arguments) {
        try {
            switch (arguments[0]) {
                case "extract": EmbeddedPackage.Extract(arguments[1], value => { }, arguments[2] == "update"); break;
                case "version": Console.Write(EmbeddedPackage.Version); break;
                case "save":
                    new Installation(arguments[1]) { Version = "0.2", Shortcuts = { "one.lnk" } }.Save();
                    var read = Installation.Read(arguments[1]);
                    Console.Write(read.Version + " " + read.Shortcuts[0] + " " + read.RegistryKey);
                    break;
                case "libraries": Console.Write(VisualCpp.Missing(arguments[1]) ? "missing" : "present"); break;
                case "stopped": Installation.Read(arguments[1]).EnsureStopped(); break;
                case "wait": Console.Write("ready"); Console.Out.Flush(); Thread.Sleep(30000); break;
            }
            return 0;
        } catch (Exception error) { Console.Write(error.Message); return 1; }
    }
}
