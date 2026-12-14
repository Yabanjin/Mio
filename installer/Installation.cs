using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Web.Script.Serialization;

// One installed copy of Mio: its marker file, its running programs and its Windows shortcuts.
// Shared by the installer and the uninstaller.
sealed class Installation {
    const string Product = "Mio.LocalInstaller.v1";
    internal readonly string Root;
    internal List<string> Shortcuts = new List<string>();
    internal string RegistryKey = "";
    internal string Dependencies = "";
    internal string Version = "";  // empty: new installation, or a copy older than 0.2

    internal Installation(string root) { Root = Path.GetFullPath(root).TrimEnd('\\'); RegistryKey = KeyFor(Root); }

    internal string Prefix { get { return Root + Path.DirectorySeparatorChar; } }
    internal static string Marker(string root) { return Path.Combine(root, ".mio-install.json"); }
    internal static bool Exists(string root) { return File.Exists(Marker(root)); }

    internal static Installation Read(string root) {
        var found = new Installation(root);
        if (!Exists(found.Root)) throw new Exception("This folder is not a recognized Mio installation.");
        var data = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(File.ReadAllText(Marker(found.Root)));
        if (Text(data, "Product") != Product ||
            !String.Equals(Path.GetFullPath(Text(data, "InstallRoot")).TrimEnd('\\'), found.Root, StringComparison.OrdinalIgnoreCase))
            throw new Exception("The installation marker does not match this folder.");
        object values;
        if (data.TryGetValue("Shortcuts", out values) && values is System.Collections.IEnumerable)
            found.Shortcuts = ((System.Collections.IEnumerable)values).Cast<object>().Select(v => Convert.ToString(v)).ToList();
        string key = Text(data, "RegistryKey");
        if (key != "") found.RegistryKey = key;
        found.Dependencies = Text(data, "Dependencies");
        found.Version = Text(data, "Version");
        return found;
    }

    internal void Save() {
        var data = new { Product = Product, InstallRoot = Root, Shortcuts = Shortcuts, RegistryKey = RegistryKey, Dependencies = Dependencies, Version = Version };
        File.WriteAllText(Marker(Root), new JavaScriptSerializer().Serialize(data));
    }

    static string Text(Dictionary<string, object> data, string name) {
        object value;
        return data != null && data.TryGetValue(name, out value) && value != null ? Convert.ToString(value) : "";
    }

    static string KeyFor(string root) {
        using (var sha = SHA256.Create())
            return "Mio-" + BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(root.ToLowerInvariant())))
                                        .Replace("-", "").Substring(0, 16).ToLowerInvariant();
    }

    // Programs started from this folder: files in use cannot be replaced or removed.
    internal void EnsureStopped() {
        foreach (var process in Process.GetProcesses()) {
            using (process) {
                string path;
                try { path = process.MainModule.FileName; }
                catch (Exception) { continue; }  // a Windows process this user cannot look at: never one of Mio's
                if (path.StartsWith(Prefix, StringComparison.OrdinalIgnoreCase))
                    throw new Exception("Close Mio first, then try again (" + Path.GetFileName(path) + " is still running).");
            }
        }
    }

    // Never follow a linked folder into another application.
    internal void EnsureNoLinks() {
        var pending = new Queue<string>();
        pending.Enqueue(Root);
        while (pending.Count > 0) {
            string folder = pending.Dequeue();
            if ((File.GetAttributes(folder) & FileAttributes.ReparsePoint) != 0)
                throw new Exception("Linked folder found: " + folder + ". No files were changed.");
            foreach (string child in Directory.GetDirectories(folder)) pending.Enqueue(child);
        }
    }

    // True when this shortcut starts something in this installation.
    internal bool Owns(dynamic shell, string shortcut) {
        dynamic link = shell.CreateShortcut(shortcut);
        return ((string)link.TargetPath + " " + (string)link.Arguments).IndexOf(Prefix, StringComparison.OrdinalIgnoreCase) >= 0;
    }
}
