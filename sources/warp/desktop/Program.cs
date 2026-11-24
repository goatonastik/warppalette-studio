using System;
using System.Drawing;
using System.Diagnostics;
using System.IO;
using System.IO.Pipes;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal static class Program
{
    [STAThread]
    private static void Main()
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new StudioWindow());
    }
}

internal sealed class StudioWindow : Form
{
    private const string StudioUrl = "https://warp-studio.local/index.html";
    private const string PipeName = "WarpStudio-CellPaletteStudio-v1";
    private static readonly Regex TransferId = new Regex(@"\A[0-9a-f]{32}\z");
    private const int PaletteChunkSize = 256 * 1024;
    private const long MaxPaletteBytes = 512L * 1024 * 1024;
    private readonly WebView2 view = new WebView2 { Dock = DockStyle.Fill };
    private Process updater;
    private readonly Timer updateTimer = new Timer { Interval = 250 };
    private string updateSignal;
    private bool closeApproved;
    private bool checkingClose;
    private bool updaterRequestedClose;
    private FileStream paletteUpload;
    private string paletteId;

    internal StudioWindow()
    {
        Text = "Warp Studio " + Application.ProductVersion;
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        AutoScaleMode = AutoScaleMode.Dpi;
        ClientSize = new Size(1400, 900);
        MinimumSize = new Size(720, 520);
        StartPosition = FormStartPosition.CenterScreen;
        Rectangle workArea = Screen.PrimaryScreen.WorkingArea;
        if (Width > workArea.Width || Height > workArea.Height) WindowState = FormWindowState.Maximized;
        Controls.Add(view);
        Shown += Initialize;
        FormClosing += CheckUnsavedProject;
        updateTimer.Tick += WatchUpdate;
        FormClosed += (s, e) => {
            updateTimer.Dispose();
            ClearPaletteUpload();
        };
    }

    private async void Initialize(object sender, EventArgs args)
    {
        try
        {
            string assets = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "app");
            if (!File.Exists(Path.Combine(assets, "index.html")))
                throw new FileNotFoundException("Extract the whole Warp Studio ZIP before starting the app.");

            string data = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "Warp Studio", "WebView2");
            var environment = await CoreWebView2Environment.CreateAsync(null, data);
            if (IsDisposed) return;
            await view.EnsureCoreWebView2Async(environment);
            if (IsDisposed) return;

            var browser = view.CoreWebView2;
            browser.Settings.AreDevToolsEnabled = false;
            browser.Settings.AreHostObjectsAllowed = false;
            browser.NavigationStarting += (s, e) => e.Cancel = !String.Equals(e.Uri, StudioUrl, StringComparison.Ordinal);
            browser.NewWindowRequested += (s, e) => e.Handled = true;
            browser.SetVirtualHostNameToFolderMapping("warp-studio.local", assets, CoreWebView2HostResourceAccessKind.Deny);
            browser.WebMessageReceived += HandleStudioMessage;
            new RecentProjects(browser, StudioUrl, browser.Environment.UserDataFolder);
            browser.DownloadStarting += ChooseImageExportPath;
            await browser.AddScriptToExecuteOnDocumentCreatedAsync("window.warpStudioDesktop = true;");
            if (IsDisposed) return;
            browser.Navigate(StudioUrl);
        }
        catch (WebView2RuntimeNotFoundException)
        {
            ShowStartError("Install the Microsoft Edge WebView2 Runtime, then reopen Warp Studio. The standalone HTML is also available in the release.");
        }
        catch (Exception error)
        {
            ShowStartError(error.Message);
        }
    }

    private void ChooseImageExportPath(object sender, CoreWebView2DownloadStartingEventArgs args)
    {
        var download = args.DownloadOperation;
        if (!download.Uri.StartsWith("blob:https://warp-studio.local/", StringComparison.Ordinal)) return;
        string extension = Path.GetExtension(args.ResultFilePath).ToLowerInvariant();
        if (extension != ".png" && extension != ".jpg" && extension != ".webp" && extension != ".psd") return;

        var deferral = args.GetDeferral();
        args.Handled = true;
        try
        {
            BeginInvoke((Action)(() => {
                try
                {
                    using (var dialog = new SaveFileDialog {
                        Title = "Export Warp image",
                        FileName = Path.GetFileName(args.ResultFilePath),
                        DefaultExt = extension.Substring(1),
                        Filter = "Image (*" + extension + ")|*" + extension,
                        AddExtension = true,
                        OverwritePrompt = true,
                        RestoreDirectory = true
                    })
                    {
                        if (dialog.ShowDialog(this) == DialogResult.OK) args.ResultFilePath = dialog.FileName;
                        else args.Cancel = true;
                    }
                }
                catch (Exception error)
                {
                    args.Cancel = true;
                    if (!IsDisposed && !Disposing)
                        MessageBox.Show(this, error.Message, "Could not export the image",
                            MessageBoxButtons.OK, MessageBoxIcon.Error);
                }
                finally { deferral.Complete(); }
            }));
        }
        catch (InvalidOperationException)
        {
            args.Cancel = true;
            deferral.Complete();
        }
    }

    private void StartUpdater()
    {
        if (updater != null && !updater.HasExited) return;
        try
        {
            string script = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "Update-Studio.ps1");
            updateSignal = Path.Combine(Path.GetTempPath(), "Studio-close-" + Guid.NewGuid().ToString("N") + ".signal");
            string arguments = "-NoProfile -ExecutionPolicy Bypass -File \"" + script +
                "\" -App Warp -ProcessId " + Process.GetCurrentProcess().Id +
                " -Executable \"" + Application.ExecutablePath + "\" -CloseSignal \"" + updateSignal + "\"";
            updater = Process.Start(new ProcessStartInfo("powershell.exe", arguments) {
                UseShellExecute = false, CreateNoWindow = true
            });
            updateTimer.Start();
        }
        catch (Exception error)
        {
            Report(error.Message);
        }
    }

    private void WatchUpdate(object sender, EventArgs args)
    {
        if (updater.HasExited)
        {
            updateTimer.Stop();
            return;
        }
        if (!File.Exists(updateSignal)) return;
        updateTimer.Stop();
        updaterRequestedClose = true;
        Close();
    }

    private async void CheckUnsavedProject(object sender, FormClosingEventArgs args)
    {
        if (closeApproved || view.CoreWebView2 == null) return;
        args.Cancel = true;
        if (checkingClose) return;
        checkingClose = true;
        try
        {
            string dirty = await view.CoreWebView2.ExecuteScriptAsync(
                "typeof window.warpStudioHasUnsavedChanges === 'function' && window.warpStudioHasUnsavedChanges()");
            if (dirty != "false" && MessageBox.Show(this,
                "The open project may have unsaved changes. Close Warp Studio anyway?",
                Text, MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes)
            {
                CancelUpdateClose();
                return;
            }
            closeApproved = true;
            BeginInvoke(new Action(Close));
        }
        catch (Exception error)
        {
            CancelUpdateClose();
            MessageBox.Show(this, error.Message, Text, MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
        finally { checkingClose = false; }
    }

    private void CancelUpdateClose()
    {
        if (!updaterRequestedClose) return;
        updaterRequestedClose = false;
        try { File.Delete(updateSignal); }
        catch (IOException error) { Report(error.Message); }
    }

    private async void HandleStudioMessage(object sender, CoreWebView2WebMessageReceivedEventArgs args)
    {
        if (args.Source != StudioUrl) return;
        string message;
        try { message = args.TryGetWebMessageAsString(); }
        catch (ArgumentException) { return; }
        if (message == "check-for-update")
        {
            StartUpdater();
            return;
        }
        if (!message.StartsWith("palette-", StringComparison.Ordinal)) return;
        var parts = message.Split(new[] { ':' }, 3);
        if (parts.Length < 2 || !TransferId.IsMatch(parts[1])) return;
        string id = parts[1];
        try
        {
            if (parts[0] == "palette-start")
            {
                ClearPaletteUpload();
                string folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "Warp Studio", "Palette Layers");
                Directory.CreateDirectory(folder);
                paletteUpload = new FileStream(Path.Combine(folder, id + ".partial"), FileMode.CreateNew, FileAccess.Write);
                paletteId = id;
                ReportPalette(id, "ready", PaletteChunkSize.ToString(System.Globalization.CultureInfo.InvariantCulture));
                return;
            }
            else
            {
                if (paletteUpload == null || id != paletteId) return;
                switch (parts[0])
                {
                    case "palette-data":
                        if (parts.Length != 3 || parts[2].Length > (PaletteChunkSize + 2) / 3 * 4)
                            throw new IOException("The PNG transfer chunk has an invalid size.");
                        byte[] data = Convert.FromBase64String(parts[2]);
                        if (data.Length == 0 || data.Length > PaletteChunkSize || paletteUpload.Length + data.Length > MaxPaletteBytes)
                            throw new IOException("The PNG exceeds the local transfer size limit.");
                        paletteUpload.Write(data, 0, data.Length);
                        break;
                    case "palette-send":
                        if (paletteUpload.Length == 0) throw new IOException("The PNG transfer is empty.");
                        string partial = paletteUpload.Name;
                        string png = Path.ChangeExtension(partial, ".png");
                        paletteUpload.Dispose();
                        File.Move(partial, png);
                        paletteUpload = null;
                        paletteId = null;
                        await SendLayer(id, png, parts.Length == 3 && parts[2] == "new");
                        return;
                    case "palette-cancel":
                        ClearPaletteUpload();
                        return;
                    default:
                        return;
                }
            }
            ReportPalette(id, "ready", "");
        }
        catch (Exception error)
        {
            if (id == paletteId) ClearPaletteUpload();
            ReportPalette(id, "error", "Could not transfer the PNG. " + error.Message);
        }
    }

    private void ClearPaletteUpload()
    {
        if (paletteUpload == null) return;
        var upload = paletteUpload;
        paletteUpload = null;
        paletteId = null;
        try
        {
            string path = upload.Name;
            upload.Dispose();
            File.Delete(path);
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }

    private async Task SendLayer(string id, string path, bool newImage)
    {
        try
        {
            using (var pipe = new NamedPipeClientStream(".", PipeName, PipeDirection.InOut, PipeOptions.Asynchronous))
            {
                await pipe.ConnectAsync(2500);
                using (var reader = new StreamReader(pipe))
                using (var writer = new StreamWriter(pipe) { NewLine = "\n", AutoFlush = true })
                {
                    await writer.WriteLineAsync(id + (newImage ? " new" : ""));
                    var reply = reader.ReadLineAsync();
                    if (await Task.WhenAny(reply, Task.Delay(15000)) != reply)
                        throw new IOException("Cell Palette Studio did not confirm the transfer. Check its Layers tab before retrying.");
                    string result = await reply;
                    if (result == "OK") ReportPalette(id, "success", newImage ?
                        "Added Warp artwork as a new Palette image." : "Added Warp artwork as a layer in Palette.");
                    else ReportPalette(id, "error", (newImage && result == "Invalid layer transfer." ?
                        "Adding a new image requires Cell Palette Studio 1.13.1 or later." :
                        result ?? "Cell Palette Studio closed the transfer.") + " PNG saved to " + path);
                }
            }
        }
        catch (TimeoutException)
        {
            ReportPalette(id, "error", "Could not reach Cell Palette Studio. Open version 1.11.0 or later and select a base image, or wait if it is busy. PNG saved to " + path);
        }
        catch (Exception error)
        {
            ReportPalette(id, "error", error.Message + " PNG saved to " + path);
        }
    }

    private void Report(string message)
    {
        if (IsDisposed || Disposing || view.IsDisposed) return;
        try
        {
            if (view.CoreWebView2 != null) view.CoreWebView2.PostWebMessageAsString(message);
        }
        catch (InvalidOperationException) { }
        catch (System.Runtime.InteropServices.COMException) { }
    }

    private void ReportPalette(string id, string state, string message)
    {
        Report("palette-result:" + id + ":" + state + ":" + message);
    }

    private void ShowStartError(string message)
    {
        if (IsDisposed) return;
        MessageBox.Show(this, message, Text, MessageBoxButtons.OK, MessageBoxIcon.Error);
        Close();
    }
}
