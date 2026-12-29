using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Net;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

[assembly: System.Reflection.AssemblyTitle("SR Studio Beta")]
[assembly: System.Reflection.AssemblyProduct("SR Studio")]
[assembly: System.Reflection.AssemblyCompany("SR")]
[assembly: System.Reflection.AssemblyDescription("Acesso universal resiliente ao canal Beta do SR Studio")]
[assembly: System.Reflection.AssemblyVersion("1.6.0.0")]
[assembly: System.Reflection.AssemblyFileVersion("1.6.0.0")]

namespace SRStudioBeta
{
    internal static class Program
    {
        internal const string RepoBase = "https://raw.githubusercontent.com/lucasamaralvida3-del/SR-STUDIO/main";
        internal const string BootstrapUrl = RepoBase + "/launcher/files/SRStudioBootstrap.ps1";
        internal const string BetaManifestUrl = RepoBase + "/beta/manifest.json";

        [STAThread]
        private static int Main(string[] args)
        {
            ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
            if (args != null && args.Length > 0 && (args[0] == "/selftest" || args[0] == "--selftest"))
                return BetaBootstrap.SelfTest();

            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            if (args != null && args.Length >= 3 && args[0] == "--render")
                return BetaForm.RenderPreview(args[1], args[2]);
            BetaBootstrap.RememberWhereIAm();
            Application.Run(new BetaForm());
            return 0;
        }
    }

    internal static class BetaBootstrap
    {
        internal static readonly string Root = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SRStudio");
        internal static readonly string LauncherDir = Path.Combine(Root, "Launcher");
        internal static readonly string ConfigDir = Path.Combine(Root, "Config");
        internal static readonly string CacheDir = Path.Combine(Root, "Cache");
        internal static readonly string LogsDir = Path.Combine(Root, "Logs");
        internal static readonly string BootstrapPath = Path.Combine(LauncherDir, "SRStudioBootstrap.ps1");
        internal static readonly string ConfigPath = Path.Combine(ConfigDir, "launcher.json");
        internal static readonly string BetaCachePath = Path.Combine(CacheDir, "beta_access_ui_manifest.json");
        internal static readonly string AccessLogPath = Path.Combine(LogsDir, "beta_access.log");
        private static readonly JavaScriptSerializer Json = new JavaScriptSerializer();

        internal static readonly string AccessPathFile = Path.Combine(ConfigDir, "beta_access.json");

        /// <summary>Anota onde este programa está, para o SR Studio deixá-lo sempre na versão mais nova.</summary>
        internal static void RememberWhereIAm()
        {
            try
            {
                Prepare();
                var info = new Dictionary<string, object>();
                info["path"] = Application.ExecutablePath;
                info["version"] = Assembly.GetExecutingAssembly().GetName().Version.ToString();
                info["seen_at"] = DateTime.UtcNow.ToString("o");
                File.WriteAllText(AccessPathFile, Json.Serialize(info), new UTF8Encoding(false));
            }
            catch (Exception ex)
            {
                Log("Não foi possível anotar o caminho do SR_Studio_Beta.exe: " + ex.Message);
            }
        }

        internal static void Prepare()
        {
            Directory.CreateDirectory(Root);
            Directory.CreateDirectory(LauncherDir);
            Directory.CreateDirectory(ConfigDir);
            Directory.CreateDirectory(CacheDir);
            Directory.CreateDirectory(LogsDir);
        }

        internal static void Log(string message)
        {
            try
            {
                Prepare();
                File.AppendAllText(AccessLogPath, "[" + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + "] " + message + Environment.NewLine, Encoding.UTF8);
            }
            catch { }
        }

        internal static string ReadLatestBetaLabelSafe()
        {
            Prepare();
            string text = null;
            try
            {
                text = DownloadStringWithRetry(Program.BetaManifestUrl, 2);
                if (!String.IsNullOrWhiteSpace(text))
                    File.WriteAllText(BetaCachePath, text, new UTF8Encoding(false));
            }
            catch (Exception ex)
            {
                Log("Manifesto Beta online indisponível; usando cache. " + ex.Message);
                try { if (File.Exists(BetaCachePath)) text = File.ReadAllText(BetaCachePath, Encoding.UTF8); } catch { }
            }

            if (String.IsNullOrWhiteSpace(text)) return "Canal Beta";
            try
            {
                var obj = Json.DeserializeObject(text) as Dictionary<string, object>;
                if (obj == null) return "Canal Beta";
                string label = GetString(obj, "release_label");
                string version = GetString(obj, "version");
                if (!String.IsNullOrWhiteSpace(label)) return label + (String.IsNullOrWhiteSpace(version) ? "" : " • " + version);
                return String.IsNullOrWhiteSpace(version) ? "Canal Beta" : version;
            }
            catch { return "Canal Beta"; }
        }

        internal static Dictionary<string, object> ReadLatestManifestSafe()
        {
            Prepare();
            string text = null;
            try
            {
                text = DownloadStringWithRetry(Program.BetaManifestUrl, 2);
                if (!String.IsNullOrWhiteSpace(text))
                    File.WriteAllText(BetaCachePath, text, new UTF8Encoding(false));
            }
            catch (Exception ex)
            {
                Log("Manifesto Beta online indisponível; usando cache. " + ex.Message);
                try { if (File.Exists(BetaCachePath)) text = File.ReadAllText(BetaCachePath, Encoding.UTF8); } catch { }
            }
            if (String.IsNullOrWhiteSpace(text)) return null;
            try { return Json.DeserializeObject(text) as Dictionary<string, object>; }
            catch { return null; }
        }

        internal static readonly string InstalledPath = Path.Combine(ConfigDir, "installed.json");
        internal static readonly string StagingDir = Path.Combine(Root, "Staging");
        internal static readonly string AppDir = Path.Combine(Root, "App");
        internal static readonly string LauncherLogPath = Path.Combine(LogsDir, "launcher.log");

        internal static string InstalledVersion()
        {
            try
            {
                if (!File.Exists(InstalledPath)) return "";
                var obj = Json.DeserializeObject(File.ReadAllText(InstalledPath, Encoding.UTF8)) as Dictionary<string, object>;
                return GetString(obj, "version");
            }
            catch { return ""; }
        }

        internal static string Text(Dictionary<string, object> d, string key) { return GetString(d, key); }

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

        /// <summary>"5.0.0-hybrid.g2beta.109" vira "Beta 1.09", como as pessoas conhecem.</summary>
        internal static string FriendlyVersion(string version)
        {
            if (String.IsNullOrWhiteSpace(version)) return "";
            Match m = Regex.Match(version, @"g2beta\.(\d+)");
            if (!m.Success) return version;
            int n = Int32.Parse(m.Groups[1].Value);
            if (n == 200) return "Beta 2.0";
            if (n > 200) return "Beta 2." + (n - 200).ToString("00");
            if (n >= 103) return "Beta 1." + (n - 100).ToString("00");
            return "Beta " + n;
        }

        /// <summary>Arquivo que o Launcher está baixando agora (criado depois de ``since``).</summary>
        internal static FileInfo CurrentDownload(DateTime since, out bool isDelta)
        {
            isDelta = false;
            try
            {
                if (!Directory.Exists(StagingDir)) return null;
                DirectoryInfo best = null;
                foreach (DirectoryInfo dir in new DirectoryInfo(StagingDir).GetDirectories())
                {
                    if (!dir.Name.StartsWith("delta_") && !dir.Name.StartsWith("bundle_") && !Regex.IsMatch(dir.Name, @"^\d{8}_\d{6}$")) continue;
                    if (dir.CreationTimeUtc < since.AddSeconds(-5)) continue;
                    if (best == null || dir.CreationTimeUtc > best.CreationTimeUtc) best = dir;
                }
                if (best == null) return null;
                isDelta = best.Name.StartsWith("delta_");
                foreach (string name in new[] { "delta.zip", "desktop_core.zip", "desktop_core_bundle.zip" })
                {
                    FileInfo file = new FileInfo(Path.Combine(best.FullName, name));
                    if (file.Exists) return file;
                }
            }
            catch { }
            return null;
        }

        internal static string LastLauncherError()
        {
            try
            {
                if (!File.Exists(LauncherLogPath)) return "";
                string[] lines = File.ReadAllLines(LauncherLogPath, Encoding.UTF8);
                for (int i = lines.Length - 1; i >= 0 && i >= lines.Length - 200; i--)
                {
                    int at = lines[i].IndexOf("ERROR:", StringComparison.Ordinal);
                    if (at >= 0) return lines[i].Substring(at + 6).Trim();
                }
            }
            catch { }
            return "";
        }

        internal static string LogTail()
        {
            StringBuilder text = new StringBuilder();
            foreach (string path in new[] { AccessLogPath, LauncherLogPath })
            {
                try
                {
                    if (!File.Exists(path)) continue;
                    string[] lines = File.ReadAllLines(path, Encoding.UTF8);
                    text.AppendLine("== " + Path.GetFileName(path) + " ==");
                    for (int i = Math.Max(0, lines.Length - 60); i < lines.Length; i++) text.AppendLine(lines[i]);
                }
                catch { }
            }
            return text.ToString();
        }

        /// <summary>Abre a versão que já está no computador, sem atualizar.</summary>
        internal static bool OpenInstalled()
        {
            try
            {
                string entry = "SRStudio5/SR Studio 5.exe";
                try
                {
                    if (File.Exists(ConfigPath))
                    {
                        var cfg = Json.DeserializeObject(File.ReadAllText(ConfigPath, Encoding.UTF8)) as Dictionary<string, object>;
                        string chosen = GetString(cfg, "entrypoint");
                        if (!String.IsNullOrWhiteSpace(chosen) && chosen.EndsWith(".exe", StringComparison.OrdinalIgnoreCase)) entry = chosen;
                    }
                }
                catch { }
                string exe = Path.Combine(AppDir, entry.Replace('/', '\\'));
                if (!File.Exists(exe)) return false;
                ProcessStartInfo psi = new ProcessStartInfo(exe);
                psi.WorkingDirectory = AppDir;
                psi.UseShellExecute = true;
                Process.Start(psi);
                return true;
            }
            catch (Exception ex)
            {
                Log("Não foi possível abrir a versão instalada. " + ex.Message);
                return false;
            }
        }

        internal static void EnsureBootstrap()
        {
            Prepare();
            bool localValid = IsValidBootstrap(BootstrapPath);
            bool refreshDue = !localValid;
            try
            {
                if (localValid)
                    refreshDue = (DateTime.UtcNow - File.GetLastWriteTimeUtc(BootstrapPath)).TotalHours >= 6.0;
            }
            catch { refreshDue = !localValid; }

            if (!refreshDue)
            {
                Log("Bootstrap local válido reutilizado; nenhuma requisição necessária.");
                return;
            }

            string temp = BootstrapPath + ".download";
            try
            {
                if (File.Exists(temp)) File.Delete(temp);
                DownloadFileWithRetry(Program.BootstrapUrl, temp, 3);
                if (!IsValidBootstrap(temp)) throw new Exception("Bootstrap oficial baixado está inválido.");
                if (File.Exists(BootstrapPath)) File.Delete(BootstrapPath);
                File.Move(temp, BootstrapPath);
                Log("Bootstrap oficial atualizado.");
                return;
            }
            catch (Exception ex)
            {
                try { if (File.Exists(temp)) File.Delete(temp); } catch { }
                if (localValid)
                {
                    Log("Atualização do Bootstrap indisponível; reutilizando cópia local válida. " + ex.Message);
                    return;
                }
                throw new Exception("Não foi possível obter o Bootstrap e não existe cópia local válida. " + ex.Message, ex);
            }
        }

        internal static void SetBetaChannel()
        {
            Prepare();
            Dictionary<string, object> cfg = null;
            try
            {
                if (File.Exists(ConfigPath))
                    cfg = Json.DeserializeObject(File.ReadAllText(ConfigPath, Encoding.UTF8)) as Dictionary<string, object>;
            }
            catch { cfg = null; }

            if (cfg == null) cfg = new Dictionary<string, object>();
            cfg["schema"] = 3;
            cfg["channel"] = "beta";
            cfg["auto_update"] = true;
            cfg["repair_on_start"] = true;
            cfg["allow_offline"] = true;
            cfg["remote_manifest_base"] = Program.RepoBase;
            cfg["entrypoint"] = "SRStudio5/SR Studio 5.exe";
            cfg["download_timeout_seconds"] = 600;
            cfg["download_retries"] = 3;
            cfg["auto_update_launcher"] = true;

            string json = Json.Serialize(cfg);
            File.WriteAllText(ConfigPath, json, new UTF8Encoding(false));
        }

        internal static int RunBootstrap()
        {
            string ps = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), @"WindowsPowerShell\v1.0\powershell.exe");
            if (!File.Exists(ps)) ps = "powershell.exe";

            ProcessStartInfo psi = new ProcessStartInfo();
            psi.FileName = ps;
            psi.Arguments = "-NoProfile -ExecutionPolicy Bypass -File \"" + BootstrapPath + "\"";
            psi.WorkingDirectory = LauncherDir;
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            psi.WindowStyle = ProcessWindowStyle.Hidden;

            Process p = Process.Start(psi);
            if (p == null) return 1;
            p.WaitForExit();
            return p.ExitCode;
        }

        internal static int SelfTest()
        {
            try
            {
                Prepare();
                if (String.IsNullOrWhiteSpace(Program.BootstrapUrl) || String.IsNullOrWhiteSpace(Program.BetaManifestUrl)) return 2;
                SetBetaChannel();
                return 0;
            }
            catch { return 1; }
        }

        private static bool IsValidBootstrap(string path)
        {
            try
            {
                if (!File.Exists(path) || new FileInfo(path).Length < 1000) return false;
                string head = File.ReadAllText(path, Encoding.UTF8);
                return head.IndexOf("SRStudio", StringComparison.OrdinalIgnoreCase) >= 0 || head.IndexOf("Launcher", StringComparison.OrdinalIgnoreCase) >= 0;
            }
            catch { return false; }
        }

        private static string DownloadStringWithRetry(string url, int retries)
        {
            Exception last = null;
            for (int attempt = 1; attempt <= retries; attempt++)
            {
                try
                {
                    using (WebClient wc = NewClient()) return wc.DownloadString(url);
                }
                catch (Exception ex)
                {
                    last = ex;
                    if (attempt < retries) Thread.Sleep(GetRetryDelayMs(ex, attempt));
                }
            }
            throw last ?? new Exception("Falha de rede.");
        }

        private static void DownloadFileWithRetry(string url, string destination, int retries)
        {
            Exception last = null;
            for (int attempt = 1; attempt <= retries; attempt++)
            {
                try
                {
                    using (WebClient wc = NewClient())
                    {
                        wc.DownloadFile(url, destination);
                        return;
                    }
                }
                catch (Exception ex)
                {
                    last = ex;
                    try { if (File.Exists(destination)) File.Delete(destination); } catch { }
                    if (attempt < retries) Thread.Sleep(GetRetryDelayMs(ex, attempt));
                }
            }
            throw last ?? new Exception("Falha de rede.");
        }

        private static int GetRetryDelayMs(Exception ex, int attempt)
        {
            int seconds = attempt == 1 ? 2 : (attempt == 2 ? 5 : 10);
            WebException web = ex as WebException;
            if (web != null)
            {
                HttpWebResponse response = web.Response as HttpWebResponse;
                if (response != null)
                {
                    string retryAfter = response.Headers["Retry-After"];
                    int parsed;
                    if (Int32.TryParse(retryAfter, out parsed) && parsed > 0)
                        seconds = Math.Min(60, parsed);
                    if ((int)response.StatusCode == 429)
                        Log("GitHub respondeu HTTP 429; aguardando " + seconds + "s antes de nova tentativa.");
                }
            }
            return seconds * 1000;
        }

        private static WebClient NewClient()
        {
            WebClient wc = new WebClient();
            wc.Encoding = Encoding.UTF8;
            wc.Headers[HttpRequestHeader.UserAgent] = "SRStudioBeta/1.2";
            wc.Headers[HttpRequestHeader.Accept] = "application/json,text/plain,*/*";
            return wc;
        }

        private static string GetString(Dictionary<string, object> d, string key)
        {
            object v;
            return d != null && d.TryGetValue(key, out v) && v != null ? Convert.ToString(v) : "";
        }
    }

    /// <summary>
    /// Tela de atualização do SR Studio (visual aprovado: azul-marinho, logo SR,
    /// etapas, barra das sete cores e "O que tem de novo"). Tudo é desenhado aqui;
    /// o trabalho continua sendo do Bootstrap e do Launcher oficiais.
    /// </summary>
    internal sealed class BetaForm : Form
    {
        // Cores do conceito aprovado.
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

        private enum View { Opening, Updating, Failed }
        private enum Step { Done, Active, Waiting }

        private static PrivateFontCollection fonts;
        private static FontFamily anton;

        private readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
        private readonly Stopwatch clock = Stopwatch.StartNew();
        private readonly DateTime startedUtc = DateTime.UtcNow;
        private readonly List<KeyValuePair<Rectangle, Action>> clickable = new List<KeyValuePair<Rectangle, Action>>();

        private View screen = View.Opening;
        private string targetVersion = "";
        private string targetLabel = "";
        private string targetName = "";
        private string installedVersion = "";
        private readonly List<string> news = new List<string>();
        private long bundleSize;
        private long deltaSize;
        private readonly HashSet<string> deltaFrom = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        private int stage; // 0 procurando, 1 baixando, 2 instalando e abrindo
        private long received;
        private long expected;
        private double progress; // 0..1
        private string remaining = "";
        private string failureText = "";
        private string failureDetail = "";
        private bool working;
        private Point dragFrom;
        private long lastBytes;
        private double lastBytesAt;
        private double bytesPerSecond;

        internal BetaForm()
        {
            Text = "SR Studio";
            StartPosition = FormStartPosition.CenterScreen;
            FormBorderStyle = FormBorderStyle.None;
            ClientSize = new Size(880, 500);
            BackColor = Navy;
            DoubleBuffered = true;
            ShowInTaskbar = true;
            KeyPreview = true;
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }
            LoadFonts();

            timer.Interval = 33;
            timer.Tick += delegate { Poll(); Invalidate(); };
            KeyDown += delegate(object sender, KeyEventArgs e)
            {
                if (e.KeyCode == Keys.Escape && screen == View.Failed) Close();
                if (e.KeyCode == Keys.Enter && screen == View.Failed) Retry();
            };
            MouseDown += OnPress;
            MouseMove += OnHover;
            Shown += async delegate { timer.Start(); await StartBetaAsync(); };
            FormClosed += delegate { timer.Stop(); };
        }

        // ------------------------------------------------------------------
        // Trabalho
        // ------------------------------------------------------------------
        private async Task StartBetaAsync()
        {
            if (working) return;
            working = true;
            screen = View.Opening;
            stage = 0;
            progress = 0;
            try
            {
                Dictionary<string, object> manifest = await Task.Run<Dictionary<string, object>>(delegate { return BetaBootstrap.ReadLatestManifestSafe(); });
                installedVersion = BetaBootstrap.InstalledVersion();
                ReadManifest(manifest);
                bool update = !String.IsNullOrWhiteSpace(targetVersion) && targetVersion != installedVersion;
                screen = update ? View.Updating : View.Opening;
                BetaBootstrap.Log(update ? "Atualizando de " + installedVersion + " para " + targetVersion : "Versão em dia: " + targetVersion);

                await Task.Run(delegate { BetaBootstrap.EnsureBootstrap(); });
                await Task.Run(delegate { BetaBootstrap.SetBetaChannel(); });
                stage = update ? 1 : 2;
                int code = await Task.Run<int>(delegate { return BetaBootstrap.RunBootstrap(); });
                if (code == 5) { BetaBootstrap.Log("O SR Studio já estava abrindo em outra janela."); Close(); return; }
                if (code != 0) throw new Exception("O Launcher retornou o código " + code + ".");
                stage = 3;
                progress = 1;
                Invalidate();
                await Task.Delay(350);
                Close();
            }
            catch (Exception ex)
            {
                BetaBootstrap.Log("Falha ao abrir/atualizar o canal Beta: " + ex.Message);
                Fail(ex.Message);
            }
            finally
            {
                working = false;
            }
        }

        private void ReadManifest(Dictionary<string, object> manifest)
        {
            targetVersion = BetaBootstrap.Text(manifest, "version");
            string label = BetaBootstrap.Text(manifest, "release_label");
            int dash = label.IndexOf(" - ", StringComparison.Ordinal);
            targetLabel = dash > 0 ? label.Substring(0, dash).Trim() : BetaBootstrap.FriendlyVersion(targetVersion);
            targetName = dash > 0 ? label.Substring(dash + 3).Trim() : "";
            if (String.IsNullOrWhiteSpace(targetLabel)) targetLabel = "Canal Beta";
            news.Clear();
            foreach (string part in Regex.Split(BetaBootstrap.Text(manifest, "notes"), @"(?<=[.!?])\s+"))
            {
                string item = part.Trim().TrimEnd('.');
                if (item.Length > 0 && news.Count < 3) news.Add(item);
            }
            bundleSize = BetaBootstrap.Number(BetaBootstrap.Child(manifest, "bundle"), "size");
            if (bundleSize <= 0) bundleSize = BetaBootstrap.Number(manifest, "size");
            Dictionary<string, object> delta = BetaBootstrap.Child(manifest, "delta");
            deltaSize = BetaBootstrap.Number(delta, "size");
            // Um pacote só serve para quem está em qualquer uma das últimas versões.
            deltaFrom.Clear();
            deltaFrom.Add(BetaBootstrap.Text(delta, "from_version"));
            object versions;
            if (delta != null && delta.TryGetValue("from_versions", out versions) && versions is System.Collections.IEnumerable && !(versions is string))
                foreach (object version in (System.Collections.IEnumerable)versions) deltaFrom.Add(Convert.ToString(version));
        }

        private void Fail(string message)
        {
            screen = View.Failed;
            string detail = BetaBootstrap.LastLauncherError();
            failureDetail = String.IsNullOrWhiteSpace(detail) ? message : detail;
            string target = String.IsNullOrWhiteSpace(targetLabel) ? "a nova versão" : "a " + targetLabel;
            string installed = BetaBootstrap.FriendlyVersion(installedVersion);
            bool lostNet = (failureDetail + " " + message).IndexOf("remote", StringComparison.OrdinalIgnoreCase) >= 0
                || (failureDetail + " " + message).IndexOf("conex", StringComparison.OrdinalIgnoreCase) >= 0
                || (failureDetail + " " + message).IndexOf("timed out", StringComparison.OrdinalIgnoreCase) >= 0
                || (failureDetail + " " + message).IndexOf("nome remoto", StringComparison.OrdinalIgnoreCase) >= 0;
            string why = lostNet ? "A internet caiu enquanto " + target + " baixava." : "A atualização para " + target + " parou no meio.";
            failureText = String.IsNullOrWhiteSpace(installed)
                ? why + " Confira a internet e tente de novo."
                : why + " Nada foi perdido: a versão que você já tinha (" + installed + ") continua funcionando.";
            Invalidate();
        }

        private void Retry()
        {
            if (working) return;
            failureText = "";
            failureDetail = "";
            Task ignored = StartBetaAsync();
        }

        private void OpenPrevious()
        {
            if (BetaBootstrap.OpenInstalled()) Close();
            else MessageBox.Show(this, "Não encontrei a versão instalada neste computador. Tente atualizar de novo.", "SR Studio", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }

        private void CopyLog()
        {
            try
            {
                Clipboard.SetText(BetaBootstrap.LogTail().Length > 0 ? BetaBootstrap.LogTail() : failureDetail);
                failureDetail = "Registro copiado. Agora é só colar na conversa com quem cuida do SR Studio.";
                Invalidate();
            }
            catch { }
        }

        private void OpenLogFolder()
        {
            try { Process.Start("explorer.exe", "\"" + BetaBootstrap.LogsDir + "\""); } catch { }
        }

        /// <summary>Acompanha o arquivo que o Launcher está baixando para mostrar o progresso de verdade.</summary>
        private void Poll()
        {
            if (screen != View.Updating || stage < 1 || stage > 2) return;
            bool isDelta;
            FileInfo file = BetaBootstrap.CurrentDownload(startedUtc, out isDelta);
            expected = isDelta || (deltaSize > 0 && deltaFrom.Contains(installedVersion ?? "")) ? deltaSize : bundleSize;
            if (file != null)
            {
                try { file.Refresh(); received = file.Exists ? file.Length : received; } catch { }
            }
            double now = clock.Elapsed.TotalSeconds;
            if (received != lastBytes)
            {
                double gap = Math.Max(.2, now - lastBytesAt);
                double rate = (received - lastBytes) / gap;
                bytesPerSecond = bytesPerSecond <= 0 ? rate : bytesPerSecond * .8 + rate * .2;
                lastBytes = received;
                lastBytesAt = now;
            }
            if (expected > 0 && received >= expected) stage = 2;
            double download = expected > 0 ? Math.Min(1.0, received / (double)expected) : 0;
            double target = stage >= 2 ? .92 + Math.Min(.06, (now - lastBytesAt) * .004) : .04 + download * .86;
            progress = Math.Max(progress, target);
            if (stage == 1 && expected > 0 && bytesPerSecond > 1 && received > 0)
            {
                double seconds = (expected - received) / bytesPerSecond;
                remaining = seconds < 45 ? "falta menos de 1 minuto" : (seconds < 90 ? "falta cerca de 1 minuto" : "faltam cerca de " + Math.Round(seconds / 60) + " minutos");
            }
            else remaining = stage >= 2 ? "quase pronto" : "";
        }

        // ------------------------------------------------------------------
        // Mouse
        // ------------------------------------------------------------------
        private void OnPress(object sender, MouseEventArgs e)
        {
            foreach (KeyValuePair<Rectangle, Action> spot in clickable)
            {
                if (spot.Key.Contains(e.Location)) { spot.Value(); return; }
            }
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

        // ------------------------------------------------------------------
        // Desenho
        // ------------------------------------------------------------------
        protected override void OnPaint(PaintEventArgs e)
        {
            Draw(e.Graphics, clock.Elapsed.TotalSeconds);
        }

        private void Draw(Graphics g, double seconds)
        {
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
            g.PixelOffsetMode = PixelOffsetMode.HighQuality;
            g.Clear(Navy);
            clickable.Clear();
            DrawHeader(g);
            if (screen == View.Failed) DrawFailure(g);
            else DrawProgress(g, seconds);
        }

        private void DrawHeader(Graphics g)
        {
            FillRound(g, Blue, new RectangleF(36, 30, 44, 44), 7);
            using (Font sr = new Font("Segoe UI", 15f, FontStyle.Bold, GraphicsUnit.Point))
                Centered(g, "SR", sr, Color.White, new RectangleF(36, 30, 44, 44));
            using (Font name = Anton(16f)) g.DrawString("SR STUDIO", name, Ink(Color.White), 90, 27);
            using (Font shop = new Font("Segoe UI Semibold", 9f, FontStyle.Regular, GraphicsUnit.Point))
                g.DrawString("Supermercado Rodrigues", shop, Ink(Brand), 92, 56);
            using (Font pill = new Font("Segoe UI", 9.5f, FontStyle.Bold, GraphicsUnit.Point))
            {
                SizeF size = g.MeasureString("Canal Beta", pill);
                RectangleF box = new RectangleF(844 - size.Width - 20, 39, size.Width + 20, 26);
                FillRound(g, Yellow, box, 13);
                Centered(g, "Canal Beta", pill, Navy, box);
            }
            if (screen == View.Failed)
            {
                RectangleF close = new RectangleF(806, 2, 72, 22);
                using (Font small = new Font("Segoe UI", 9f, FontStyle.Regular, GraphicsUnit.Point))
                    Centered(g, "Fechar  ×", small, Muted, close);
                clickable.Add(new KeyValuePair<Rectangle, Action>(Rectangle.Round(close), Close));
            }
        }

        private void DrawProgress(Graphics g, double seconds)
        {
            bool updating = screen == View.Updating;
            using (Font lead = new Font("Segoe UI Semibold", 11.5f, FontStyle.Regular, GraphicsUnit.Point))
                g.DrawString(updating ? "Atualizando para" : "Abrindo o SR Studio", lead, Ink(Soft), 34, 112);
            using (Font big = Anton(40f))
                g.DrawString(String.IsNullOrWhiteSpace(targetLabel) ? "SR STUDIO" : targetLabel.ToUpperInvariant(), big, Ink(Color.White), 30, 128);
            if (!String.IsNullOrWhiteSpace(targetName))
                using (Font sub = new Font("Segoe UI Semibold", 13f, FontStyle.Regular, GraphicsUnit.Point))
                    g.DrawString(Trim(g, targetName, sub, 440), sub, Ink(Brand), 34, 196);

            string size = expected > 0 && stage >= 1 && updating
                ? Megas(Math.Min(received, expected)) + " de " + Megas(expected) + " MB" : "";
            string[] names = updating
                ? new[] { "Versão nova encontrada", "Baixando a atualização", "Instalando e abrindo o SR Studio" }
                : new[] { "Versão em dia", "Conferindo os arquivos", "Abrindo o SR Studio" };
            Step[] states =
            {
                Step.Done,
                stage >= 2 ? Step.Done : Step.Active,
                stage >= 3 ? Step.Done : (stage == 2 ? Step.Active : Step.Waiting)
            };
            for (int i = 0; i < 3; i++)
                DrawStep(g, 36, 244 + i * 40, names[i], states[i], i == 1 ? size : "", seconds);

            // Barra das sete cores.
            RectangleF bar = new RectangleF(36, 452, 454, 12);
            FillRound(g, NavyActive, bar, 6);
            double shown = updating ? progress : (stage >= 3 ? 1 : .15 + .7 * (0.5 + 0.5 * Math.Sin(seconds * 2.2)));
            using (GraphicsPath clip = RoundPath(new RectangleF(bar.X, bar.Y, (float)(bar.Width * Math.Max(.03, shown)), bar.Height), 6))
            {
                Region old = g.Clip;
                g.SetClip(clip, CombineMode.Intersect);
                float step = bar.Width / Seven.Length;
                for (int i = 0; i < Seven.Length; i++)
                    g.FillRectangle(Ink(Seven[i]), bar.X + i * step, bar.Y, step + 1, bar.Height);
                g.Clip = old;
            }
            using (Font small = new Font("Segoe UI Semibold", 10.5f, FontStyle.Regular, GraphicsUnit.Point))
            {
                string left = updating ? Math.Round(progress * 100) + "%" + (remaining.Length > 0 ? " · " + remaining : "") : "Só um instante";
                g.DrawString(left, small, Ink(Soft), 34, 470);
                string right = updating ? "Não desligue o computador" : "";
                SizeF w = g.MeasureString(right, small);
                g.DrawString(right, small, Ink(Soft), 492 - w.Width, 470);
            }

            // O que tem de novo.
            RectangleF card = new RectangleF(516, 120, 340, 352);
            FillRound(g, NavyCard, card, 18);
            using (Font head = Anton(15f)) g.DrawString(updating ? "O QUE TEM DE NOVO" : "NESTA VERSÃO", head, Ink(Color.White), 534, 134);
            using (Font body = new Font("Segoe UI", 10.5f, FontStyle.Regular, GraphicsUnit.Point))
            {
                float y = 178;
                List<string> items = news.Count > 0 ? news : new List<string> { "Correções e melhorias para o dia a dia da loja" };
                for (int i = 0; i < items.Count; i++)
                {
                    FillRound(g, Seven[(i * 3 + 5) % Seven.Length], new RectangleF(536, y, 30, 30), 9);
                    Check(g, new RectangleF(536, y, 30, 30));
                    RectangleF text = new RectangleF(576, y + 1, 266, 96);
                    SizeF used = g.MeasureString(items[i], body, (int)text.Width);
                    g.DrawString(items[i], body, Ink(CardText), text);
                    y += Math.Max(40, Math.Min(96, used.Height) + 16);
                    if (y > 410) break;
                }
            }
            string installed = BetaBootstrap.FriendlyVersion(installedVersion);
            if (!String.IsNullOrWhiteSpace(installed))
                using (Font tiny = new Font("Segoe UI", 9f, FontStyle.Regular, GraphicsUnit.Point))
                    g.DrawString((updating ? "Instalada agora: " : "Instalada: ") + installed, tiny, Ink(Muted), 534, 442);
        }

        private void DrawStep(Graphics g, float x, float y, string text, Step state, string extra, double seconds)
        {
            RectangleF dot = new RectangleF(x, y, 28, 28);
            if (state == Step.Done)
            {
                g.FillEllipse(Ink(Green), dot);
                Check(g, dot);
            }
            else
            {
                using (Pen ring = new Pen(Ring, 3f)) g.DrawEllipse(ring, x + 1.5f, y + 1.5f, 25, 25);
                if (state == Step.Active)
                    using (Pen arc = new Pen(Blue, 3f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
                        g.DrawArc(arc, x + 1.5f, y + 1.5f, 25, 25, (float)(seconds * 360 % 360), 100);
            }
            Color color = state == Step.Waiting ? Pending : Color.White;
            using (Font font = new Font(state == Step.Active ? "Segoe UI" : "Segoe UI Semibold", 12f, state == Step.Active ? FontStyle.Bold : FontStyle.Regular, GraphicsUnit.Point))
                g.DrawString(text, font, Ink(color), x + 40, y + 2);
            if (extra.Length > 0)
                using (Font small = new Font("Segoe UI Semibold", 10.5f, FontStyle.Regular, GraphicsUnit.Point))
                {
                    SizeF w = g.MeasureString(extra, small);
                    g.DrawString(extra, small, Ink(Soft), 492 - w.Width, y + 4);
                }
        }

        private void DrawFailure(Graphics g)
        {
            RectangleF tile = new RectangleF(36, 120, 64, 64);
            FillRound(g, Red, tile, 18);
            using (Pen white = new Pen(Color.White, 3.2f) { LineJoin = LineJoin.Round, StartCap = LineCap.Round, EndCap = LineCap.Round })
            {
                g.DrawPolygon(white, new[] { new PointF(68, 134), new PointF(86, 166), new PointF(50, 166) });
                g.DrawLine(white, 68, 146, 68, 155);
                g.FillEllipse(Brushes.White, 66.2f, 159, 3.6f, 3.6f);
            }
            using (Font title = Anton(32f)) g.DrawString("A ATUALIZAÇÃO NÃO TERMINOU", title, Ink(Color.White), 116, 112);
            float y = 178;
            using (Font body = new Font("Segoe UI", 12.5f, FontStyle.Regular, GraphicsUnit.Point))
            {
                RectangleF area = new RectangleF(122, y, 690, 80);
                SizeF used = g.MeasureString(failureText, body, (int)area.Width);
                g.DrawString(failureText, body, Ink(CardText), area);
                y += used.Height + 22;
            }

            float bx = 122;
            bx = DrawButton(g, bx, y, "Tentar de novo", Blue, Retry) + 12;
            string installed = BetaBootstrap.FriendlyVersion(installedVersion);
            if (!String.IsNullOrWhiteSpace(installed))
                DrawButton(g, bx, y, "Abrir a " + installed, NavyActive, OpenPrevious);

            if (!String.IsNullOrWhiteSpace(failureDetail))
                using (Font small = new Font("Segoe UI", 9f, FontStyle.Regular, GraphicsUnit.Point))
                    g.DrawString(Trim(g, "Detalhe: " + failureDetail, small, 690), small, Ink(Muted), 122, y + 66);

            RectangleF card = new RectangleF(36, 438, 808, 44);
            FillRound(g, NavyCard, card, 16);
            using (Font note = new Font("Segoe UI Semibold", 10.5f, FontStyle.Regular, GraphicsUnit.Point))
                g.DrawString("Se acontecer de novo, mande o registro para quem cuida do SR Studio.", note, Ink(Soft), 54, 450);
            using (Font link = new Font("Segoe UI", 10.5f, FontStyle.Bold | FontStyle.Underline, GraphicsUnit.Point))
            {
                SizeF folder = g.MeasureString("Abrir a pasta", link);
                SizeF copy = g.MeasureString("Copiar o registro", link);
                float fx = 826 - folder.Width;
                float cx = fx - 14 - copy.Width;
                g.DrawString("Copiar o registro", link, Brushes.White, cx, 450);
                g.DrawString("Abrir a pasta", link, Brushes.White, fx, 450);
                clickable.Add(new KeyValuePair<Rectangle, Action>(Rectangle.Round(new RectangleF(cx, 446, copy.Width, 28)), CopyLog));
                clickable.Add(new KeyValuePair<Rectangle, Action>(Rectangle.Round(new RectangleF(fx, 446, folder.Width, 28)), OpenLogFolder));
            }
        }

        private float DrawButton(Graphics g, float x, float y, string text, Color fill, Action action)
        {
            using (Font font = new Font("Segoe UI", 12f, FontStyle.Bold, GraphicsUnit.Point))
            {
                SizeF size = g.MeasureString(text, font);
                RectangleF box = new RectangleF(x, y, size.Width + 40, 50);
                FillRound(g, fill, box, 14);
                Centered(g, text, font, Color.White, box);
                clickable.Add(new KeyValuePair<Rectangle, Action>(Rectangle.Round(box), action));
                return box.Right;
            }
        }

        // ------------------------------------------------------------------
        // Ajudantes de desenho
        // ------------------------------------------------------------------
        private static readonly Dictionary<int, SolidBrush> brushes = new Dictionary<int, SolidBrush>();

        private static Brush Ink(Color color)
        {
            SolidBrush brush;
            if (!brushes.TryGetValue(color.ToArgb(), out brush))
            {
                brush = new SolidBrush(color);
                brushes[color.ToArgb()] = brush;
            }
            return brush;
        }

        private static GraphicsPath RoundPath(RectangleF r, float radius)
        {
            float d = Math.Min(radius * 2, Math.Min(r.Width, r.Height));
            GraphicsPath path = new GraphicsPath();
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
            using (Pen pen = new Pen(Color.White, 2.6f) { StartCap = LineCap.Round, EndCap = LineCap.Round, LineJoin = LineJoin.Round })
                g.DrawLines(pen, new[]
                {
                    new PointF(r.X + r.Width * .28f, r.Y + r.Height * .52f),
                    new PointF(r.X + r.Width * .44f, r.Y + r.Height * .68f),
                    new PointF(r.X + r.Width * .73f, r.Y + r.Height * .34f)
                });
        }

        private static void Centered(Graphics g, string text, Font font, Color color, RectangleF box)
        {
            using (StringFormat format = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                g.DrawString(text, font, Ink(color), box, format);
        }

        private static string Trim(Graphics g, string text, Font font, float width)
        {
            if (g.MeasureString(text, font).Width <= width) return text;
            while (text.Length > 4 && g.MeasureString(text + "…", font).Width > width) text = text.Substring(0, text.Length - 1);
            return text.TrimEnd() + "…";
        }

        private static string Megas(long bytes)
        {
            return Math.Round(bytes / 1048576.0).ToString("0");
        }

        private static void LoadFonts()
        {
            if (fonts != null) return;
            fonts = new PrivateFontCollection();
            try
            {
                using (Stream stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("SRAnton.ttf"))
                {
                    if (stream != null)
                    {
                        byte[] data = new byte[stream.Length];
                        int read = 0;
                        while (read < data.Length) read += stream.Read(data, read, data.Length - read);
                        IntPtr memory = Marshal.AllocCoTaskMem(data.Length); // fica viva enquanto o programa roda
                        Marshal.Copy(data, 0, memory, data.Length);
                        fonts.AddMemoryFont(memory, data.Length);
                        if (fonts.Families.Length > 0) anton = fonts.Families[0];
                    }
                }
            }
            catch { anton = null; }
        }

        private static Font Anton(float points)
        {
            if (anton != null) return new Font(anton, points, FontStyle.Regular, GraphicsUnit.Point);
            return new Font("Impact", points * .92f, FontStyle.Regular, GraphicsUnit.Point);
        }

        // ------------------------------------------------------------------
        // Prévia para conferir o visual sem baixar nada (usada no CI).
        // ------------------------------------------------------------------
        internal static int RenderPreview(string state, string output)
        {
            try
            {
                using (BetaForm form = new BetaForm())
                {
                    form.targetVersion = "5.0.0-hybrid.g2beta.110";
                    form.targetLabel = "Beta 1.10";
                    form.targetName = "Visual novo do SR Studio";
                    form.installedVersion = "5.0.0-hybrid.g2beta.109";
                    form.news.Add("Menu lateral novo, com as cores de cada área");
                    form.news.Add("Abertura animada ao abrir o programa");
                    form.news.Add("Esta tela de atualização, mostrando o andamento");
                    form.expected = 117440512;
                    form.received = 39845888;
                    form.progress = .34;
                    form.remaining = "falta cerca de 1 minuto";
                    form.stage = 1;
                    form.screen = View.Updating;
                    if (state == "abrindo") { form.screen = View.Opening; form.installedVersion = form.targetVersion; form.stage = 2; }
                    if (state == "erro")
                    {
                        form.screen = View.Updating;
                        form.Fail("Unable to connect to the remote server");
                        form.failureDetail = "Unable to connect to the remote server";
                    }
                    using (Bitmap bitmap = new Bitmap(880, 500))
                    using (Graphics g = Graphics.FromImage(bitmap))
                    {
                        form.Draw(g, 1.3);
                        bitmap.Save(output, System.Drawing.Imaging.ImageFormat.Png);
                    }
                }
                return 0;
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine(ex);
                return 3;
            }
        }
    }
}
