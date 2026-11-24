using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Web.Script.Serialization;
using Microsoft.Web.WebView2.Core;

internal sealed class RecentProjects
{
    private const int Limit = 10;
    private readonly CoreWebView2 browser;
    private readonly string editorUrl;
    private readonly string historyFile;
    private readonly JavaScriptSerializer json = new JavaScriptSerializer();

    internal RecentProjects(CoreWebView2 browser, string editorUrl, string appData)
    {
        this.browser = browser;
        this.editorUrl = editorUrl;
        historyFile = Path.Combine(appData, "Recent Projects.txt");
        browser.WebMessageReceived += Receive;
        browser.DownloadStarting += WatchProjectSave;
    }

    private static bool IsProjectPath(string path)
    {
        if (String.IsNullOrEmpty(path) || !Path.IsPathRooted(path)) return false;
        return String.Equals(Path.GetExtension(path), ".warp", StringComparison.OrdinalIgnoreCase);
    }

    private static string Id(string path)
    {
        using (var sha = SHA256.Create())
            return Convert.ToBase64String(sha.ComputeHash(Encoding.UTF8.GetBytes(path.ToUpperInvariant())));
    }

    private IEnumerable<string> Paths()
    {
        if (!File.Exists(historyFile)) return Enumerable.Empty<string>();
        return File.ReadLines(historyFile).Where(IsProjectPath).Distinct(StringComparer.OrdinalIgnoreCase).Take(Limit);
    }

    private void Publish()
    {
        var projects = Paths().Select(path => new { id = Id(path), name = Path.GetFileName(path), directory = Path.GetDirectoryName(path) }).ToArray();
        if (browser.Source == editorUrl) browser.PostWebMessageAsJson(json.Serialize(new { type = "recent-projects", projects }));
    }

    private void Remember(string path)
    {
        if (!IsProjectPath(path) || !File.Exists(path)) return;
        Directory.CreateDirectory(Path.GetDirectoryName(historyFile));
        string temporary = historyFile + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            File.WriteAllLines(temporary, new[] { path }.Concat(
                Paths().Where(item => !String.Equals(item, path, StringComparison.OrdinalIgnoreCase))).Take(Limit));
            if (File.Exists(historyFile)) File.Replace(temporary, historyFile, null);
            else File.Move(temporary, historyFile);
        }
        finally
        {
            File.Delete(temporary);
        }
        Publish();
    }

    private void Report(string message, string id)
    {
        Post(new { type = "recent-error", message, id });
    }

    private void Post(object message)
    {
        try
        {
            if (browser.Source == editorUrl) browser.PostWebMessageAsJson(json.Serialize(message));
        }
        catch (InvalidOperationException) { }
        catch (System.Runtime.InteropServices.COMException) { }
    }

    private void Receive(object sender, CoreWebView2WebMessageReceivedEventArgs args)
    {
        if (args.Source != editorUrl) return;
        string message;
        try { message = args.TryGetWebMessageAsString(); }
        catch (ArgumentException) { return; }
        if (!message.StartsWith("recent-", StringComparison.Ordinal)) return;
        var command = message.Split(new[] { ':' }, 2);
        string id = command.Length == 2 ? command[1] : null;
        try
        {
            if (message == "recent-list") Publish();
            else if (message == "recent-remember" && args.AdditionalObjects.Count == 1)
            {
                var file = args.AdditionalObjects[0] as CoreWebView2File;
                if (file != null) Remember(file.Path);
            }
            else if (id != null && (command[0] == "recent-open" || command[0] == "recent-used"))
            {
                string path = Paths().FirstOrDefault(item => Id(item) == id);
                if (path == null || !File.Exists(path))
                {
                    Report("This project is no longer at its saved location. Use Open project to find it.", id);
                    return;
                }
                if (command[0] == "recent-used") Remember(path);
                else if (browser.Source == editorUrl)
                {
                    var handle = browser.Environment.CreateWebFileSystemFileHandle(path, CoreWebView2FileSystemHandlePermission.ReadOnly);
                    browser.PostWebMessageAsJson(json.Serialize(new { type = "recent-project", id }), new List<object> { handle });
                }
            }
        }
        catch (Exception error)
        {
            Report("Could not access Recent Projects. " + error.Message, id);
        }
    }

    private void WatchProjectSave(object sender, CoreWebView2DownloadStartingEventArgs args)
    {
        var operation = args.DownloadOperation;
        if (!operation.Uri.StartsWith("blob:https://warp-studio.local/", StringComparison.Ordinal) ||
            !String.Equals(Path.GetExtension(args.ResultFilePath), ".warp", StringComparison.OrdinalIgnoreCase)) return;
        EventHandler<object> finished = null;
        finished = (s, e) =>
        {
            if (operation.State == CoreWebView2DownloadState.InProgress) return;
            operation.StateChanged -= finished;
            bool saved = operation.State == CoreWebView2DownloadState.Completed;
            Post(new { type = "project-save-result", url = operation.Uri, saved });
            if (!saved) return;
            try { Remember(operation.ResultFilePath); }
            catch (Exception error) { Report("The project was saved. Could not update Recent Projects. " + error.Message, null); }
        };
        operation.StateChanged += finished;
    }
}
