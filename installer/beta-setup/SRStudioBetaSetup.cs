using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Instalador do SR Studio Beta")]
[assembly: AssemblyProduct("SR Studio")]
[assembly: AssemblyCompany("SR")]
[assembly: AssemblyDescription("Instalador do canal Beta do SR Studio")]
[assembly: AssemblyVersion("2.0.0.0")]
[assembly: AssemblyFileVersion("2.0.0.0")]

// Instalador do canal Beta, com o mesmo visual da tela de atualização (installer/beta/SRStudioBetaResilient.cs).
// Ele não traz uma versão dentro: na hora de instalar, busca a Beta publicada naquele momento.
//
// O arquivo NÃO pode se chamar SR_Studio_Beta*.exe: o SR Studio procura esse nome nas pastas da pessoa
// para trocar pela tela de atualização nova (src/srstudio/updater/beta_access.py) e trocaria o instalador.
namespace SRStudioBetaSetup
{
    internal static class Program
    {
        internal const string RepoBase = "https://raw.githubusercontent.com/lucasamaralvida3-del/SR-STUDIO/main";
        internal const string BootstrapUrl = RepoBase + "/launcher/files/SRStudioBootstrap.ps1";
        internal const string BetaManifestUrl = RepoBase + "/beta/manifest.json";
        internal const string ReleasesPrefix = "https://github.com/lucasamaralvida3-del/SR-STUDIO/releases/download/";

        [STAThread]
        private static int Main(string[] args)
        {
            ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
            var given = new List<string>();
            foreach (string a in args ?? new string[0]) given.Add((a ?? "").Trim());
            Predicate<string> has = delegate(string name) { return given.Exists(delegate(string a) { return a.Equals(name, StringComparison.OrdinalIgnoreCase); }); };

            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            if (given.Count >= 3 && given[0] == "--render") return SetupForm.RenderPreview(given[1], given[2]);
            if (has("/silencioso"))
                return has("/desinstalar") ? Setup.SilentUninstall() : Setup.SilentInstall(!has("/sem-atalho"));

            bool first;
            using (var single = new Mutex(true, @"Local\SRStudioBetaSetupMutex", out first))
            {
                if (!first)
                {
                    MessageBox.Show("O instalador do SR Studio já está aberto.", "SR Studio", MessageBoxButtons.OK, MessageBoxIcon.Information);
                    return 5;
                }
                Application.Run(new SetupForm(has("/desinstalar")));
                GC.KeepAlive(single);
            }
            return 0;
        }
    }

    /// <summary>Aviso escrito para a pessoa ler na tela (os outros erros viram "detalhe").</summary>
    internal sealed class FriendlyException : Exception
    {
        internal FriendlyException(string message) : base(message) { }
    }

    internal static class Setup
    {
        internal static readonly string Root = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SRStudio");
        internal static readonly string AppDir = Path.Combine(Root, "App");
        internal static readonly string LauncherDir = Path.Combine(Root, "Launcher");
        internal static readonly string ConfigDir = Path.Combine(Root, "Config");
        internal static readonly string CacheDir = Path.Combine(Root, "Cache");
        internal static readonly string LogsDir = Path.Combine(Root, "Logs");
        internal static readonly string StagingDir = Path.Combine(Root, "Staging");
        internal static readonly string BackupsDir = Path.Combine(Root, "Backups");
        internal static readonly string BootstrapPath = Path.Combine(LauncherDir, "SRStudioBootstrap.ps1");
        internal static readonly string ConfigPath = Path.Combine(ConfigDir, "launcher.json");
        internal static readonly string InstalledPath = Path.Combine(ConfigDir, "installed.json");
        internal static readonly string IntegrityPath = Path.Combine(ConfigDir, "integrity.json");
        internal static readonly string LauncherLogPath = Path.Combine(LogsDir, "launcher.log");
        internal static readonly string SetupLogPath = Path.Combine(LogsDir, "instalador_beta.log");
        internal static readonly string AccessExe = Path.Combine(LauncherDir, "SR_Studio_Beta.exe");
        internal static readonly string SetupCopy = Path.Combine(LauncherDir, "Instalador_SR_Studio_Beta.exe");
        internal const string Entry = "SRStudio5/SR Studio 5.exe";
        internal static readonly string EntryExe = Path.Combine(AppDir, "SRStudio5", "SR Studio 5.exe");
        private const string UninstallKeys = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\";
        private const long Gigabyte = 1024L * 1024 * 1024;

        private static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = Int32.MaxValue };

        private static string DesktopDir { get { return Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory); } }
        private static string MenuDir { get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "SR Studio"); } }
        internal static string DesktopLink { get { return Path.Combine(DesktopDir, "SR Studio Beta.lnk"); } }
        internal static string MenuLink { get { return Path.Combine(MenuDir, "SR Studio Beta.lnk"); } }
        internal static string UninstallLink { get { return Path.Combine(MenuDir, "Desinstalar SR Studio.lnk"); } }

        // ------------------------------------------------------------------
        // Pastas, registro e leitura
        // ------------------------------------------------------------------
        internal static void Prepare()
        {
            foreach (string dir in new[] { Root, LauncherDir, ConfigDir, CacheDir, LogsDir }) Directory.CreateDirectory(dir);
        }

        internal static void Log(string message)
        {
            try
            {
                Directory.CreateDirectory(LogsDir);
                File.AppendAllText(SetupLogPath, "[" + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + "] " + message + Environment.NewLine, Encoding.UTF8);
            }
            catch { }
        }

        internal static string LogTail()
        {
            var text = new StringBuilder();
            foreach (string path in new[] { SetupLogPath, LauncherLogPath })
            {
                try
                {
                    if (!File.Exists(path)) continue;
                    string[] lines = ReadShared(path, 0).Split('\n');
                    text.AppendLine("== " + Path.GetFileName(path) + " ==");
                    for (int i = Math.Max(0, lines.Length - 60); i < lines.Length; i++) text.AppendLine(lines[i].TrimEnd('\r'));
                }
                catch { }
            }
            return text.ToString();
        }

        /// <summary>Lê um arquivo que outro programa pode estar escrevendo, a partir de ``from``.</summary>
        private static string ReadShared(string path, long from)
        {
            using (var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
            {
                if (from > 0 && from <= stream.Length) stream.Seek(from, SeekOrigin.Begin);
                using (var reader = new StreamReader(stream, Encoding.UTF8)) return reader.ReadToEnd();
            }
        }

        private static Dictionary<string, object> ReadJson(string path)
        {
            try
            {
                return File.Exists(path) ? Json.DeserializeObject(File.ReadAllText(path, Encoding.UTF8)) as Dictionary<string, object> : null;
            }
            catch { return null; }
        }

        internal static string Text(Dictionary<string, object> d, string key)
        {
            object v;
            return d != null && d.TryGetValue(key, out v) && v != null ? Convert.ToString(v) : "";
        }

        internal static long Number(Dictionary<string, object> d, string key)
        {
            object v;
            if (d == null || !d.TryGetValue(key, out v) || v == null) return 0;
            try { return Convert.ToInt64(v); } catch { return 0; }
        }

        internal static Dictionary<string, object> Child(Dictionary<string, object> d, string key)
        {
            object v;
            return d != null && d.TryGetValue(key, out v) ? v as Dictionary<string, object> : null;
        }

        /// <summary>Versão que está pronta para abrir neste computador ("" quando não há nenhuma do SR Studio 5).</summary>
        internal static string InstalledVersion()
        {
            return File.Exists(EntryExe) ? Text(ReadJson(InstalledPath), "version") : "";
        }

        /// <summary>O computador tem o SR Studio no canal Estável?</summary>
        internal static bool IsStablePc()
        {
            return File.Exists(InstalledPath) && !Text(ReadJson(ConfigPath), "channel").Equals("beta", StringComparison.OrdinalIgnoreCase);
        }

        /// <summary>"5.0.0-hybrid.g2beta.129" vira "Beta 1.29", como as pessoas conhecem.</summary>
        internal static string FriendlyVersion(string version)
        {
            if (String.IsNullOrWhiteSpace(version)) return "";
            Match m = Regex.Match(version, @"g2beta\.(\d+)");
            if (!m.Success) return version;
            int n = Int32.Parse(m.Groups[1].Value);
            return n >= 103 ? "Beta 1." + (n - 100).ToString("00") : "Beta " + n;
        }

        // ------------------------------------------------------------------
        // Antes de instalar
        // ------------------------------------------------------------------
        internal static Dictionary<string, object> FetchManifest()
        {
            string text = Encoding.UTF8.GetString(Download(Program.BetaManifestUrl, 3)).TrimStart('\uFEFF');
            var manifest = Json.DeserializeObject(text) as Dictionary<string, object>;
            if (Text(manifest, "format") != "SRSTUDIO_HYBRID_BUNDLE_1" || Text(manifest, "channel") != "beta" || Text(manifest, "version").Length == 0)
                throw new Exception("O endereço da Beta respondeu com algo que não é a lista de versões.");
            return manifest;
        }

        /// <summary>O pacote pequeno serve para a versão que já está aqui?</summary>
        internal static bool UsesDelta(Dictionary<string, object> manifest, string installed)
        {
            Dictionary<string, object> delta = Child(manifest, "delta");
            if (delta == null || String.IsNullOrWhiteSpace(installed)) return false;
            if (Text(delta, "from_version") == installed) return true;
            object versions;
            if (delta.TryGetValue("from_versions", out versions) && versions is IEnumerable && !(versions is string))
                foreach (object version in (IEnumerable)versions) if (Convert.ToString(version) == installed) return true;
            return false;
        }

        internal static long BundleSize(Dictionary<string, object> manifest)
        {
            long size = Number(Child(manifest, "bundle"), "size");
            return size > 0 ? size : Number(manifest, "size");
        }

        internal static bool AppIsOpen()
        {
            foreach (string name in new[] { "SR Studio 5", "SRGraphicsEngine2Host" })
                foreach (Process p in Process.GetProcessesByName(name))
                    using (p)
                    {
                        try { if (p.MainModule.FileName.StartsWith(AppDir, StringComparison.OrdinalIgnoreCase)) return true; }
                        catch { return true; }
                    }
            return false;
        }

        private static void CheckComputer(Dictionary<string, object> manifest)
        {
            if (!Environment.Is64BitOperatingSystem)
                throw new FriendlyException("Este Windows é de 32 bits, e o SR Studio só funciona no Windows de 64 bits.");
            if (AppIsOpen())
                throw new FriendlyException("O SR Studio está aberto. Salve o que estiver fazendo, feche o programa e tente de novo.");
            string installed = InstalledVersion();
            if (installed == Text(manifest, "version")) return;
            // Pacote + arquivos abertos + programa + cópia da versão anterior.
            double need = UsesDelta(manifest, installed) ? 1.0 : 2.5;
            long free = new DriveInfo(Path.GetPathRoot(Root)).AvailableFreeSpace;
            if (free < need * Gigabyte)
                throw new FriendlyException("Falta espaço no disco. A instalação precisa de " + need.ToString("0.#") + " GB livres e este computador tem "
                    + (free / (double)Gigabyte).ToString("0.0") + " GB. Libere espaço e tente de novo.");
        }

        // ------------------------------------------------------------------
        // Instalação. ``step`` recebe 1 baixando, 2 criando atalhos.
        // ------------------------------------------------------------------
        internal static string Install(Dictionary<string, object> manifest, bool desktop, Action<int> step)
        {
            string target = Text(manifest, "version");
            Log("Instalando " + target + " (antes: " + (InstalledVersion().Length > 0 ? InstalledVersion() : "nada") + ")");
            CheckComputer(manifest);
            Prepare();
            byte[] bootstrap = Download(Program.BootstrapUrl, 3);
            if (bootstrap.Length < 1000 || Encoding.UTF8.GetString(bootstrap).IndexOf("SRStudio", StringComparison.Ordinal) < 0)
                throw new Exception("O inicializador baixado veio incompleto.");
            Replace(BootstrapPath, bootstrap);
            SetBetaChannel();

            step(1);
            bool repair = InstalledVersion() == target;
            string error;
            int code = RunBootstrap(repair, out error);
            if (code == 5) throw new FriendlyException("O SR Studio está sendo aberto ou atualizado em outra janela. Espere terminar e tente de novo.");
            if (code != 0) throw new Exception(error.Length > 0 ? error : "O Launcher retornou o código " + code + ".");
            // Sem internet o Launcher termina sem erro e sem instalar; só vale o que está mesmo no disco.
            string installed = InstalledVersion();
            if (installed.Length == 0 || !File.Exists(EntryExe)) throw new Exception("O Launcher terminou, mas o programa não está no computador (sem conexão com o servidor?).");
            // Uma Beta pode ter sido publicada enquanto esta baixava; a mais nova também vale.
            if (Order(installed) < Order(target)) throw new Exception("A versão instalada continua sendo a " + FriendlyVersion(installed) + " (sem conexão com o servidor?).");

            step(2);
            InstallAccess(manifest);
            CopySelf();
            CreateLinks(desktop);
            Register();
            Log("Instalação concluída: " + installed);
            return installed;
        }

        private static int Order(string version)
        {
            Match m = Regex.Match(version ?? "", @"g2beta\.(\d+)");
            return m.Success ? Int32.Parse(m.Groups[1].Value) : 0;
        }

        private static void SetBetaChannel()
        {
            Dictionary<string, object> cfg = ReadJson(ConfigPath) ?? new Dictionary<string, object>();
            cfg["schema"] = 3;
            cfg["channel"] = "beta";
            cfg["auto_update"] = true;
            cfg["repair_on_start"] = true;
            cfg["allow_offline"] = true;
            cfg["remote_manifest_base"] = Program.RepoBase;
            cfg["entrypoint"] = Entry;
            cfg["download_timeout_seconds"] = 600;
            cfg["download_retries"] = 3;
            cfg["auto_update_launcher"] = true;
            File.WriteAllText(ConfigPath, Json.Serialize(cfg), new UTF8Encoding(false));
        }

        private static int RunBootstrap(bool fullCheck, out string error)
        {
            error = "";
            string ps = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), @"WindowsPowerShell\v1.0\powershell.exe");
            if (!File.Exists(ps)) ps = "powershell.exe";
            long logStart = File.Exists(LauncherLogPath) ? new FileInfo(LauncherLogPath).Length : 0;
            var psi = new ProcessStartInfo(ps, "-NoProfile -ExecutionPolicy Bypass -File \"" + BootstrapPath + "\" -NoLaunch" + (fullCheck ? " -FullRepair" : ""));
            psi.WorkingDirectory = LauncherDir;
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            using (Process p = Process.Start(psi))
            {
                // Quando falha, o Launcher já desfez a troca, anota "ERROR:" e abre um aviso próprio em inglês.
                // Fechamos esse aviso: quem explica o que houve é a tela do instalador.
                while (!p.WaitForExit(700))
                {
                    error = ErrorSince(logStart);
                    if (error.Length == 0) continue;
                    if (!p.WaitForExit(1200)) { try { p.Kill(); p.WaitForExit(5000); } catch { } }
                    return 1;
                }
                if (p.ExitCode != 0) error = ErrorSince(logStart);
                return p.ExitCode;
            }
        }

        private static string ErrorSince(long start)
        {
            try
            {
                if (!File.Exists(LauncherLogPath)) return "";
                foreach (string line in ReadShared(LauncherLogPath, start).Split('\n'))
                {
                    int at = line.IndexOf("] ERROR:", StringComparison.Ordinal);
                    if (at >= 0) return line.Substring(at + 8).Trim();
                }
            }
            catch { }
            return "";
        }

        /// <summary>Põe no lugar o SR_Studio_Beta.exe da versão publicada; sem ele, usa o que veio neste instalador.</summary>
        private static void InstallAccess(Dictionary<string, object> manifest)
        {
            byte[] data = null;
            Dictionary<string, object> access = Child(manifest, "beta_access");
            string url = Text(access, "url");
            if (url.StartsWith(Program.ReleasesPrefix, StringComparison.Ordinal))
            {
                try
                {
                    byte[] fresh = Download(url, 3);
                    if (fresh.Length == Number(access, "size") && Sha256(fresh).Equals(Text(access, "sha256"), StringComparison.OrdinalIgnoreCase)) data = fresh;
                    else Log("O SR_Studio_Beta.exe publicado não conferiu; usando o do instalador.");
                }
                catch (Exception ex) { Log("SR_Studio_Beta.exe publicado indisponível; usando o do instalador. " + ex.Message); }
            }
            if (data == null) data = Resource("SR_Studio_Beta.exe");
            if (data == null) throw new Exception("O SR_Studio_Beta.exe não veio no instalador.");
            Replace(AccessExe, data);
        }

        internal static byte[] Resource(string name)
        {
            using (Stream stream = Assembly.GetExecutingAssembly().GetManifestResourceStream(name))
            {
                if (stream == null) return null;
                using (var memory = new MemoryStream()) { stream.CopyTo(memory); return memory.ToArray(); }
            }
        }

        /// <summary>Troca um arquivo mesmo que ele esteja aberto: o antigo sai do caminho com o nome .old.</summary>
        private static void Replace(string path, byte[] data)
        {
            string fresh = path + ".new";
            string old = path + ".old";
            File.WriteAllBytes(fresh, data);
            try { if (File.Exists(old)) File.Delete(old); } catch { }
            if (File.Exists(path)) File.Move(path, old);
            File.Move(fresh, path);
            try { if (File.Exists(old)) File.Delete(old); } catch { }
        }

        private static void CopySelf()
        {
            if (!Path.GetFullPath(Application.ExecutablePath).Equals(Path.GetFullPath(SetupCopy), StringComparison.OrdinalIgnoreCase))
                Replace(SetupCopy, File.ReadAllBytes(Application.ExecutablePath));
        }

        private static void CreateLinks(bool desktop)
        {
            Directory.CreateDirectory(MenuDir);
            CreateLink(MenuLink, AccessExe, "", "Abrir o SR Studio (canal Beta)");
            CreateLink(UninstallLink, SetupCopy, "/desinstalar", "Desinstalar o SR Studio");
            if (desktop) CreateLink(DesktopLink, AccessExe, "", "Abrir o SR Studio (canal Beta)");
        }

        private static void Register()
        {
            using (RegistryKey key = Registry.CurrentUser.CreateSubKey(UninstallKeys + "SRStudioBeta"))
            {
                key.SetValue("DisplayName", "SR Studio (Beta)");
                key.SetValue("DisplayIcon", AccessExe);
                key.SetValue("Publisher", "SR");
                key.SetValue("InstallLocation", Root);
                key.SetValue("UninstallString", "\"" + SetupCopy + "\" /desinstalar");
                key.SetValue("NoModify", 1, RegistryValueKind.DWord);
                key.SetValue("NoRepair", 1, RegistryValueKind.DWord);
            }
            // A entrada do instalador antigo aponta para esta mesma pasta e, ao desinstalar, apaga tudo, até as fotos
            // de produtos. Daqui em diante vale só a deste instalador, que tira o programa e guarda o que é da pessoa.
            try { Registry.CurrentUser.DeleteSubKeyTree(UninstallKeys + "SRStudio", false); } catch { }
        }

        internal static bool Open()
        {
            try
            {
                Process.Start(new ProcessStartInfo(File.Exists(AccessExe) ? AccessExe : EntryExe) { UseShellExecute = true, WorkingDirectory = LauncherDir });
                return true;
            }
            catch (Exception ex) { Log("Não foi possível abrir o SR Studio. " + ex.Message); return false; }
        }

        // ------------------------------------------------------------------
        // Desinstalação: sai o programa; fotos, encartes e ajustes ficam.
        // ------------------------------------------------------------------
        internal static void Uninstall()
        {
            if (AppIsOpen()) throw new FriendlyException("O SR Studio está aberto. Salve o que estiver fazendo, feche o programa e tente de novo.");
            Log("Desinstalando o programa; os dados da pessoa ficam.");
            RemoveProgramFiles();
            foreach (string link in new[] { DesktopLink, MenuLink, UninstallLink, Path.Combine(DesktopDir, "SR Studio.lnk"), Path.Combine(MenuDir, "SR Studio.lnk") })
            {
                try { if (File.Exists(link) && LinkTarget(link).StartsWith(Root + "\\", StringComparison.OrdinalIgnoreCase)) File.Delete(link); }
                catch (Exception ex) { Log("Atalho não removido: " + link + ". " + ex.Message); }
            }
            try { if (Directory.Exists(MenuDir) && Directory.GetFileSystemEntries(MenuDir).Length == 0) Directory.Delete(MenuDir); } catch { }
            foreach (string name in new[] { "SRStudioBeta", "SRStudio" })
                try { Registry.CurrentUser.DeleteSubKeyTree(UninstallKeys + name, false); } catch { }
            foreach (string file in new[] { InstalledPath, IntegrityPath, ConfigPath, Path.Combine(ConfigDir, "beta_access.json") })
                try { File.Delete(file); } catch { }
            // Este programa pode estar rodando de dentro da pasta Launcher: ela sai depois que ele fechar.
            try
            {
                Process.Start(new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "cmd.exe"),
                    "/c for /l %i in (1,1,60) do @if exist \"" + LauncherDir + "\" (rmdir /s /q \"" + LauncherDir + "\" 2>nul & ping 127.0.0.1 -n 3 >nul)")
                    { CreateNoWindow = true, UseShellExecute = false, WorkingDirectory = Path.GetTempPath() });
            }
            catch (Exception ex) { Log("A pasta Launcher ficou para trás. " + ex.Message); }
        }

        private static void RemoveProgramFiles()
        {
            // Fora da pasta do SR Studio 5, só sai o que consta na lista do próprio programa.
            string inside = Path.GetFullPath(AppDir) + "\\";
            object files;
            Dictionary<string, object> catalog = ReadJson(IntegrityPath);
            if (catalog != null && catalog.TryGetValue("files", out files) && files is IEnumerable)
                foreach (object item in (IEnumerable)files)
                {
                    string relative = Text(item as Dictionary<string, object>, "path");
                    if (relative.Length == 0) continue;
                    try
                    {
                        string path = Path.GetFullPath(Path.Combine(AppDir, relative.Replace('/', '\\')));
                        if (path.StartsWith(inside, StringComparison.OrdinalIgnoreCase) && File.Exists(path)) File.Delete(path);
                    }
                    catch (Exception ex) { Log("Arquivo não removido: " + relative + ". " + ex.Message); }
                }
            string program = Path.Combine(AppDir, "SRStudio5");
            for (int attempt = 0; attempt < 3 && Directory.Exists(program); attempt++)
            {
                try { Directory.Delete(program, true); } catch { Thread.Sleep(800); }
            }
            if (File.Exists(EntryExe)) throw new Exception("O Windows não deixou apagar o programa. Reinicie o computador e tente de novo.");
            try { if (Directory.Exists(AppDir) && Directory.GetFileSystemEntries(AppDir).Length == 0) Directory.Delete(AppDir); } catch { }
            foreach (string parent in new[] { StagingDir, BackupsDir })
            {
                if (!Directory.Exists(parent)) continue;
                foreach (string dir in Directory.GetDirectories(parent))
                {
                    string name = Path.GetFileName(dir);
                    if (name.StartsWith("bundle_") || name.StartsWith("delta_")) try { Directory.Delete(dir, true); } catch { }
                }
                try { if (Directory.GetFileSystemEntries(parent).Length == 0) Directory.Delete(parent); } catch { }
            }
        }

        // ------------------------------------------------------------------
        // Sem janela (usado para conferir o instalador no CI e em instalação remota)
        // ------------------------------------------------------------------
        internal static int SilentInstall(bool desktop)
        {
            try { Install(FetchManifest(), desktop, delegate { }); return 0; }
            catch (Exception ex) { Log("Falha na instalação: " + ex.Message); return 1; }
        }

        internal static int SilentUninstall()
        {
            try { Uninstall(); return 0; }
            catch (Exception ex) { Log("Falha ao desinstalar: " + ex.Message); return 1; }
        }

        // ------------------------------------------------------------------
        // Atalhos e rede
        // ------------------------------------------------------------------
        private static object Call(object target, string name, BindingFlags kind, params object[] values)
        {
            return target.GetType().InvokeMember(name, kind, null, target, values);
        }

        private static T WithLink<T>(string link, Func<object, T> work)
        {
            object shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell", true));
            object shortcut = null;
            try
            {
                shortcut = Call(shell, "CreateShortcut", BindingFlags.InvokeMethod, link);
                return work(shortcut);
            }
            finally
            {
                if (shortcut != null) Marshal.FinalReleaseComObject(shortcut);
                Marshal.FinalReleaseComObject(shell);
            }
        }

        private static string LinkTarget(string link)
        {
            return WithLink<string>(link, delegate(object s) { return Convert.ToString(Call(s, "TargetPath", BindingFlags.GetProperty)); });
        }

        private static void CreateLink(string link, string target, string arguments, string description)
        {
            WithLink<bool>(link, delegate(object s)
            {
                Call(s, "TargetPath", BindingFlags.SetProperty, target);
                Call(s, "Arguments", BindingFlags.SetProperty, arguments);
                Call(s, "WorkingDirectory", BindingFlags.SetProperty, LauncherDir);
                Call(s, "Description", BindingFlags.SetProperty, description);
                Call(s, "IconLocation", BindingFlags.SetProperty, AccessExe + ",0");
                Call(s, "Save", BindingFlags.InvokeMethod);
                return true;
            });
        }

        private static byte[] Download(string url, int retries)
        {
            for (int attempt = 1; ; attempt++)
            {
                try
                {
                    using (var client = new WebClient())
                    {
                        client.Headers[HttpRequestHeader.UserAgent] = "SRStudioBetaSetup/2.0";
                        client.Headers[HttpRequestHeader.CacheControl] = "no-cache";
                        return client.DownloadData(url);
                    }
                }
                catch (WebException ex)
                {
                    Log("Tentativa " + attempt + " de baixar " + url + ": " + ex.Message);
                    if (attempt >= retries) throw;
                    var response = ex.Response as HttpWebResponse;
                    int wait;
                    if (response == null || !Int32.TryParse(response.Headers["Retry-After"], out wait)) wait = attempt * 2;
                    Thread.Sleep(Math.Max(1, Math.Min(30, wait)) * 1000);
                }
            }
        }

        private static string Sha256(byte[] data)
        {
            using (SHA256 sha = SHA256.Create()) return BitConverter.ToString(sha.ComputeHash(data)).Replace("-", "").ToLowerInvariant();
        }

        /// <summary>Arquivo que o Launcher está baixando agora (em uma pasta criada depois de ``since``).</summary>
        internal static FileInfo CurrentDownload(DateTime since, out bool isDelta)
        {
            isDelta = false;
            try
            {
                if (!Directory.Exists(StagingDir)) return null;
                DirectoryInfo best = null;
                foreach (DirectoryInfo dir in new DirectoryInfo(StagingDir).GetDirectories())
                    if ((dir.Name.StartsWith("delta_") || dir.Name.StartsWith("bundle_")) && dir.CreationTimeUtc >= since.AddSeconds(-5)
                        && (best == null || dir.CreationTimeUtc > best.CreationTimeUtc)) best = dir;
                if (best == null) return null;
                isDelta = best.Name.StartsWith("delta_");
                foreach (string name in new[] { "delta.zip", "desktop_core.zip" })
                {
                    var file = new FileInfo(Path.Combine(best.FullName, name));
                    if (file.Exists) return file;
                }
            }
            catch { }
            return null;
        }
    }

    /// <summary>As telas. Cores, letras, logo, etapas e barra são as mesmas da tela de atualização aprovada.</summary>
    internal sealed class SetupForm : Form
    {
        private static readonly Color Navy = ColorTranslator.FromHtml("#0B1C3F");
        private static readonly Color NavyActive = ColorTranslator.FromHtml("#16295A");
        private static readonly Color NavyCard = ColorTranslator.FromHtml("#132651");
        private static readonly Color Ring = ColorTranslator.FromHtml("#22324F");
        private static readonly Color Blue = ColorTranslator.FromHtml("#2C4BFA");
        private static readonly Color Brand = ColorTranslator.FromHtml("#6B86FF");
        private static readonly Color Soft = ColorTranslator.FromHtml("#B7C3E3");
        private static readonly Color CardText = ColorTranslator.FromHtml("#DCE3F5");
        private static readonly Color Muted = ColorTranslator.FromHtml("#8FA2CF");
        private static readonly Color Pending = ColorTranslator.FromHtml("#7F8FB8");
        private static readonly Color Yellow = ColorTranslator.FromHtml("#FFD23F");
        private static readonly Color Green = ColorTranslator.FromHtml("#16A34A");
        private static readonly Color Red = ColorTranslator.FromHtml("#E5322D");
        private static readonly Color[] Seven =
        {
            ColorTranslator.FromHtml("#E5322D"), ColorTranslator.FromHtml("#7C3AED"), ColorTranslator.FromHtml("#2C4BFA"),
            ColorTranslator.FromHtml("#F97316"), ColorTranslator.FromHtml("#16A34A"), ColorTranslator.FromHtml("#0EA5A4"),
            ColorTranslator.FromHtml("#DB2777")
        };

        private enum View { Welcome, Installing, Done, Failed, AskRemove, Removing, Removed }
        private enum Step { Done, Active, Waiting }

        private static PrivateFontCollection fonts;
        private static FontFamily anton;

        private readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
        private readonly Stopwatch clock = Stopwatch.StartNew();
        private readonly List<KeyValuePair<Rectangle, Action>> clickable = new List<KeyValuePair<Rectangle, Action>>();
        private readonly List<string> news = new List<string>();
        private readonly bool removing;

        private View screen;
        private Dictionary<string, object> manifest;
        private string targetLabel = "";
        private string targetName = "";
        private string installedVersion = "";
        private bool stablePc;
        private bool desktopIcon = true;
        private bool working;
        private bool hadBefore;
        private bool repairing;
        private int stage; // 0 preparando, 1 baixando, 2 instalando os arquivos, 3 criando os atalhos
        private DateTime startedUtc;
        private long bundleSize, deltaSize, received, expected, lastBytes;
        private double progress, lastBytesAt, bytesPerSecond, lastPoll, installingSince;
        private string remaining = "";
        private string failureTitle = "", failureText = "", failureDetail = "";
        private Action primary;
        private Point dragFrom;

        internal SetupForm(bool remove)
        {
            removing = remove;
            screen = remove ? View.AskRemove : View.Welcome;
            Text = remove ? "Desinstalar o SR Studio" : "Instalar o SR Studio Beta";
            StartPosition = FormStartPosition.CenterScreen;
            FormBorderStyle = FormBorderStyle.None;
            ClientSize = new Size(880, 500);
            BackColor = Navy;
            DoubleBuffered = true;
            KeyPreview = true;
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }
            LoadFonts();

            timer.Interval = 33;
            timer.Tick += delegate { Poll(); Invalidate(); };
            KeyDown += delegate(object sender, KeyEventArgs e)
            {
                if (e.KeyCode == Keys.Escape && !working) Close();
                if (e.KeyCode == Keys.Enter && primary != null && !working) primary();
            };
            MouseDown += OnPress;
            MouseMove += OnHover;
            Shown += async delegate { timer.Start(); if (!removing) await LookForVersion(); };
            FormClosing += delegate(object sender, FormClosingEventArgs e) { if (working && e.CloseReason == CloseReason.UserClosing) e.Cancel = true; };
            FormClosed += delegate { timer.Stop(); };
        }

        // Janela sem moldura: com isto ela minimiza pela barra de tarefas, como qualquer outra.
        protected override CreateParams CreateParams
        {
            get { CreateParams p = base.CreateParams; p.Style |= 0x20000; return p; }
        }

        // ------------------------------------------------------------------
        // Trabalho
        // ------------------------------------------------------------------
        private async Task LookForVersion()
        {
            screen = View.Welcome;
            installedVersion = Setup.InstalledVersion();
            stablePc = Setup.IsStablePc();
            try
            {
                manifest = await Task.Run<Dictionary<string, object>>(delegate { return Setup.FetchManifest(); });
                ReadManifest();
            }
            catch (Exception ex)
            {
                Setup.Log("Não encontrei a versão Beta: " + ex.Message);
                manifest = null;
                Fail(ex);
            }
        }

        private void ReadManifest()
        {
            string version = Setup.Text(manifest, "version");
            string label = Setup.Text(manifest, "release_label");
            int dash = label.IndexOf(" - ", StringComparison.Ordinal);
            targetLabel = dash > 0 ? label.Substring(0, dash).Trim() : Setup.FriendlyVersion(version);
            targetName = dash > 0 ? label.Substring(dash + 3).Trim() : "";
            news.Clear();
            foreach (string part in Regex.Split(Setup.Text(manifest, "notes"), @"(?<=[.!?])\s+"))
            {
                string item = part.Trim().TrimEnd('.');
                if (item.Length > 0 && news.Count < 3) news.Add(item);
            }
            bundleSize = Setup.BundleSize(manifest);
            deltaSize = Setup.UsesDelta(manifest, installedVersion) ? Setup.Number(Setup.Child(manifest, "delta"), "size") : 0;
            repairing = installedVersion.Length > 0 && installedVersion == version;
        }

        private async void StartInstall()
        {
            if (working || manifest == null) return;
            working = true;
            primary = null;
            screen = View.Installing;
            stage = 0;
            progress = .01;
            received = expected = lastBytes = 0;
            bytesPerSecond = 0;
            lastBytesAt = clock.Elapsed.TotalSeconds;
            remaining = "";
            hadBefore = installedVersion.Length > 0 || stablePc;
            startedUtc = DateTime.UtcNow;
            try
            {
                Action<int> step = delegate(int n) { BeginInvoke((Action)delegate { stage = n == 1 ? 1 : 3; }); };
                string installed = await Task.Run<string>(delegate { return Setup.Install(manifest, desktopIcon, step); });
                stage = 4;
                progress = 1;
                await Task.Delay(500);
                installedVersion = installed;
                screen = View.Done;
            }
            catch (Exception ex)
            {
                Setup.Log("Falha na instalação: " + ex.Message);
                installedVersion = Setup.InstalledVersion();
                Fail(ex);
            }
            finally { working = false; }
        }

        private async void StartRemove()
        {
            if (working) return;
            working = true;
            primary = null;
            screen = View.Removing;
            try
            {
                await Task.Run(delegate { Setup.Uninstall(); });
                screen = View.Removed;
            }
            catch (Exception ex)
            {
                Setup.Log("Falha ao desinstalar: " + ex.Message);
                Fail(ex);
            }
            finally { working = false; }
        }

        private void Fail(Exception error)
        {
            screen = View.Failed;
            bool friendly = error is FriendlyException;
            failureDetail = friendly ? "" : error.Message;
            if (friendly)
            {
                failureTitle = removing ? "AINDA NÃO DÁ PARA TIRAR" : "AINDA NÃO DÁ PARA INSTALAR";
                failureText = error.Message;
                return;
            }
            if (removing)
            {
                failureTitle = "NÃO DEU PARA DESINSTALAR";
                failureText = "Parte do programa ficou no computador. Suas fotos, encartes e ajustes não foram mexidos.";
                return;
            }
            bool lostNet = error is WebException;
            foreach (string sign in new[] { "remote", "remoto", "conex", "timed out", "tempo limite", "connection" })
                lostNet |= error.Message.IndexOf(sign, StringComparison.OrdinalIgnoreCase) >= 0;
            failureTitle = manifest == null ? "NÃO ACHEI A VERSÃO BETA" : "A INSTALAÇÃO NÃO TERMINOU";
            string why = manifest == null ? "O instalador busca o SR Studio na internet e não conseguiu chegar até ele."
                : lostNet ? "A internet caiu enquanto a " + targetLabel + " baixava." : "A instalação da " + targetLabel + " parou no meio.";
            failureText = why + (installedVersion.Length > 0 && manifest != null
                ? " Nada foi perdido: a versão que você já tinha (" + Setup.FriendlyVersion(installedVersion) + ") continua funcionando."
                : " Confira a internet e tente de novo.");
        }

        private async void Retry()
        {
            if (working) return;
            primary = null;
            if (removing) { StartRemove(); return; }
            if (manifest == null) { await LookForVersion(); return; }
            StartInstall();
        }

        private void OpenAndClose()
        {
            if (Setup.Open()) Close();
            else MessageBox.Show(this, "Não consegui abrir o SR Studio. Tente pelo ícone SR Studio Beta.", "SR Studio", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }

        private void CopyLog()
        {
            try
            {
                string log = Setup.LogTail();
                Clipboard.SetText(log.Length > 0 ? log : failureText);
                failureDetail = "Registro copiado. Agora é só colar na conversa com quem cuida do SR Studio.";
            }
            catch { }
        }

        private void OpenLogFolder()
        {
            try { Process.Start("explorer.exe", "\"" + Setup.LogsDir + "\""); } catch { }
        }

        /// <summary>Acompanha o arquivo que o Launcher está baixando para mostrar o progresso de verdade.</summary>
        private void Poll()
        {
            if (screen != View.Installing) return;
            double now = clock.Elapsed.TotalSeconds;
            if (stage == 0) { progress = Math.Min(.04, progress + .0008); return; }
            if (stage >= 3) { progress = Math.Max(progress, .97); remaining = "quase pronto"; return; }
            if (now - lastPoll >= .25)
            {
                lastPoll = now;
                bool isDelta;
                FileInfo file = Setup.CurrentDownload(startedUtc, out isDelta);
                if (file != null)
                {
                    long size = isDelta ? deltaSize : bundleSize;
                    if (size != expected) { expected = size; stage = 1; lastBytes = 0; bytesPerSecond = 0; } // o pacote pequeno não serviu: vem o completo
                    received = file.Length;
                }
                if (received != lastBytes)
                {
                    double rate = Math.Max(0, received - lastBytes) / Math.Max(.2, now - lastBytesAt);
                    bytesPerSecond = bytesPerSecond <= 0 ? rate : bytesPerSecond * .8 + rate * .2;
                    lastBytes = received;
                    lastBytesAt = now;
                }
                if (stage == 1 && expected > 0 && received >= expected) { stage = 2; installingSince = now; }
            }
            if (stage == 1)
            {
                progress = Math.Max(progress, .04 + (expected > 0 ? Math.Min(1, received / (double)expected) * .62 : 0));
                remaining = "";
                if (expected > 0 && received > 0 && bytesPerSecond > 1)
                {
                    double seconds = (expected - received) / bytesPerSecond;
                    remaining = seconds < 45 ? "o download acaba em menos de 1 minuto"
                        : seconds < 90 ? "o download acaba em cerca de 1 minuto" : "o download acaba em " + Math.Round(seconds / 60) + " minutos";
                }
            }
            else
            {
                progress = Math.Max(progress, .66 + .29 * (1 - Math.Exp(-(now - installingSince) / 70)));
                remaining = "esta parte leva alguns minutos";
            }
        }

        // ------------------------------------------------------------------
        // Mouse
        // ------------------------------------------------------------------
        private void OnPress(object sender, MouseEventArgs e)
        {
            if (e.Button != MouseButtons.Left) return;
            foreach (KeyValuePair<Rectangle, Action> spot in clickable)
                if (spot.Key.Contains(e.Location)) { spot.Value(); return; }
            dragFrom = e.Location;
        }

        private void OnHover(object sender, MouseEventArgs e)
        {
            bool hand = false;
            foreach (KeyValuePair<Rectangle, Action> spot in clickable) hand |= spot.Key.Contains(e.Location);
            Cursor = hand ? Cursors.Hand : Cursors.Default;
            if (!hand && e.Button == MouseButtons.Left)
                Location = new Point(Location.X + e.X - dragFrom.X, Location.Y + e.Y - dragFrom.Y);
        }

        private void Spot(RectangleF area, Action action)
        {
            clickable.Add(new KeyValuePair<Rectangle, Action>(Rectangle.Round(area), action));
        }

        // ------------------------------------------------------------------
        // Desenho
        // ------------------------------------------------------------------
        protected override void OnPaint(PaintEventArgs e) { Draw(e.Graphics, clock.Elapsed.TotalSeconds); }

        private void Draw(Graphics g, double seconds)
        {
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
            g.PixelOffsetMode = PixelOffsetMode.HighQuality;
            g.Clear(Navy);
            clickable.Clear();
            DrawHeader(g);
            switch (screen)
            {
                case View.Welcome: DrawWelcome(g); break;
                case View.Installing: DrawInstalling(g, seconds); break;
                case View.Done: DrawDone(g); break;
                case View.Failed: DrawFailure(g); break;
                default: DrawRemove(g, seconds); break;
            }
        }

        private void DrawHeader(Graphics g)
        {
            FillRound(g, Blue, new RectangleF(36, 30, 44, 44), 7);
            using (Font sr = Segoe(15f, FontStyle.Bold)) Centered(g, "SR", sr, Color.White, new RectangleF(36, 30, 44, 44));
            using (Font name = Anton(16f)) g.DrawString("SR STUDIO", name, Ink(Color.White), 90, 27);
            using (Font shop = Semibold(9f)) g.DrawString("Supermercado Rodrigues", shop, Ink(Brand), 92, 56);
            using (Font pill = Segoe(9.5f, FontStyle.Bold))
            {
                SizeF size = g.MeasureString("Canal Beta", pill);
                var box = new RectangleF(844 - size.Width - 20, 39, size.Width + 20, 26);
                FillRound(g, Yellow, box, 13);
                Centered(g, "Canal Beta", pill, Navy, box);
            }
            using (Font small = Segoe(9f, FontStyle.Regular))
            {
                var close = new RectangleF(800, 4, 72, 24);
                var hide = new RectangleF(working ? 784 : 712, 4, 88, 24);
                Centered(g, "Minimizar  –", small, Muted, hide);
                Spot(hide, delegate { WindowState = FormWindowState.Minimized; });
                if (working) return;
                Centered(g, "Fechar  ×", small, Muted, close);
                Spot(close, Close);
            }
        }

        private void DrawTitle(Graphics g, string lead, string big, string sub)
        {
            using (Font font = Semibold(11.5f)) g.DrawString(lead, font, Ink(Soft), 34, 112);
            using (Font font = Anton(40f)) g.DrawString(big, font, Ink(Color.White), 30, 128);
            if (sub.Length > 0)
                using (Font font = Semibold(13f)) g.DrawString(Trim(g, sub, font, 440), font, Ink(Brand), 34, 196);
        }

        private void DrawWelcome(Graphics g)
        {
            bool ready = manifest != null;
            DrawTitle(g, installedVersion.Length == 0 ? "Instalar neste computador" : repairing ? "Conferir e consertar" : "Atualizar para",
                ready ? targetLabel.ToUpperInvariant() : "SR STUDIO", ready ? targetName : "Procurando a versão mais nova…");

            DrawChoice(g, 36, 246, "Ícone na Área de Trabalho", desktopIcon, delegate { desktopIcon = !desktopIcon; });

            string size = "";
            if (ready)
            {
                size = repairing ? "Só baixa de novo se faltar algum arquivo." : "Baixa " + Megas(deltaSize > 0 ? deltaSize : bundleSize) + " MB da internet.";
                size += " Não pede senha de administrador.";
                if (stablePc) size += "\nEste computador vai passar da versão Estável para o canal Beta.";
                else if (installedVersion.Length > 0) size += "\nSuas fotos, encartes e ajustes continuam onde estão.";
            }
            using (Font body = Segoe(10.5f, FontStyle.Regular)) g.DrawString(size, body, Ink(Soft), new RectangleF(34, 296, 466, 64));

            string verb = installedVersion.Length == 0 ? "Instalar" : repairing ? "Conferir agora" : "Atualizar";
            primary = ready ? (Action)StartInstall : null;
            float x = DrawButton(g, 36, 376, ready ? verb : "Um instante…", ready ? Blue : NavyActive, primary);
            DrawButton(g, x + 12, 376, "Cancelar", NavyActive, Close);
            DrawBar(g, 1);

            DrawCard(g, installedVersion.Length == 0 || repairing ? "NESTA VERSÃO" : "O QUE TEM DE NOVO",
                !ready ? new List<string>() : news.Count > 0 ? news : new List<string> { "Correções e melhorias para o dia a dia da loja" },
                installedVersion.Length > 0 ? "Instalada agora: " + Setup.FriendlyVersion(installedVersion) : "");
        }

        private void DrawInstalling(Graphics g, double seconds)
        {
            DrawTitle(g, repairing ? "Conferindo a" : "Instalando a", targetLabel.ToUpperInvariant(), targetName);
            string size = expected > 0 && stage >= 1 ? Megas(Math.Min(received, expected)) + " de " + Megas(expected) + " MB" : "";
            string[] names =
            {
                "Preparando o computador", repairing && expected == 0 ? "Conferindo os arquivos" : "Baixando o SR Studio",
                "Instalando os arquivos", "Criando os ícones"
            };
            for (int i = 0; i < 4; i++)
                DrawStep(g, 36, 244 + i * 42, names[i], stage > i ? Step.Done : stage == i ? Step.Active : Step.Waiting, i == 1 ? size : "", seconds);
            DrawBar(g, progress);
            using (Font small = Semibold(10.5f))
            {
                g.DrawString(Math.Round(progress * 100) + "%" + (remaining.Length > 0 ? " · " + remaining : ""), small, Ink(Soft), 34, 470);
            }
            DrawCard(g, "NESTA VERSÃO", news.Count > 0 ? news : new List<string> { "Correções e melhorias para o dia a dia da loja" }, "Não desligue o computador");
        }

        private void DrawDone(Graphics g)
        {
            DrawTitle(g, "SR Studio instalado", "TUDO PRONTO", Setup.FriendlyVersion(installedVersion) + (targetName.Length > 0 ? " · " + targetName : ""));
            using (Font body = Segoe(12f, FontStyle.Regular))
                g.DrawString("O programa já está neste computador e pode ser aberto agora.", body, Ink(CardText), new RectangleF(34, 246, 450, 70));
            primary = OpenAndClose;
            float x = DrawButton(g, 36, 376, "Abrir o SR Studio", Blue, OpenAndClose);
            DrawButton(g, x + 12, 376, "Concluir", NavyActive, Close);
            DrawBar(g, 1);
            var tips = new List<string>
            {
                desktopIcon ? "Abra sempre pelo ícone SR Studio Beta, na Área de Trabalho" : "Abra pelo Menu Iniciar, em SR Studio Beta",
                "As próximas versões chegam sozinhas quando você abrir o programa"
            };
            if (hadBefore) tips.Add("Suas fotos, encartes e ajustes continuam onde estavam");
            DrawCard(g, "DAQUI PARA A FRENTE", tips, "");
        }

        private void DrawRemove(Graphics g, double seconds)
        {
            bool done = screen == View.Removed;
            DrawTitle(g, done ? "SR Studio desinstalado" : "Tirar o SR Studio deste computador", done ? "PROGRAMA REMOVIDO" : "DESINSTALAR", "");
            using (Font body = Segoe(12f, FontStyle.Regular))
                g.DrawString(done ? "Para voltar a usar, é só instalar de novo: suas fotos, encartes e ajustes vão estar lá."
                    : "O programa e os ícones saem. O que é seu fica guardado neste computador.", body, Ink(CardText), new RectangleF(34, 212, 450, 80));
            if (screen == View.Removing) DrawStep(g, 36, 380, "Removendo o programa", Step.Active, "", seconds);
            else if (done) { primary = Close; DrawButton(g, 36, 376, "Fechar", Blue, Close); }
            else
            {
                primary = null; // apagar nunca é o Enter
                float x = DrawButton(g, 36, 376, "Desinstalar", Red, StartRemove);
                DrawButton(g, x + 12, 376, "Cancelar", NavyActive, Close);
            }
            DrawBar(g, screen == View.Removing ? .15 + .7 * (.5 + .5 * Math.Sin(seconds * 2.2)) : 1);
            DrawCard(g, "O QUE FICA GUARDADO", new List<string> { "Fotos de produtos e fotos editadas", "Encartes, modelos e projetos", "Ajustes e lista de produtos" }, "");
        }

        private void DrawFailure(Graphics g)
        {
            var tile = new RectangleF(36, 120, 64, 64);
            FillRound(g, Red, tile, 18);
            using (var white = new Pen(Color.White, 3.2f) { LineJoin = LineJoin.Round, StartCap = LineCap.Round, EndCap = LineCap.Round })
            {
                g.DrawPolygon(white, new[] { new PointF(68, 134), new PointF(86, 166), new PointF(50, 166) });
                g.DrawLine(white, 68, 146, 68, 155);
                g.FillEllipse(Brushes.White, 66.2f, 159, 3.6f, 3.6f);
            }
            using (Font title = Anton(32f)) g.DrawString(failureTitle, title, Ink(Color.White), 116, 112);
            float y = 178;
            using (Font body = Segoe(12.5f, FontStyle.Regular))
            {
                SizeF used = g.MeasureString(failureText, body, 690);
                g.DrawString(failureText, body, Ink(CardText), new RectangleF(122, y, 690, 100));
                y += used.Height + 22;
            }
            primary = Retry;
            float x = DrawButton(g, 122, y, "Tentar de novo", Blue, Retry) + 12;
            if (!removing && installedVersion.Length > 0) DrawButton(g, x, y, "Abrir a " + Setup.FriendlyVersion(installedVersion), NavyActive, OpenAndClose);
            if (failureDetail.Length > 0)
                using (Font small = Segoe(9f, FontStyle.Regular))
                    g.DrawString(Trim(g, "Detalhe: " + failureDetail.Replace("\r", " ").Replace("\n", " "), small, 690), small, Ink(Muted), 122, y + 66);

            FillRound(g, NavyCard, new RectangleF(36, 438, 808, 44), 16);
            using (Font note = Semibold(10.5f))
                g.DrawString("Se acontecer de novo, mande o registro para quem cuida do SR Studio.", note, Ink(Soft), 54, 450);
            using (Font link = Segoe(10.5f, FontStyle.Bold | FontStyle.Underline))
            {
                SizeF folder = g.MeasureString("Abrir a pasta", link);
                SizeF copy = g.MeasureString("Copiar o registro", link);
                float fx = 826 - folder.Width;
                float cx = fx - 14 - copy.Width;
                g.DrawString("Copiar o registro", link, Brushes.White, cx, 450);
                g.DrawString("Abrir a pasta", link, Brushes.White, fx, 450);
                Spot(new RectangleF(cx, 446, copy.Width, 28), CopyLog);
                Spot(new RectangleF(fx, 446, folder.Width, 28), OpenLogFolder);
            }
        }

        // ------------------------------------------------------------------
        // Peças
        // ------------------------------------------------------------------
        private void DrawChoice(Graphics g, float x, float y, string text, bool on, Action toggle)
        {
            var box = new RectangleF(x, y, 28, 28);
            FillRound(g, on ? Blue : NavyActive, box, 8);
            if (on) Check(g, box);
            else using (var ring = new Pen(Pending, 2f)) using (GraphicsPath path = RoundPath(new RectangleF(x + 1, y + 1, 26, 26), 7)) g.DrawPath(ring, path);
            using (Font font = Semibold(12f))
            {
                g.DrawString(text, font, Ink(Color.White), x + 40, y + 2);
                Spot(new RectangleF(x, y - 4, 48 + g.MeasureString(text, font).Width, 36), toggle);
            }
        }

        private void DrawStep(Graphics g, float x, float y, string text, Step state, string extra, double seconds)
        {
            var dot = new RectangleF(x, y, 28, 28);
            if (state == Step.Done)
            {
                g.FillEllipse(Ink(Green), dot);
                Check(g, dot);
            }
            else
            {
                using (var ring = new Pen(Ring, 3f)) g.DrawEllipse(ring, x + 1.5f, y + 1.5f, 25, 25);
                if (state == Step.Active)
                    using (var arc = new Pen(Blue, 3f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
                        g.DrawArc(arc, x + 1.5f, y + 1.5f, 25, 25, (float)(seconds * 360 % 360), 100);
            }
            using (Font font = state == Step.Active ? Segoe(12f, FontStyle.Bold) : Semibold(12f))
                g.DrawString(text, font, Ink(state == Step.Waiting ? Pending : Color.White), x + 40, y + 2);
            if (extra.Length > 0)
                using (Font small = Semibold(10.5f))
                    g.DrawString(extra, small, Ink(Soft), 492 - g.MeasureString(extra, small).Width, y + 4);
        }

        private static void DrawBar(Graphics g, double shown)
        {
            var bar = new RectangleF(36, 452, 454, 12);
            FillRound(g, NavyActive, bar, 6);
            using (GraphicsPath clip = RoundPath(new RectangleF(bar.X, bar.Y, (float)(bar.Width * Math.Max(.03, shown)), bar.Height), 6))
            {
                Region old = g.Clip;
                g.SetClip(clip, CombineMode.Intersect);
                float step = bar.Width / Seven.Length;
                for (int i = 0; i < Seven.Length; i++) g.FillRectangle(Ink(Seven[i]), bar.X + i * step, bar.Y, step + 1, bar.Height);
                g.Clip = old;
            }
        }

        private static void DrawCard(Graphics g, string title, List<string> items, string footer)
        {
            FillRound(g, NavyCard, new RectangleF(516, 120, 340, 352), 18);
            using (Font head = Anton(15f)) g.DrawString(title, head, Ink(Color.White), 534, 134);
            using (Font body = Segoe(10.5f, FontStyle.Regular))
            {
                float y = 178;
                for (int i = 0; i < items.Count && y <= 410; i++)
                {
                    FillRound(g, Seven[(i * 3 + 5) % Seven.Length], new RectangleF(536, y, 30, 30), 9);
                    Check(g, new RectangleF(536, y, 30, 30));
                    SizeF used = g.MeasureString(items[i], body, 266);
                    g.DrawString(items[i], body, Ink(CardText), new RectangleF(576, y + 1, 266, 96));
                    y += Math.Max(40, Math.Min(96, used.Height) + 16);
                }
            }
            if (footer.Length > 0)
                using (Font tiny = Segoe(9f, FontStyle.Regular)) g.DrawString(footer, tiny, Ink(Muted), 534, 442);
        }

        private float DrawButton(Graphics g, float x, float y, string text, Color fill, Action action)
        {
            using (Font font = Segoe(12f, FontStyle.Bold))
            {
                var box = new RectangleF(x, y, g.MeasureString(text, font).Width + 40, 50);
                FillRound(g, fill, box, 14);
                Centered(g, text, font, action == null ? Pending : Color.White, box);
                if (action != null) Spot(box, action);
                return box.Right;
            }
        }

        private static readonly Dictionary<int, SolidBrush> brushes = new Dictionary<int, SolidBrush>();

        private static Brush Ink(Color color)
        {
            SolidBrush brush;
            if (!brushes.TryGetValue(color.ToArgb(), out brush)) brushes[color.ToArgb()] = brush = new SolidBrush(color);
            return brush;
        }

        private static GraphicsPath RoundPath(RectangleF r, float radius)
        {
            float d = Math.Min(radius * 2, Math.Min(r.Width, r.Height));
            var path = new GraphicsPath();
            if (d <= 0.5f) { path.AddRectangle(r); return path; }
            path.AddArc(r.X, r.Y, d, d, 180, 90);
            path.AddArc(r.Right - d, r.Y, d, d, 270, 90);
            path.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
            path.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
            path.CloseFigure();
            return path;
        }

        private static void FillRound(Graphics g, Color color, RectangleF r, float radius)
        {
            using (GraphicsPath path = RoundPath(r, radius)) g.FillPath(Ink(color), path);
        }

        private static void Check(Graphics g, RectangleF r)
        {
            using (var pen = new Pen(Color.White, 2.6f) { StartCap = LineCap.Round, EndCap = LineCap.Round, LineJoin = LineJoin.Round })
                g.DrawLines(pen, new[]
                {
                    new PointF(r.X + r.Width * .28f, r.Y + r.Height * .52f),
                    new PointF(r.X + r.Width * .44f, r.Y + r.Height * .68f),
                    new PointF(r.X + r.Width * .73f, r.Y + r.Height * .34f)
                });
        }

        private static void Centered(Graphics g, string text, Font font, Color color, RectangleF box)
        {
            using (var format = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                g.DrawString(text, font, Ink(color), box, format);
        }

        private static string Trim(Graphics g, string text, Font font, float width)
        {
            if (g.MeasureString(text, font).Width <= width) return text;
            while (text.Length > 4 && g.MeasureString(text + "…", font).Width > width) text = text.Substring(0, text.Length - 1);
            return text.TrimEnd() + "…";
        }

        private static string Megas(long bytes) { return Math.Round(bytes / 1048576.0).ToString("0"); }

        private static Font Segoe(float points, FontStyle style) { return new Font("Segoe UI", points, style, GraphicsUnit.Point); }

        private static Font Semibold(float points) { return new Font("Segoe UI Semibold", points, FontStyle.Regular, GraphicsUnit.Point); }

        private static void LoadFonts()
        {
            if (fonts != null) return;
            fonts = new PrivateFontCollection();
            try
            {
                byte[] data = Setup.Resource("SRAnton.ttf");
                IntPtr memory = Marshal.AllocCoTaskMem(data.Length); // fica viva enquanto o programa roda
                Marshal.Copy(data, 0, memory, data.Length);
                fonts.AddMemoryFont(memory, data.Length);
                anton = fonts.Families[0];
            }
            catch { anton = null; }
        }

        private static Font Anton(float points)
        {
            return anton != null ? new Font(anton, points, FontStyle.Regular, GraphicsUnit.Point)
                : new Font("Impact", points * .92f, FontStyle.Regular, GraphicsUnit.Point);
        }

        // ------------------------------------------------------------------
        // Prévia para conferir o visual sem instalar nada (usada no CI).
        // ------------------------------------------------------------------
        internal static int RenderPreview(string state, string output)
        {
            try
            {
                using (var form = new SetupForm(state.StartsWith("remover")))
                {
                    form.manifest = Setup.FetchManifest();
                    if (state == "atualizar") form.installedVersion = "5.0.0-hybrid.g2beta.119";
                    form.ReadManifest();
                    switch (state)
                    {
                        case "inicio": case "atualizar": case "remover": break;
                        case "procurando": form.manifest = null; break;
                        case "baixando":
                            form.screen = View.Installing; form.working = true; form.stage = 1; form.expected = form.bundleSize;
                            form.received = (long)(form.bundleSize * .42); form.progress = .3; form.remaining = "o download acaba em cerca de 1 minuto"; break;
                        case "instalando":
                            form.screen = View.Installing; form.working = true; form.stage = 2; form.expected = form.received = form.bundleSize;
                            form.progress = .81; form.remaining = "esta parte leva alguns minutos"; break;
                        case "pronto":
                            form.screen = View.Done; form.hadBefore = true; form.installedVersion = Setup.Text(form.manifest, "version"); break;
                        case "erro": form.Fail(new Exception("Unable to connect to the remote server")); break;
                        case "aberto": form.Fail(new FriendlyException("O SR Studio está aberto. Salve o que estiver fazendo, feche o programa e tente de novo.")); break;
                        case "remover-pronto": form.screen = View.Removed; break;
                        default: return 2;
                    }
                    using (var bitmap = new Bitmap(880, 500))
                    using (Graphics g = Graphics.FromImage(bitmap))
                    {
                        form.Draw(g, 1.3);
                        bitmap.Save(output, System.Drawing.Imaging.ImageFormat.Png);
                    }
                    form.working = false;
                }
                return 0;
            }
            catch (Exception ex)
            {
                Setup.Log("Prévia: " + ex);
                return 3;
            }
        }
    }
}
