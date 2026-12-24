using System;
using System.IO;
using System.Drawing;
using System.Linq;
using System.Threading.Tasks;
using System.Diagnostics;
using System.Windows.Forms;
using System.Collections.Generic;
using Microsoft.Win32;

// "Mio Setup.exe": copies Mio into a folder of this Windows user, prepares its Python environment and creates its
// shortcuts. No script: every step is done here and shown in the window. Only the Microsoft libraries, when they are
// missing, need the permission of Windows (see VisualCpp.cs).
class MioSetup : Form {
    TextBox destination = new TextBox();
    TextBox details = new TextBox();
    Label status = new Label();
    ProgressBar progress = new ProgressBar();
    Button install = new Button();
    Button browse = new Button();
    Button launch = new Button();
    CheckBox desktop = new CheckBox();
    bool busy;
    string installed;
    public MioSetup() {
        Text = "Mio Setup"; Size = new Size(980, 680); MinimumSize = Size;
        StartPosition = FormStartPosition.CenterScreen; BackColor = Color.FromArgb(17,24,39);
        ForeColor = Color.FromArgb(230,235,249); Font = new Font("Segoe UI",10);
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        var layout = new TableLayoutPanel { Dock=DockStyle.Fill, ColumnCount=2, RowCount=1, Padding=new Padding(16) };
        layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,42));
        layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,58)); Controls.Add(layout);
        var left = new Panel { Dock=DockStyle.Fill, Margin=new Padding(0,0,22,0), BackColor=Color.FromArgb(25,34,51) };
        var art = new PictureBox { Dock=DockStyle.Fill, SizeMode=PictureBoxSizeMode.Zoom };
        using(var resource=System.Reflection.Assembly.GetExecutingAssembly().GetManifestResourceStream("MioArtwork"))
        using(var original=Image.FromStream(resource)) art.Image=new Bitmap(original);
        left.Controls.Add(art);
        var brand = new Label { Text="MIO", Font=new Font("Segoe UI",30,FontStyle.Bold), Dock=DockStyle.Top, Height=76, TextAlign=ContentAlignment.MiddleCenter };
        left.Controls.Add(brand); layout.Controls.Add(left,0,0);
        var right = new TableLayoutPanel { Dock=DockStyle.Fill, RowCount=10, ColumnCount=1 };
        right.RowStyles.Add(new RowStyle(SizeType.Absolute,68));
        right.RowStyles.Add(new RowStyle(SizeType.Absolute,85));
        right.RowStyles.Add(new RowStyle(SizeType.Absolute,28));
        right.RowStyles.Add(new RowStyle(SizeType.Absolute,38));
        right.RowStyles.Add(new RowStyle(SizeType.Absolute,35));
        right.RowStyles.Add(new RowStyle(SizeType.Absolute,47));
        right.RowStyles.Add(new RowStyle(SizeType.Absolute,25));
        right.RowStyles.Add(new RowStyle(SizeType.Percent,100));
        right.RowStyles.Add(new RowStyle(SizeType.Absolute,48));
        layout.Controls.Add(right,1,0);
        right.Controls.Add(new Label {Text="Welcome to the Mio chat app", Font=new Font("Segoe UI",20,FontStyle.Bold), Dock=DockStyle.Fill},0,0);
        right.Controls.Add(new Label {Text="Install Mio, its internal modules and speech models.\r\nIncludes the original MeloTTS voices, three voices for the voice changer and MicroBoost. The language model and the camera services are configured separately. Internet is needed. No administrator rights.", Dock=DockStyle.Fill},0,1);
        right.Controls.Add(new Label {Text="Installation folder",Dock=DockStyle.Fill},0,2);
        var pathrow = new TableLayoutPanel {Dock=DockStyle.Fill,ColumnCount=2};
        pathrow.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100)); pathrow.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,85));
        destination.Text=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Mio"); destination.Dock=DockStyle.Fill;
        browse.Text="Browse…"; browse.Dock=DockStyle.Fill;
        browse.ForeColor=Color.White;browse.BackColor=Color.FromArgb(54,78,118);browse.FlatStyle=FlatStyle.Flat;
        browse.Click+=(s,e)=> {using(var dialog=new FolderBrowserDialog()){dialog.Description="Select a new folder or your existing Mio Chat App installation"; dialog.SelectedPath=destination.Text; if(dialog.ShowDialog()==DialogResult.OK) destination.Text=dialog.SelectedPath;}};
        pathrow.Controls.Add(destination,0,0);pathrow.Controls.Add(browse,1,0);right.Controls.Add(pathrow,0,3);
        var shortcutRow=new Panel {Dock=DockStyle.Fill};
        desktop.Text="";desktop.Checked=true;desktop.Dock=DockStyle.Left;desktop.Width=22;
        var shortcutLabel=new Label {Text="Create a desktop shortcut",ForeColor=Color.White,Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleLeft};
        shortcutLabel.Click+=(s,e)=>{if(desktop.Enabled)desktop.Checked=!desktop.Checked;};
        shortcutRow.Controls.Add(shortcutLabel);shortcutRow.Controls.Add(desktop);right.Controls.Add(shortcutRow,0,4);
        status.Text="Select your existing installation folder to update and keep your settings.";status.Dock=DockStyle.Fill;right.Controls.Add(status,0,5);
        progress.Dock=DockStyle.Fill;right.Controls.Add(progress,0,6);
        details.Multiline=true;details.ReadOnly=true;details.ScrollBars=ScrollBars.Vertical;details.Dock=DockStyle.Fill;
        details.BackColor=Color.FromArgb(25,34,51);details.ForeColor=ForeColor;details.BorderStyle=BorderStyle.FixedSingle;details.Font=new Font("Consolas",8);
        right.Controls.Add(details,0,7);
        var buttons=new FlowLayoutPanel {Dock=DockStyle.Fill,FlowDirection=FlowDirection.RightToLeft};
        install.Text="Install Mio";install.Width=125;install.Height=34;install.BackColor=Color.FromArgb(54,78,118);install.FlatStyle=FlatStyle.Flat;
        install.ForeColor=Color.White;
        launch.Text="Close and start Mio";launch.Width=190;launch.Height=34;launch.Enabled=false;launch.Visible=false;launch.FlatStyle=FlatStyle.Flat;
        launch.ForeColor=Color.White;launch.BackColor=Color.FromArgb(54,78,118);
        buttons.Controls.Add(install);buttons.Controls.Add(launch);right.Controls.Add(buttons,0,8);
        install.Click+=async (s,e)=>await Install();
        launch.Click+=(s,e)=>{Process.Start(new ProcessStartInfo(Path.Combine(installed,"Mio.exe")) {WorkingDirectory=installed,UseShellExecute=false});Close();};
        FormClosing+=(s,e)=>{if(busy){e.Cancel=true;MessageBox.Show(this,"Please wait for installation to finish. Dependency installation is still running.","Mio Setup");}};
    }
    void Log(string message) {
        if(IsDisposed || message==null) return;
        if(InvokeRequired){BeginInvoke(new Action<string>(Log),message);return;}
        if(details.TextLength>60000) details.Text=details.Text.Substring(details.TextLength-30000);
        details.AppendText(message+Environment.NewLine);
    }
    void SetProgress(int value) {if(InvokeRequired){BeginInvoke(new Action<int>(SetProgress),value);return;} progress.Value=value;}
    // Checks the chosen folder: a new folder, or an installed copy of Mio to update.
    Installation Choose(string text) {
        string target=Path.GetFullPath(text.Trim());
        EmbeddedPackage.EnsurePresent();
        if(target==Path.GetPathRoot(target)) throw new Exception("Choose a dedicated folder for Mio, not a drive.");
        if(target.Length>120) throw new Exception("Choose a shorter installation path (120 characters maximum).");
        for(var folder=new DirectoryInfo(target);folder!=null;folder=folder.Parent)
            if(folder.Exists && (folder.Attributes & FileAttributes.ReparsePoint)!=0) throw new Exception("Choose a folder without directory links.");
        if(!Directory.Exists(target) || !Directory.EnumerateFileSystemEntries(target).Any()) return new Installation(target);
        if(!Installation.Exists(target)) throw new Exception("This folder already contains files and is not a Mio installation. Choose an empty folder, or the folder where Mio is installed.");
        var existing=Installation.Read(target);
        if(existing.Version=="") throw new Exception("This folder contains Mio 0.1, whose settings are not compatible. Choose another folder: both copies can stay installed.");
        existing.EnsureStopped();
        return existing;
    }
    async Task Install() {
        Installation target;
        try {target=Choose(destination.Text);}
        catch(Exception error){MessageBox.Show(this,error.Message,"Mio Setup",MessageBoxButtons.OK,MessageBoxIcon.Warning);return;}
        busy=true;install.Enabled=browse.Enabled=destination.Enabled=desktop.Enabled=false;
        bool shortcut=desktop.Checked,updating=target.Version!="";
        try {
            status.Text="Copying Mio and its models…";
            await Task.Run(()=>{
                EmbeddedPackage.Extract(target.Root,SetProgress,updating);
                target.Version=EmbeddedPackage.Version;
                Register(target);
            });
            if(VisualCpp.Missing(Environment.SystemDirectory)) {
                status.Text="Installing the Microsoft Visual C++ libraries…";
                if(MessageBox.Show(this,VisualCpp.Question,"Mio Setup",MessageBoxButtons.YesNo,MessageBoxIcon.Question)!=DialogResult.Yes)
                    throw new Exception(VisualCpp.Refused);
                await Task.Run(()=>VisualCpp.Install(target.Root,Log));
            }
            status.Text="Installing the Python environment. This downloads several gigabytes the first time…";
            progress.Style=ProgressBarStyle.Marquee;
            await Task.Run(()=>{
                var python=new PythonEnvironment(target.Root,Log);
                // Same packages as the installed ones: nothing to download again.
                if(!python.Exists || target.Dependencies!=python.Signature()) {
                    target.Dependencies="";target.Save();  // an interrupted installation starts again here
                    python.Install();
                }
                python.Verify();
                target.Dependencies=python.Signature();
                target.Save();
            });
            status.Text="Creating the shortcuts…";
            CreateShortcuts(target,shortcut);
            installed=target.Root;install.Visible=false;launch.Enabled=launch.Visible=true;
            progress.Style=ProgressBarStyle.Blocks;progress.Value=100;
            status.Text="Mio is installed.";Log("Installation complete: "+target.Root);
        } catch(Exception error) {
            progress.Style=ProgressBarStyle.Blocks;install.Enabled=true;
            status.Text="The installation is not finished. Fix the problem, then click Install Mio again.";
            Log(error.ToString());MessageBox.Show(this,error.Message,"Mio Setup",MessageBoxButtons.OK,MessageBoxIcon.Error);
        } finally {busy=false;browse.Enabled=destination.Enabled=desktop.Enabled=true;}
    }
    // Entry in Windows > Installed apps, for this user only.
    static void Register(Installation target) {
        target.Save();
        using(var entry=Registry.CurrentUser.CreateSubKey(@"Software\Microsoft\Windows\CurrentVersion\Uninstall\"+target.RegistryKey)) {
            entry.SetValue("DisplayName","Mio Chat App");entry.SetValue("DisplayVersion",target.Version);
            entry.SetValue("Publisher","Mio Project");entry.SetValue("InstallLocation",target.Root);
            entry.SetValue("DisplayIcon",Path.Combine(target.Root,"Mio.exe"));
            // With an option: Windows hides from the Start menu a shortcut identical to this command.
            entry.SetValue("UninstallString","\""+Path.Combine(target.Root,"Uninstall Mio.exe")+"\" /uninstall");
            entry.SetValue("NoModify",1,RegistryValueKind.DWord);entry.SetValue("NoRepair",1,RegistryValueKind.DWord);
        }
    }
    static void CreateShortcuts(Installation target,bool desktop) {
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        string menu=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs),"Mio");
        Directory.CreateDirectory(menu);
        var wanted=new Dictionary<string,string> {{Path.Combine(menu,"Mio Chat.lnk"),"Mio.exe"},{Path.Combine(menu,"Uninstall Mio.lnk"),"Uninstall Mio.exe"}};
        if(desktop) wanted[Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),"Mio Chat.lnk")]="Mio.exe";
        foreach(var pair in wanted) {
            string path=pair.Key;
            if(File.Exists(path) && !target.Owns(shell,path))  // the shortcut of another copy of Mio stays as it is
                path=Path.Combine(Path.GetDirectoryName(path),Path.GetFileNameWithoutExtension(path)+" ("+new DirectoryInfo(target.Root).Name+").lnk");
            dynamic link=shell.CreateShortcut(path);
            link.TargetPath=Path.Combine(target.Root,pair.Value);link.WorkingDirectory=target.Root;link.Save();
            if(!target.Shortcuts.Contains(path)) target.Shortcuts.Add(path);
        }
        target.Save();
    }
    [STAThread] static void Main(string[] args) {
        if(args.Contains("--verify-package")) {
            try { EmbeddedPackage.Verify(); } catch(Exception error) { Console.Error.WriteLine(error.Message); Environment.ExitCode=1; }
            return;
        }
        Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new MioSetup());
    }
}
