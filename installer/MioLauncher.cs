using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

// Mio.exe: opens Mio's window with the Python of this installation. No console, no script, no administrator request.
static class MioLauncher {
    [STAThread]
    static int Main() {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string python = Path.Combine(root, "env", "Scripts", "pythonw.exe");
        string window = Path.Combine(root, "src", "interface", "mio_chat_interface.py");
        if (!File.Exists(python) || !File.Exists(window)) {
            MessageBox.Show("A part of Mio is missing. Run the Mio installer again and choose this folder: your settings are kept.\n\n" + root,
                            "Mio", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return 1;
        }
        try {
            Process.Start(new ProcessStartInfo(python, "\"" + window + "\"") { WorkingDirectory = root, UseShellExecute = false });
            return 0;
        } catch (Exception error) {
            MessageBox.Show(error.Message, "Mio", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
