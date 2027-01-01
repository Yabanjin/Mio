using System;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Text;
using System.Security.Cryptography;
using System.Windows.Forms;

// A bounded view of the ZIP appended to the executable; ZIP offsets stay relative.
// Windows does not start a program larger than 4 GB: a larger package is the file "Mio Setup.package" next to it,
// in the same format.
sealed class PackageStream : Stream {
    readonly FileStream file;
    readonly long origin, length;
    internal readonly byte[] ExpectedHash;
    internal PackageStream() {
        string separate=Path.ChangeExtension(Application.ExecutablePath,".package");
        file=new FileStream(File.Exists(separate)?separate:Application.ExecutablePath,FileMode.Open,FileAccess.Read,FileShare.Read);
        try {
            if(file.Length<56) throw new InvalidDataException("Incomplete Mio installer.");
            file.Position=file.Length-56;
            using(var reader=new BinaryReader(file,Encoding.UTF8,true)) {
                if(Encoding.ASCII.GetString(reader.ReadBytes(8))!="MIOZIP01") throw new InvalidDataException("The Mio package is missing. Keep \"Mio Setup.package\" in the same folder as this program.");
                origin=reader.ReadInt64();length=reader.ReadInt64();ExpectedHash=reader.ReadBytes(32);
            }
            if(origin<0 || length<=0 || origin>file.Length-56 || length!=file.Length-origin-56 || ExpectedHash.Length!=32)
                throw new InvalidDataException("The Mio installer is incomplete or damaged.");
            file.Position=origin;
        } catch {file.Dispose();throw;}
    }
    public override bool CanRead {get{return true;}}
    public override bool CanSeek {get{return true;}}
    public override bool CanWrite {get{return false;}}
    public override long Length {get{return length;}}
    public override long Position {get{return file.Position-origin;} set{Seek(value,SeekOrigin.Begin);}}
    public override int Read(byte[] buffer,int offset,int count){return file.Read(buffer,offset,(int)Math.Min(count,Math.Max(0,length-Position)));}
    public override long Seek(long offset,SeekOrigin mode){
        long next=mode==SeekOrigin.Begin?offset:mode==SeekOrigin.Current?Position+offset:length+offset;
        if(next<0 || next>length) throw new IOException("Invalid embedded package offset.");
        file.Position=origin+next;return next;
    }
    public override void Flush(){}
    public override void SetLength(long value){throw new NotSupportedException();}
    public override void Write(byte[] buffer,int offset,int count){throw new NotSupportedException();}
    protected override void Dispose(bool disposing){if(disposing)file.Dispose();base.Dispose(disposing);}
    internal void Verify(){
        Position=0;
        using(var hash=SHA256.Create()) if(!hash.ComputeHash(this).SequenceEqual(ExpectedHash))
            throw new InvalidDataException("The Mio installer package is damaged. Use a complete copy of the EXE.");
        Position=0;
    }
}

static class EmbeddedPackage {
    // Version written in the package, shown by Windows and kept in the installation marker.
    internal static string Version {
        get {
            using(var stream=new PackageStream())
            using(var zip=new ZipArchive(stream,ZipArchiveMode.Read,true))
            using(var reader=new StreamReader(zip.GetEntry("src/interface/build_info.json").Open()))
                return (string)new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<System.Collections.Generic.Dictionary<string,object>>(reader.ReadToEnd())["revision"];
        }
    }
    internal static void EnsurePresent(){using(var stream=new PackageStream()){} }
    internal static void Verify(){
        using(var stream=new PackageStream()) {
            stream.Verify();
            using(var zip=new ZipArchive(stream,ZipArchiveMode.Read,true)) {
                if(new[]{"Mio.exe","Uninstall Mio.exe","src/interface/mio_chat_interface.py"}.Any(name=>zip.GetEntry(name)==null))
                    throw new InvalidDataException("The Mio package is missing required entries.");
                Console.WriteLine("Embedded ZIP integrity OK; files: "+zip.Entries.Count);
            }
        }
    }
    static void EnsureNoLinks(string output) {
        if(File.Exists(output) && (File.GetAttributes(output)&FileAttributes.ReparsePoint)!=0) throw new IOException("Linked destination file: "+output);
        for(var folder=new DirectoryInfo(Path.GetDirectoryName(output));folder!=null;folder=folder.Parent)
            if(folder.Exists && (folder.Attributes&FileAttributes.ReparsePoint)!=0) throw new IOException("Linked destination folder: "+folder.FullName);
    }
    static readonly string[] OwnedByMio={"src/interface/","src/settings/defaults/","src/mainapp/assets/","src/mainapp/config/horloge.json"};
    static readonly string[] Programs={".py",".exe",".dll",".pyd"};
    // An update replaces the programs, the texts of the interface and the original settings; everything else in src
    // (settings, prompts, sentences, voice models) belongs to the user once installed.
    static bool Preserve(string name) {
        string path=name.ToLowerInvariant();
        return path.StartsWith("src/") && !OwnedByMio.Any(path.StartsWith) && !Programs.Contains(Path.GetExtension(path));
    }
    // Voices of the voice changer: after the first installation, the slots are the user's (pitch, imported or removed voices).
    const string VoiceSlots="src/melotts/rvc/voices/";
    // Settings files completed with the new keys of an update.
    static bool IsSettings(string name) {
        string path=name.ToLowerInvariant();
        return path.EndsWith(".json") && Preserve(name) && !path.Contains("/models/") && !path.Contains("/hf_cache/");
    }
    // Lists of people and names: an entry the user removed must not come back.
    static readonly string[] Personal={"people","aliases","display_aliases","memory_entity_aliases","person_birth_dates","person_texts","chat_labels","reply_name_replacements"};
    static string Written(object value){return new System.Web.Script.Serialization.JavaScriptSerializer().Serialize(value);}
    // "former": originals of the installed version (null when unknown). A value still equal to its former original was
    // never chosen by the user, so it takes the new original; any other value stays.
    static bool Merge(System.Collections.Generic.Dictionary<string,object> current,System.Collections.Generic.Dictionary<string,object> defaults,
                      System.Collections.Generic.Dictionary<string,object> former,bool addMissing) {
        bool changed=false;
        foreach(var pair in defaults) {
            object value;
            if(!current.TryGetValue(pair.Key,out value)){if(addMissing){current[pair.Key]=pair.Value;changed=true;}}
            else {
                var left=value as System.Collections.Generic.Dictionary<string,object>;
                var right=pair.Value as System.Collections.Generic.Dictionary<string,object>;
                object before=null;
                bool known=former!=null && former.TryGetValue(pair.Key,out before);
                if(Personal.Contains(pair.Key)) continue;
                if(left!=null && right!=null) changed=Merge(left,right,before as System.Collections.Generic.Dictionary<string,object>,addMissing)||changed;
                else if(known && Written(value)==Written(before) && Written(value)!=Written(pair.Value)){current[pair.Key]=pair.Value;changed=true;}
            }
        }
        return changed;
    }
    // Original settings: src/settings/defaults/..., with a ".fr" variant for some of them.
    static string DefaultName(string name,string variant){
        return "src/settings/defaults/"+name.Substring(4,name.Length-4-Path.GetExtension(name).Length)+variant+Path.GetExtension(name);
    }
    static System.Collections.Generic.Dictionary<string,string> FormerDefaults(string root) {
        var found=new System.Collections.Generic.Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
        string folder=Path.Combine(root,"src","settings","defaults");
        if(Directory.Exists(folder)) foreach(string path in Directory.GetFiles(folder,"*",SearchOption.AllDirectories))
            found[path.Substring(root.Length).Replace(Path.DirectorySeparatorChar,'/')]=File.ReadAllText(path);
        return found;
    }
    static string ReadEntry(ZipArchive zip,string name) {
        var entry=zip.GetEntry(name);
        if(entry==null) return null;
        using(var reader=new StreamReader(entry.Open())) return reader.ReadToEnd();
    }
    static string Lines(string text){return String.Join("\n",text.Split('\n').Select(line=>line.Trim()).Where(line=>line!=""));}
    static bool FrenchInterface(string root) {
        string path=Path.Combine(root,"src","settings","components","language.json");
        return File.Exists(path) && System.Text.RegularExpressions.Regex.IsMatch(File.ReadAllText(path),"\"interface_language\"\\s*:\\s*\"fr\"");
    }
    // A text (personality, voice commands...) the user never changed is replaced by the new original in the same language.
    static void UpdateText(string output,string name,System.Collections.Generic.Dictionary<string,string> former,ZipArchive zip) {
        string mine=Lines(File.ReadAllText(output)),before;
        foreach(string variant in new[]{"",".fr"}) {
            if(!former.TryGetValue(DefaultName(name,variant),out before) || Lines(before)!=mine) continue;
            string next=ReadEntry(zip,DefaultName(name,variant));
            if(next!=null && Lines(next)!=mine) File.WriteAllText(output,next);
            return;
        }
    }
    static System.Collections.Generic.Dictionary<string,object> Values(string text) {
        try {return new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<System.Collections.Generic.Dictionary<string,object>>(text);}
        catch {return null;}
    }
    static void MergeSettings(string output,string name,System.Collections.Generic.Dictionary<string,string> former,ZipArchive zip,bool french) {
        var current=Values(File.ReadAllText(output));
        if(current==null) return; // Keep a user's existing file even if it needs manual repair.
        bool changed=false;
        foreach(string variant in new[]{".fr",""}) {  // a value never changed stays in its language
            string before,next=ReadEntry(zip,DefaultName(name,variant));
            bool known=former.TryGetValue(DefaultName(name,variant),out before);
            if(variant!="") {
                if(next==null || !known && !french) continue;
                if(!known) former.TryGetValue(DefaultName(name,""),out before);  // translated since the installed version
            } else if(next==null) next=ReadEntry(zip,name);
            changed=Merge(current,Values(next),before==null?null:Values(before),variant=="")||changed;
        }
        if(!changed) return;
        var serializer=new System.Web.Script.Serialization.JavaScriptSerializer();
        string staging=Path.Combine(Path.GetDirectoryName(output),"mio-"+Guid.NewGuid().ToString("N").Substring(0,12)+".tmp");
        try {File.WriteAllText(staging,serializer.Serialize(current));File.Replace(staging,output,null);}
        finally {if(File.Exists(staging))File.Delete(staging);}
    }
    // Token ceilings of each block: they go with the programs, so an update takes the new ones. Only the history sizes
    // of GPT and Gemini, edited in the settings, are the user's.
    const string Allocations="src/mainapp/config/context_allocations.json";
    static string WithUserHistory(string allocations,string output) {
        var serializer=new System.Web.Script.Serialization.JavaScriptSerializer();
        try {
            var next=serializer.Deserialize<System.Collections.Generic.Dictionary<string,object>>(allocations);
            var saved=serializer.Deserialize<System.Collections.Generic.Dictionary<string,object>>(File.ReadAllText(output));
            var online=(System.Collections.Generic.Dictionary<string,object>)next["online"];
            online["history_tokens"]=((System.Collections.Generic.Dictionary<string,object>)saved["online"])["history_tokens"];
            return serializer.Serialize(next);
        } catch {return allocations;} // A damaged file is replaced by the original one.
    }
    // Personality texts under another name: a former French one, the name the user gave to the second mode, or the key of the
    // main profile. The original text is not added beside it: the user's text stays the one in use.
    static bool PromptNamed(string root,string settings,string key,string output) {
        try {
            string text=File.ReadAllText(Path.Combine(root,settings.Replace('/',Path.DirectorySeparatorChar)));
            foreach(System.Text.RegularExpressions.Match found in System.Text.RegularExpressions.Regex.Matches(text,"\""+key+"\"\\s*:\\s*(\"(?:[^\"\\\\]|\\\\.)*\")")) {
                string name=new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<string>(found.Groups[1].Value).Trim();
                if(name!="" && File.Exists(Path.Combine(Path.GetDirectoryName(output),name+".txt"))) return true;
            }
        } catch(Exception) {}  // unreadable settings: the original text is added, nothing is replaced
        return false;
    }
    static readonly string[,] FormerPrompts={{"Common.txt","Commun.txt"},{"Child.txt","Enfant.txt"},{"Adult.txt","Femme.txt"}};
    static bool HasOwnPrompt(string root,string name,string output) {
        if(!name.StartsWith("src/MainApp/prompt/",StringComparison.OrdinalIgnoreCase)) return false;
        for(int i=0;i<FormerPrompts.GetLength(0);i++)
            if(Path.GetFileName(name)==FormerPrompts[i,0] && File.Exists(Path.Combine(Path.GetDirectoryName(output),FormerPrompts[i,1]))) return true;
        if(Path.GetFileName(name)=="Adult.txt") return PromptNamed(root,"src/MainApp/config/conditions_prompt.json","display_name",output);
        if(Path.GetFileName(name)=="Normal.txt") return PromptNamed(root,"src/settings/components/identity.json","primary_profile_key",output);
        return false;
    }
    // Python files of the previous version that no longer exist in this one.
    static void RemoveOldPrograms(string root,ZipArchive zip) {
        string source=Path.Combine(root,"src");
        if(!Directory.Exists(source)) return;
        var kept=new System.Collections.Generic.HashSet<string>(zip.Entries.Select(e=>e.FullName.Replace('/',Path.DirectorySeparatorChar)),StringComparer.OrdinalIgnoreCase);
        foreach(string path in Directory.GetFiles(source,"*.py",SearchOption.AllDirectories))
            if(!kept.Contains(path.Substring(root.Length))) File.Delete(path);
    }
    internal static void Extract(string destination,Action<int> progress,bool updating){
        using(var stream=new PackageStream()){
            stream.Verify();
            using(var zip=new ZipArchive(stream,ZipArchiveMode.Read,true)){
                long total=zip.Entries.Sum(e=>e.Length),completed=0;
                string root=Path.GetFullPath(destination).TrimEnd(Path.DirectorySeparatorChar)+Path.DirectorySeparatorChar;
                Directory.CreateDirectory(destination);
                if(updating) RemoveOldPrograms(root,zip);
                var former=FormerDefaults(root);  // read before they are replaced
                bool french=FrenchInterface(root);
                bool keepVoices=updating && Directory.Exists(Path.Combine(root,VoiceSlots));
                foreach(var entry in zip.Entries){
                    string output=Path.GetFullPath(Path.Combine(root,entry.FullName.Replace('/',Path.DirectorySeparatorChar)));
                    if(!output.StartsWith(root,StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("Invalid package path.");
                    if(String.IsNullOrEmpty(entry.Name)){Directory.CreateDirectory(output);continue;}
                    if(keepVoices && entry.FullName.StartsWith(VoiceSlots,StringComparison.OrdinalIgnoreCase)) {completed+=entry.Length;continue;}
                    if(updating && !File.Exists(output) && HasOwnPrompt(root,entry.FullName,output)) {completed+=entry.Length;continue;}
                    EnsureNoLinks(output);
                    Directory.CreateDirectory(Path.GetDirectoryName(output));
                    if(updating && File.Exists(output) && Preserve(entry.FullName)) {
                        // The user's values win; missing keys are added, and values never changed follow the new originals.
                        if(entry.FullName.Equals(Allocations,StringComparison.OrdinalIgnoreCase)) {
                            string text;using(var reader=new StreamReader(entry.Open())) text=reader.ReadToEnd();
                            File.WriteAllText(output,WithUserHistory(text,output));
                        } else if(IsSettings(entry.FullName)) MergeSettings(output,entry.FullName,former,zip,french);
                        else if(Path.GetExtension(output).ToLowerInvariant()==".txt") UpdateText(output,entry.FullName,former,zip);
                    } else {
                        string staging=Path.Combine(Path.GetDirectoryName(output),"mio-"+Guid.NewGuid().ToString("N").Substring(0,12)+".tmp");
                        try {
                            using(var input=entry.Open())using(var target=new FileStream(staging,FileMode.CreateNew,FileAccess.Write)) input.CopyTo(target,1024*1024);
                            if(File.Exists(output)) File.Replace(staging,output,null); else File.Move(staging,output);
                        } finally {if(File.Exists(staging)) File.Delete(staging);}
                    }
                    completed+=entry.Length;progress(total>0?(int)(completed*35/total):35);
                }
            }
        }
    }
}
