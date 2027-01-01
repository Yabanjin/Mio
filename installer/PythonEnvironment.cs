using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;

// Creates the Python environment shared by every module of Mio. Every step and its output go to the installer window
// and to data\logs\installation.log. Nothing asks for administrator rights: Python is installed for this user only.
sealed class PythonEnvironment {
    const string Check = "import sys,struct,tkinter; assert sys.version_info[:2]==(3,11) and struct.calcsize('P')==8";
    const string Torch = "torch==2.8.0+cu126 torchaudio==2.8.0+cu126";
    const string TorchIndex = "https://download.pytorch.org/whl/cu126";
    const string Tools = "pip setuptools==80.9.0 wheel";         // MeloTTS still imports pkg_resources, removed later
    const string WithoutDependencies = "faster-whisper==1.2.1";  // it would install the CPU onnxruntime over the GPU one
    // Used to pronounce English. Otherwise the first English sentence would look for them on the Internet by itself.
    const string EnglishData = "averaged_perceptron_tagger averaged_perceptron_tagger_eng cmudict";
    const string DownloadData = "import nltk, sys; [nltk.download(name, download_dir=sys.argv[1], raise_on_error=True) for name in sys.argv[2:]]";
    readonly string root, python, log;
    readonly Action<string> show;

    internal PythonEnvironment(string root, Action<string> show) {
        this.root = root;
        this.show = show;
        python = Path.Combine(root, "env", "Scripts", "python.exe");
        log = Path.Combine(root, "data", "logs", "installation.log");
        Directory.CreateDirectory(Path.GetDirectoryName(log));
    }

    internal bool Exists { get { return File.Exists(python); } }

    // Changes when the packages to install change: an update then installs them again, otherwise it keeps them.
    internal string Signature() {
        using (var sha = SHA256.Create()) {
            string text = File.ReadAllText(Path.Combine(root, "requirements-unified.txt")) + Torch + Tools + WithoutDependencies + EnglishData;
            return BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(text))).Replace("-", "").ToLowerInvariant();
        }
    }

    internal void Install() {
        if (!Exists) {
            string source = FindPython() ?? InstallPython();
            Run("Python 3.11 (64 bits, with Tkinter) is required.", source, "-c \"" + Check + "\"");
            Run("Could not create the Python environment.", source, "-m venv \"" + Path.Combine(root, "env") + "\"");
        }
        Run("The environment must use Python 3.11 (64 bits, with Tkinter).", python, "-c \"" + Check + "\"");
        Pip("install --upgrade " + Tools);
        Pip("install --index-url " + TorchIndex + " " + Torch);
        Pip("install -r \"" + Path.Combine(root, "requirements-unified.txt") + "\"");
        Pip("install --no-deps " + WithoutDependencies);
        Run("The English pronunciation data could not be installed. Check the internet connection, then run the installer again.", python,
            "-c \"" + DownloadData + "\" \"" + Path.Combine(root, "env", "nltk_data") + "\" " + EnglishData);
        string vendor = Path.Combine(root, "vendor", "MeloTTS");
        if (!File.Exists(Path.Combine(vendor, "melo", "api.py"))) throw new Exception("MeloTTS is missing from " + vendor + ".");
        File.WriteAllText(Path.Combine(root, "env", "Lib", "site-packages", "mio_melotts_vendor.pth"), vendor, new UTF8Encoding(false));
    }

    internal void Verify() {
        Run("Some components are missing or incompatible. See data\\logs\\installation-check.json.", python,
            "\"" + Path.Combine(root, "scripts", "check_installation.py") + "\"");
    }

    void Pip(string arguments) { Run("A package could not be installed. Check the internet connection, then run the installer again.", python, "-m pip " + arguments); }

    string FindPython() {
        var known = new[] {
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"Programs\Python\Python311\python.exe"),
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), @"Python311\python.exe") };
        string found = known.FirstOrDefault(File.Exists);
        if (found != null) return found;
        try {  // the Python launcher knows the other places
            string last = null;
            if (Execute("py.exe", "-3.11 -c \"import sys; print(sys.executable)\"", line => last = line) == 0 && last != null && File.Exists(last.Trim()))
                return last.Trim();
        } catch (System.ComponentModel.Win32Exception) { }  // no launcher on this computer
        return null;
    }

    string InstallPython() {
        Report("Installing Python 3.11 for this Windows user…");
        const string missing = "Install Python 3.11 (64 bits) from python.org, then run this installer again.";
        try {
            if (Execute("winget.exe", "install --id Python.Python.3.11 --exact --scope user --silent --accept-package-agreements --accept-source-agreements", Report) != 0)
                throw new Exception(missing);
        } catch (System.ComponentModel.Win32Exception) { throw new Exception(missing); }
        string found = FindPython();
        if (found == null) throw new Exception(missing);
        return found;
    }

    void Run(string failure, string program, string arguments) {
        Report("> " + Path.GetFileName(program) + " " + arguments);
        if (Execute(program, arguments, Report) != 0) throw new Exception(failure);
    }

    void Report(string line) {
        if (line == null) return;
        lock (this) File.AppendAllText(log, line + Environment.NewLine);
        show(line);
    }

    int Execute(string program, string arguments, Action<string> output) {
        string temporary = Path.Combine(root, "tmp");
        Directory.CreateDirectory(temporary);
        var start = new ProcessStartInfo(program, arguments) {
            WorkingDirectory = root, UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardOutput = true, RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8 };
        start.EnvironmentVariables["PYTHONUTF8"] = "1";
        start.EnvironmentVariables["PIP_CACHE_DIR"] = Path.Combine(root, "cache", "pip");
        start.EnvironmentVariables["TEMP"] = start.EnvironmentVariables["TMP"] = temporary;
        using (var child = new Process { StartInfo = start }) {
            child.OutputDataReceived += (s, e) => { if (e.Data != null) output(e.Data); };
            child.ErrorDataReceived += (s, e) => { if (e.Data != null) Report(e.Data); };
            child.Start();
            child.BeginOutputReadLine();
            child.BeginErrorReadLine();
            child.WaitForExit();
            return child.ExitCode;
        }
    }
}
