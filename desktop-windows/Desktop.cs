using System;using System.IO;using System.Net;using System.Drawing;using System.Windows.Forms;using System.Diagnostics;using System.Threading.Tasks;using Microsoft.Web.WebView2.Core;using Microsoft.Web.WebView2.WinForms;
class Desk:Form {
 const string Home="http://127.0.0.1:8765/";readonly string root=FindRoot(),data=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"LectureMarginDesktop");readonly bool test;SplitContainer split=new SplitContainer();WebView2 app=new WebView2();TabControl tabs=new TabControl();TextBox addr=new TextBox();Label msg=new Label();CoreWebView2Environment webEnv;bool ready;string testLog; Panel browserPanel=new Panel{Dock=DockStyle.Fill}; CoreWebView2Environment terminalEnv; readonly Control[] navigation=new Control[5]; int shellCount; TabPage startPage;
 internal static string Python(string root){var p=Path.Combine(root,"runtime","python.exe");return File.Exists(p)?p:Path.Combine(root,@".venv\Scripts\python.exe");}
 static string FindRoot(){
  if(File.Exists(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"runtime","python.exe")))return AppDomain.CurrentDomain.BaseDirectory;
  var hint=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"roost-root.txt");
  for(var dir=new DirectoryInfo(AppDomain.CurrentDomain.BaseDirectory);dir!=null;dir=dir.Parent)
   if(File.Exists(Path.Combine(dir.FullName,"desktop-windows","Desktop.cs")) && File.Exists(Path.Combine(dir.FullName,"run.py")))return dir.FullName;
  if(File.Exists(hint))return File.ReadAllText(hint).Trim();
  throw new DirectoryNotFoundException("Roost 설치 폴더를 찾을 수 없습니다.");
 }
 [STAThread]static void Main(string[] args){try{Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);Application.Run(new Desk(args.Length==1&&args[0]=="--self-test"));}catch(Exception ex){File.WriteAllText(Path.Combine(Path.GetTempPath(),"LectureMargin-startup.txt"),ex.ToString());}}
 Desk(bool t){test=t;Directory.CreateDirectory(data);testLog=Path.Combine(data,"desktop-test.txt");Text="Roost";Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);Size=new Size(1360,850);MinimumSize=new Size(760,520);StartPosition=FormStartPosition.CenterScreen;Font=new Font("Malgun Gothic",10);split.Dock=DockStyle.Fill;split.SplitterWidth=6;split.BackColor=Color.FromArgb(190,208,195);Controls.Add(split);split.Panel2Collapsed=true;app.Dock=DockStyle.Fill;split.Panel1.Controls.Add(app);var bar=new TableLayoutPanel{Dock=DockStyle.Top,Height=42,ColumnCount=7,RowCount=1,BackColor=Color.Honeydew};for(int i=0;i<7;i++)bar.ColumnStyles.Add(i==3?new ColumnStyle(SizeType.Percent,100):new ColumnStyle(SizeType.Absolute,38));Action<int,string,Action> button=(i,s,act)=>{var b=new Button{Text=s,Dock=DockStyle.Fill,FlatStyle=FlatStyle.Flat};b.FlatAppearance.BorderSize=0;if(i==5)b.AccessibleName="새 도구 탭";if(i==6)b.AccessibleName="현재 탭 닫기";b.Click+=(o,e)=>act();bar.Controls.Add(b,i,0);if(i<navigation.Length)navigation[i]=b;};button(0,"←",()=>{var v=Current();if(v!=null&&v.CanGoBack)v.GoBack();});button(1,"→",()=>{var v=Current();if(v!=null&&v.CanGoForward)v.GoForward();});button(2,"↻",()=>{var v=Current();if(v!=null)v.Reload();});addr.Dock=DockStyle.Fill;bar.Controls.Add(addr,3,0);navigation[3]=addr;addr.KeyDown+=(o,e)=>{if(e.KeyCode==Keys.Enter){e.SuppressKeyPress=true;Go();}};button(4,"↵",Go);button(5,"＋",ShowStart);button(6,"×",CloseTab);tabs.Dock=DockStyle.Fill;tabs.SelectedIndexChanged+=(o,e)=>Sync();split.Panel2.Controls.Add(browserPanel);browserPanel.Controls.Add(tabs);browserPanel.Controls.Add(bar);msg.Dock=DockStyle.Bottom;msg.Height=25;msg.Text="  Roost 전용 브라우저";browserPanel.Controls.Add(msg);Shown+=async(o,e)=>{try{await Init();}catch(Exception ex){if(test){File.WriteAllText(testLog,"FAIL "+ex.GetType().Name+" "+ex.Message);Close();}else MessageBox.Show("앱을 시작하지 못했어요. "+ex.Message,"Roost");}};}
 bool Local(string s){Uri u;return Uri.TryCreate(s,UriKind.Absolute,out u)&&u.Scheme=="http"&&u.Host=="127.0.0.1"&&u.Port==8765;}
 bool External(string s){Uri u;return Uri.TryCreate(s,UriKind.Absolute,out u)&&u.Scheme=="https"&&!u.IsLoopback&&u.UserInfo.Length==0;}
 async Task<bool> Healthy(){try{using(var w=new WebClient()){string html=await w.DownloadStringTaskAsync(Home);return html.Contains("/study-workspace.js");}}catch(WebException){return false;}}
 async Task Init(){if(!await Healthy()){var psi=new ProcessStartInfo(Python(root),"\""+Path.Combine(root,"desktop_launcher.py")+"\" --supervise"){WorkingDirectory=root,UseShellExecute=false,CreateNoWindow=true};var proc=Process.Start(psi);bool ok=false;for(int i=0;i<150;i++){await Task.Delay(300);if(await Healthy()){ok=true;break;}if(proc.HasExited)break;}if(!ok)throw new Exception("Roost 서버 연결 실패");}
 var localEnv=await CoreWebView2Environment.CreateAsync(null,Path.Combine(data,"App"));terminalEnv=await CoreWebView2Environment.CreateAsync(null,Path.Combine(data,"Terminal"));webEnv=await CoreWebView2Environment.CreateAsync(null,Path.Combine(data,"Browser"));await app.EnsureCoreWebView2Async(localEnv);var c=app.CoreWebView2;c.Settings.AreHostObjectsAllowed=false;
 bool agentPage = true, restorePanel = false;
 c.SourceChanged += (sender, args) => {
     Uri uri;
     bool next = Uri.TryCreate(c.Source, UriKind.Absolute, out uri) && Local(c.Source)
         && uri.AbsolutePath == "/" && (uri.Fragment == "#agent" || uri.Fragment == "");
     if (next == agentPage) return;
     agentPage = next;
     if (!next) { restorePanel = !split.Panel2Collapsed; split.Panel2Collapsed = true; }
     else if (restorePanel) { restorePanel = false; ShowSide(); }
 };
 c.NavigationStarting+=(o,e)=>{if(!Local(e.Uri)){e.Cancel=true;if(External(e.Uri))BeginInvoke(new Action(async()=>await Open(e.Uri,true)));}};c.NewWindowRequested+=(o,e)=>{e.Handled=true;if(External(e.Uri))BeginInvoke(new Action(async()=>await Open(e.Uri,true)));else if(Local(e.Uri))Process.Start(new ProcessStartInfo(e.Uri){UseShellExecute=true});};c.WebMessageReceived+=async(o,e)=>{if(!Local(e.Source)||new Uri(e.Source).AbsolutePath!="/")return;string v;try{v=e.TryGetWebMessageAsString();}catch{return;}if(v=="panel:toggle"){if(split.Panel2Collapsed){if(tabs.TabCount==0)ShowStart();else ShowSide();}else split.Panel2Collapsed=true;return;}if(v=="terminal:"){await OpenTerminal();return;}if(v=="browser:")await Open("",true);else if(v.StartsWith("browser:")&&External(v.Substring(8)))await Open(v.Substring(8),true);};await c.AddScriptToExecuteOnDocumentCreatedAsync(@"if(window===top&&location.origin==='http://127.0.0.1:8765'&&location.pathname==='/'){function openNative(url){if(document.body.classList.contains('wp-visible'))document.querySelector('#wp-open')?.click();chrome.webview.postMessage('browser:'+url)}document.addEventListener('click',e=>{if(e.target.closest?.('#wp-open')&&!document.body.classList.contains('wp-visible')){e.preventDefault();e.stopImmediatePropagation();chrome.webview.postMessage('panel:toggle');return}if(e.target.closest?.('[data-go=term]')){e.preventDefault();e.stopImmediatePropagation();document.querySelector('#wp-open')?.click();chrome.webview.postMessage('terminal:');return}if(e.target.closest?.('[data-go=web]')){e.preventDefault();e.stopImmediatePropagation();openNative('')}},true);window.addEventListener('DOMContentLoaded',()=>{window.deskOpenBrowser=openNative;const hint=document.querySelector('[data-go=term] small');if(hint)hint.textContent='이 PC의 작업 폴더에서 PowerShell 열기'})}");c.Navigate(Home+"#agent");if(test){for(int i=0;i<100;i++){await Task.Delay(200);if(await c.ExecuteScriptAsync("typeof window.deskOpenBrowser==='function' && !!document.querySelector('#study-desk')")=="true")break;}await c.ExecuteScriptAsync("window.deskOpenBrowser('https://www.naver.com/')");bool ok=false;for(int i=0;i<140;i++){await Task.Delay(250);var v=Current();if(v!=null&&v.CoreWebView2!=null&&await v.ExecuteScriptAsync("location.hostname.endsWith('naver.com') && document.body?.innerText.length>50 && !!document.querySelector('input[name=query],#query')")=="true"){ok=true;break;}}bool terminals=await VerifyTerminalTabs();File.WriteAllText(testLog,ok&&terminals?"PASS native browser, two independent PowerShell tabs, close and restore browser":"FAIL browser="+ok+" terminals="+terminals);Close();}}
 async Task<bool> VerifyTerminalTabs()
 {
     var browser = Current();
     ShowStart();
     if (tabs.SelectedTab != startPage || startPage == null) return false;
     CloseTab();
     await OpenTerminal();
     var first = tabs.SelectedTab;
     await OpenTerminal();
     var second = tabs.SelectedTab;
     var firstShell = first.Controls[0] as TerminalPanel;
     var secondShell = second.Controls[0] as TerminalPanel;
     if (first == second || firstShell == null || secondShell == null) return false;
     for (int i = 0; i < 60 && (!firstShell.HasShell || !secondShell.HasShell); i++) await Task.Delay(100);
     bool running = firstShell.HasShell && secondShell.HasShell;
     CloseTab();
     tabs.SelectedTab = first;
     bool keptFirst = firstShell.HasShell && secondShell.IsDisposed;
     CloseTab();
     return running && keptFirst && firstShell.IsDisposed && Current() == browser;
 }
 WebView2 Current(){return tabs.SelectedTab==null?null:tabs.SelectedTab.Tag as WebView2;}
 void ShowSide()
 {
     if (!split.Panel2Collapsed) return;
     split.Panel2Collapsed = false;
     if (!ready) { split.SplitterDistance = (int)(split.Width * .61); ready = true; }
 }
 void Sync()
 {
     var view = Current();
     foreach (var control in navigation) control.Visible = view != null;
     msg.Visible = view != null;
     addr.Text = view != null && view.Source != null && view.Source.Scheme == "https" ? view.Source.AbsoluteUri : "";
 }
 void ShowStart()
 {
     ShowSide();
     if (startPage == null) {
         startPage = new TabPage("시작") { BackColor = Color.FromArgb(248, 251, 248) };
         var layout = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 3, RowCount = 3 };
         layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 12));
         layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 76));
         layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 12));
         layout.RowStyles.Add(new RowStyle(SizeType.Percent, 48));
         layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
         layout.RowStyles.Add(new RowStyle(SizeType.Percent, 52));
         var actions = new TableLayoutPanel { Dock = DockStyle.Top, AutoSize = true, ColumnCount = 1 };
         actions.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
         AddStartAction(actions, "새 터미널", "이 PC의 PowerShell 열기", async () => await OpenTerminal());
         AddStartAction(actions, "브라우저", "새 웹페이지 탭 열기", async () => await Open("", true));
         AddStartAction(actions, "더 많은 도구", "편집기와 학습 도구 보기", async () => {
             split.Panel2Collapsed = true;
             await app.ExecuteScriptAsync("window.deskShowWorkTools?.()");
         });
         layout.Controls.Add(actions, 1, 1);
         startPage.Controls.Add(layout);
         tabs.TabPages.Add(startPage);
     }
     tabs.SelectedTab = startPage;
 }
 static void AddStartAction(TableLayoutPanel actions, string label, string description, Action clicked)
 {
     var button = new Button {
         Text = label + Environment.NewLine + description, AccessibleName = label,
         TextAlign = ContentAlignment.MiddleLeft, Dock = DockStyle.Top, Height = 57,
         BackColor = Color.White, ForeColor = Color.FromArgb(37, 59, 46),
         Margin = new Padding(0, 0, 0, 8), Padding = new Padding(12, 0, 8, 0),
         FlatStyle = FlatStyle.Flat
     };
     button.FlatAppearance.BorderColor = Color.FromArgb(199, 215, 203);
     button.Click += (sender, e) => clicked();
     actions.Controls.Add(button, 0, actions.RowCount++);
 }
 async Task OpenTerminal()
 {
     ShowSide();
     if (tabs.TabCount - (startPage == null ? 0 : 1) >= 12) return;
     var terminal = new TerminalPanel(root, () => split.Panel2Collapsed = true);
     var page = new TabPage("PowerShell " + (++shellCount));
     page.Controls.Add(terminal);
     tabs.TabPages.Insert(startPage == null ? tabs.TabCount : tabs.TabPages.IndexOf(startPage), page);
     tabs.SelectedTab = page;
     await terminal.Open(terminalEnv);
 }
 async Task Open(string url,bool fresh){try{ShowSide();var v=Current();if(v==null||fresh){if(tabs.TabCount-(startPage==null?0:1)>=12)return;var page=new TabPage("새 탭");v=new WebView2{Dock=DockStyle.Fill};page.Tag=v;page.Controls.Add(v);tabs.TabPages.Insert(startPage == null ? tabs.TabCount : tabs.TabPages.IndexOf(startPage), page);tabs.SelectedTab=page;await v.EnsureCoreWebView2Async(webEnv);if(v.IsDisposed)return;var c=v.CoreWebView2;c.Settings.IsWebMessageEnabled=false;c.Settings.AreHostObjectsAllowed=false;
 bool agentPage = true, restorePanel = false;
 c.SourceChanged += (sender, args) => {
     Uri uri;
     bool next = Uri.TryCreate(c.Source, UriKind.Absolute, out uri) && Local(c.Source)
         && uri.AbsolutePath == "/" && (uri.Fragment == "#agent" || uri.Fragment == "");
     if (next == agentPage) return;
     agentPage = next;
     if (!next) { restorePanel = !split.Panel2Collapsed; split.Panel2Collapsed = true; }
     else if (restorePanel) { restorePanel = false; ShowSide(); }
 };
 c.NavigationStarting+=(o,e)=>{if(!External(e.Uri)&&e.Uri!="about:blank")e.Cancel=true;};c.SourceChanged+=(o,e)=>{if(Current()==v)Sync();};c.DocumentTitleChanged+=(o,e)=>{var s=c.DocumentTitle;page.Text=String.IsNullOrWhiteSpace(s)?"새 탭":s.Substring(0,Math.Min(18,s.Length));};c.NewWindowRequested+=(o,e)=>{e.Handled=true;if(External(e.Uri))BeginInvoke(new Action(async()=>await Open(e.Uri,true)));};c.PermissionRequested+=(o,e)=>e.State=CoreWebView2PermissionState.Deny;}
 if(url.Length>0&&External(url))v.CoreWebView2.Navigate(url);else addr.Focus();}catch(Exception){msg.Text="  브라우저 탭을 열지 못했어요.";}}
 void Go(){string s=addr.Text.Trim();if(!s.Contains(":"))s="https://"+s;if(!External(s)){msg.Text="  외부 HTTPS 주소를 입력하세요.";return;}var v=Current();if(v!=null&&v.CoreWebView2!=null)v.CoreWebView2.Navigate(s);}void CloseTab(){var pg=tabs.SelectedTab;if(pg!=null){if(pg==startPage)startPage=null;tabs.TabPages.Remove(pg);pg.Dispose();}if(tabs.TabCount==0)split.Panel2Collapsed=true;Sync();}
}
