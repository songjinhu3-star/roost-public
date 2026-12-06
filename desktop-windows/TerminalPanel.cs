using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Windows.Forms;
using System.Threading.Tasks;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

sealed class TerminalPanel : UserControl
{
    readonly string root;
    readonly string html = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, @"terminal\index.html");
    readonly WebView2 view = new WebView2 { Dock = DockStyle.Fill };
    readonly Button restart = new Button { Text = "새 세션", Dock = DockStyle.Right, Width = 80, Visible = false };
    readonly Label status = new Label { Text = "PowerShell", Dock = DockStyle.Fill, TextAlign = ContentAlignment.MiddleLeft };
    Process process;
    Task initialization;
    bool runningPage;
    internal bool HasShell { get { return process != null; } }

    public TerminalPanel(string projectRoot, Action hide)
    {
        root = projectRoot;
        Dock = DockStyle.Fill;
        var header = new Panel { Dock = DockStyle.Top, Height = 40, Padding = new Padding(8, 4, 4, 4) };
        var close = new Button { Dock = DockStyle.Right, Width = 85, Text = "패널 접기" };
        close.Click += (s, e) => hide();
        restart.Click += (s, e) => StartShell();
        header.Controls.Add(status);
        header.Controls.Add(restart);
        header.Controls.Add(close);
        Controls.Add(view);
        Controls.Add(header);
    }

    public async Task Open(CoreWebView2Environment environment)
    {
        try {
            if (initialization == null) initialization = Initialize(environment);
            await initialization;
            view.Focus();
            if (runningPage) await view.ExecuteScriptAsync("terminal.focus()");
        } catch (Exception ex) {
            initialization = null;
            status.Text = "터미널을 열 수 없어요. " + ex.Message;
        }
    }

    async Task Initialize(CoreWebView2Environment environment)
    {
        if (!File.Exists(html)) throw new FileNotFoundException("터미널 화면 파일이 없습니다.", html);
        await view.EnsureCoreWebView2Async(environment);
        var core = view.CoreWebView2;
        if (IsDisposed || core == null) return;
        var address = new Uri("https://terminal.lecture-margin.invalid/index.html");
        core.SetVirtualHostNameToFolderMapping(address.Host, Path.GetDirectoryName(html), CoreWebView2HostResourceAccessKind.Deny);
        core.Settings.AreHostObjectsAllowed = false;
        core.Settings.AreBrowserAcceleratorKeysEnabled = false;
        core.Settings.AreDefaultContextMenusEnabled = false;
        core.NavigationStarting += (s, e) => { if (new Uri(e.Uri) != address || runningPage) e.Cancel = true; };
        core.NewWindowRequested += (s, e) => e.Handled = true;
        core.PermissionRequested += (s, e) => e.State = CoreWebView2PermissionState.Deny;
        core.WebMessageReceived += (s, e) => {
            if (new Uri(e.Source) != address) return;
            string message = e.TryGetWebMessageAsString();
            if (message == "ready") {
                if (!runningPage) { runningPage = true; StartShell(); }
            } else if (process != null) {
                try { process.StandardInput.WriteLine(message); }
                catch (IOException) { /* The exit notification updates the UI. */ }
            }
        };
        core.Navigate(address.AbsoluteUri);
    }

    void StartShell()
    {
        if (process != null) return;
        var start = new ProcessStartInfo(Desk.Python(root),
            "-u \"" + Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "terminal_host.py") + "\"") {
            WorkingDirectory = root, UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true
        };
        start.EnvironmentVariables["PYTHONUTF8"] = "1";
        var child = new Process { StartInfo = start };
        child.SynchronizingObject = this;
        child.OutputDataReceived += (s, e) => {
            if (child == process && e.Data != null) view.CoreWebView2.PostWebMessageAsString(e.Data);
            if (child == process && e.Data == null) {
                process = null;
                child.Dispose();
                restart.Visible = true;
                status.Text = "PowerShell · 세션 종료";
                view.CoreWebView2.PostWebMessageAsString("!세션을 마쳤습니다. 새 세션을 열 수 있어요.");
            }
        };
        child.ErrorDataReceived += (s, e) => {
            if (e.Data != null && !IsDisposed) view.CoreWebView2.PostWebMessageAsString("!" + e.Data);
        };
        try {
            child.Start();
            process = child;
            child.BeginErrorReadLine();
            child.BeginOutputReadLine();
            restart.Visible = false;
            status.Text = "❯_  PowerShell";
            view.ExecuteScriptAsync("send({type:'resize', cols:terminal.cols, rows:terminal.rows}); terminal.focus()");
            view.Focus();
        } catch (Exception ex) {
            child.Dispose();
            process = null;
            restart.Visible = true;
            status.Text = "터미널 시작 실패 · " + ex.Message;
        }
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing && process != null) {
            var child = process;
            process = null;
            child.StandardInput.Close();
            child.Dispose();
        }
        base.Dispose(disposing);
    }
}
