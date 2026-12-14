using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Win32;

// "Uninstall Mio.exe": shows what will be removed, asks once, then removes this installation and its own shortcuts.
// A program cannot delete itself, so it first continues from a copy placed in the temporary folder.
class MioUninstall : Form {
    readonly Installation installation;
    readonly Label status = new Label();
    readonly ProgressBar progress = new ProgressBar();
    readonly Button remove = new Button();
    readonly Button cancel = new Button();
    bool busy;

    MioUninstall(Installation installation) {
        this.installation = installation;
        Text = "Uninstall Mio"; ClientSize = new Size(620, 300); FormBorderStyle = FormBorderStyle.FixedDialog; MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen; BackColor = Color.FromArgb(17, 24, 39); ForeColor = Color.White;
        Font = new Font("Segoe UI", 10); Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        Add(new Label { Text = "Uninstall Mio", Font = new Font("Segoe UI", 20, FontStyle.Bold) }, 16, 42);
        Add(new Label { Text = "Removes Mio with its settings, memories, voice samples, models and logs.\nOther applications (LM Studio, Mio Avatar, camera software) are kept." }, 64, 46);
        Add(new TextBox { Text = installation.Root, ReadOnly = true, BackColor = Color.FromArgb(25, 34, 51), ForeColor = Color.White }, 120, 26);
        Add(status, 158, 42);
        Add(progress, 204, 18);
        Button(remove, "Uninstall", 480); Button(cancel, "Cancel", 350);
        cancel.Click += (s, e) => Close();
        remove.Click += async (s, e) => await Remove();
        FormClosing += (s, e) => e.Cancel = busy;
    }

    void Add(Control control, int top, int height) { control.SetBounds(20, top, 580, height); Controls.Add(control); }
    void Button(Button button, string text, int left) {
        button.Text = text; button.SetBounds(left, 246, 120, 34); button.FlatStyle = FlatStyle.Flat;
        button.BackColor = Color.FromArgb(54, 78, 118); Controls.Add(button);
    }

    // The marker file goes last: after an interruption (file in use), the uninstaller can start again.
    static void RemoveFolder(string root) {
        string marker = Installation.Marker(root);
        foreach (string file in Directory.EnumerateFiles(root, "*", SearchOption.AllDirectories))
            if ((File.GetAttributes(file) & FileAttributes.ReadOnly) != 0) File.SetAttributes(file, FileAttributes.Normal);
        foreach (string folder in Directory.GetDirectories(root)) Directory.Delete(folder, true);
        foreach (string file in Directory.GetFiles(root))
            if (!String.Equals(file, marker, StringComparison.OrdinalIgnoreCase)) File.Delete(file);
        Directory.Delete(root, true);
    }

    async Task Remove() {
        if (MessageBox.Show(this, "Delete Mio and ALL its local data from:\n" + installation.Root + "\n\nThis cannot be undone.",
                            "Uninstall Mio", MessageBoxButtons.YesNo, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
        busy = true; remove.Enabled = cancel.Enabled = false;
        status.Text = "Removing Mio…"; progress.Style = ProgressBarStyle.Marquee;
        try {
            Type shellType = Type.GetTypeFromProgID("WScript.Shell");
            dynamic shell = Activator.CreateInstance(shellType);
            var shortcuts = installation.Shortcuts.Where(path => File.Exists(path) && installation.Owns(shell, path)).ToList();
            await Task.Run(() => {
                installation.EnsureStopped();
                installation.EnsureNoLinks();
                RemoveFolder(installation.Root);
                foreach (string path in shortcuts) {
                    File.Delete(path);
                    string folder = Path.GetDirectoryName(path);
                    string menu = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "Mio");
                    if (folder.StartsWith(menu, StringComparison.OrdinalIgnoreCase) && Directory.Exists(folder) && !Directory.EnumerateFileSystemEntries(folder).Any())
                        Directory.Delete(folder);
                }
                if (Regex.IsMatch(installation.RegistryKey, "^Mio-[a-f0-9]{16}$"))
                    Registry.CurrentUser.DeleteSubKeyTree(@"Software\Microsoft\Windows\CurrentVersion\Uninstall\" + installation.RegistryKey, false);
            });
            status.Text = "Mio has been removed."; remove.Visible = false; progress.Style = ProgressBarStyle.Blocks; progress.Value = 100;
        } catch (Exception error) {
            status.Text = "Mio was not removed completely. " + error.Message; progress.Style = ProgressBarStyle.Blocks; remove.Enabled = true;
        }
        busy = false; cancel.Enabled = true; cancel.Text = "Close";
    }

    [STAThread]
    static void Main(string[] arguments) {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        try {
            if (arguments.Length == 0 || arguments[0] == "/uninstall") {
                string copy = Path.Combine(Path.GetTempPath(), "Uninstall Mio " + Guid.NewGuid().ToString("N").Substring(0, 8) + ".exe");
                string root = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
                Installation.Read(root);
                File.Copy(Application.ExecutablePath, copy);
                Process.Start(new ProcessStartInfo(copy, "\"" + root + "\"") { WorkingDirectory = Path.GetTempPath(), UseShellExecute = false });
                return;
            }
            var installation = Installation.Read(arguments[0]);
            var special = new[] { Environment.SpecialFolder.UserProfile, Environment.SpecialFolder.LocalApplicationData,
                                  Environment.SpecialFolder.ApplicationData, Environment.SpecialFolder.ProgramFiles, Environment.SpecialFolder.Windows };
            if (installation.Root == Path.GetPathRoot(installation.Root).TrimEnd('\\') ||
                special.Any(folder => String.Equals(Environment.GetFolderPath(folder), installation.Root, StringComparison.OrdinalIgnoreCase)))
                throw new Exception("This is a Windows folder. No files were removed.");
            Application.Run(new MioUninstall(installation));
        } catch (Exception error) {
            MessageBox.Show(error.Message, "Uninstall Mio", MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }
    }
}
