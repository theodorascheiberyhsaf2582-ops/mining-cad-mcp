// Local .NET Framework host. The WebView receives only bundled HTML on about:blank.
using System;
using System.IO;
using System.IO.MemoryMappedFiles;
using System.Drawing;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Security.Principal;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Reflection;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
[assembly: AssemblyTitle("矿山模型工作台")]
[assembly: AssemblyProduct("Mining CAD")]
[assembly: AssemblyDescription("井巷联用、道路三维与工作副本管理")]
[assembly: AssemblyVersion("2.9.16.0")]
[assembly: AssemblyFileVersion("2.9.16.0")]

internal sealed class MiningDesk : Form {
    private const string Title="矿山模型工作台";
    private readonly string root=AppDomain.CurrentDomain.BaseDirectory;
    private readonly string work, diagnosis;
    private readonly WebView2 view=new WebView2();
    private readonly UTF8Encoding utf8=new UTF8Encoding(false,true);
    private readonly SemaphoreSlim outgoing=new SemaphoreSlim(1,1);
    private Label loading;
    private Process worker;
    private Stream input;
    private bool closing, canClose, failed, ready;
    private int sent, returned;
    private string origin="";
    private readonly bool roadTest;
    private readonly bool showCase,showReports;
    private readonly string followSession;
    private readonly int followAxis;
    private readonly bool showLive,showFacilities;
    private readonly string exercise;
    private NotifyIcon tray;
    private FormWindowState restoreState=FormWindowState.Normal;
    private readonly System.Windows.Forms.Timer trayCheck=new System.Windows.Forms.Timer { Interval=8000 };
    private bool Testing {get {return diagnosis!=null;}}
    protected override bool ShowWithoutActivation {get {return Testing;}}
    protected override CreateParams CreateParams {
        get {
            var p=base.CreateParams;
            if(Testing)p.ExStyle|=0x08000000|0x80;
            return p;
        }
    }

    private MiningDesk(string workspace,string report,bool roads,bool yunxiu,bool reports,string follow,int axis,bool live,bool facilities,string lesson){
        showCase=yunxiu;showReports=reports;
        followSession=follow;followAxis=axis;showLive=live;showFacilities=facilities;exercise=lesson;
        work=workspace;diagnosis=report;roadTest=roads;
        AutoScaleMode=AutoScaleMode.Dpi;
        Text=Title;
        BackColor=Color.FromArgb(245,245,242);
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        MinimumSize=new Size(430,560);
        float scale;
        using(var graphics=CreateGraphics()){scale=Math.Min(1.8f,graphics.DpiX/96f);}
        ClientSize=new Size((int)(1392*scale),(int)(864*scale));
        StartPosition=FormStartPosition.CenterScreen;
        if(Testing){
            ShowInTaskbar=false;
            StartPosition=FormStartPosition.Manual;
            Location=new Point(-28000,-28000);
            Opacity=0;
        }else {
            var bounds=Screen.PrimaryScreen.WorkingArea;
            Size=new Size(Math.Min(Math.Max(480,bounds.Width-48),Width),Math.Min(Math.Max(560,bounds.Height-32),Height));
            tray=new NotifyIcon();
            tray.Icon=Icon;tray.Text=Title+" · 双击打开";
            tray.DoubleClick+=(s,e)=>RestoreDesk();
            var menu=new ContextMenuStrip();
            menu.Items.Add("显示工作台",null,(s,e)=>RestoreDesk());
            menu.Items.Add("退出并停止监听",null,(s,e)=>Close());
            tray.ContextMenuStrip=menu;
            trayCheck.Tick+=async (s,e)=>await CheckTray();
            Resize+=delegate{
                if(WindowState!=FormWindowState.Minimized)restoreState=WindowState;
                else if(ready && !closing){
                    tray.Visible=true;
                    trayCheck.Start();
                    Hide();
                }
            };
        }
        view.Dock=DockStyle.Fill;
        Controls.Add(view);
        loading=new Label{Text="正在准备矿山模型工作台…",Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleCenter,
            Font=new Font("Microsoft YaHei UI",12),ForeColor=Color.FromArgb(24,79,74)};
        Controls.Add(loading);loading.BringToFront();
        Shown+=async delegate{
            try{await StartDesk();}
            catch(Exception ex){Failure(ex);}
        };
        FormClosing+=StopDesk;
    }
    private void RestoreDesk(){
        if(closing||IsDisposed||Disposing)return;
        trayCheck.Stop();
        if(WindowState==FormWindowState.Minimized)WindowState=restoreState;
        if(!Visible)Show();
        Activate();
        if(tray!=null)tray.Visible=false;
    }

    // WebView timers may be suspended while hidden. This host-only ping can
    // renew an already running file listener, never start or resume one.
    private async Task CheckTray(){
        if(closing || !ready || tray==null || !tray.Visible || input==null || !outgoing.Wait(0))return;
        try{
            var ping=utf8.GetBytes("FILES\n");
            await input.WriteAsync(ping,0,ping.Length);
            await input.FlushAsync();
        }catch(Exception ex){if(!closing)Failure(ex);}
        finally{outgoing.Release();}
    }
    private void UpdateTray(string phase){
        if(tray==null || !tray.Visible)return;
        string hint;
        switch(phase){
            case "following":hint="保存后自动同步";break;
            case "starting":case "checking":case "saving":hint="正在核对副本";break;
            case "conflict":hint="数值冲突，双击选择";break;
            case "blocked":case "error":hint="同步受阻，双击查看";break;
            case "paused":hint="同步已暂停";break;
            case "stopped":hint="同步已停止";break;
            default:hint="双击打开";break;
        }
        tray.Text=Title+" · "+hint;
    }
    private async Task StartDesk(){
        string python=Path.Combine(root,@"skills\3dmine-control\runtime\python.exe");
        string script=Path.Combine(root,@"skills\mining-cad\scripts\desk_host.py");
        if(!File.Exists(python)||!File.Exists(script))throw new FileNotFoundException("请完整解压软件包，保留 skills 目录与内置 Python。");
        string args="-I -B -X utf8 \""+script+"\"";
        if(work!=null)args+=" --workspace \""+work+"\"";
        var info=new ProcessStartInfo(python,args){WorkingDirectory=root,UseShellExecute=false,
            RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true,
            CreateNoWindow=true,StandardOutputEncoding=utf8,StandardErrorEncoding=utf8};
        // Never forward process diagnostics, environment values or full project paths to the page.
        worker=new Process{StartInfo=info};
        worker.ErrorDataReceived+=delegate{};
        worker.Start();worker.BeginErrorReadLine();
        input=worker.StandardInput.BaseStream;
        var pageTask=worker.StandardOutput.ReadLineAsync();
        string profile=Testing?Path.Combine(diagnosis,"WebView"):Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"MiningCAD","WebView2");
        var options=new CoreWebView2EnvironmentOptions(
            "--disable-background-networking --disable-component-update --disable-sync --disable-features=Translate,MediaRouter"+(Testing?",CalculateNativeWinOcclusion --disable-backgrounding-occluded-windows --disable-renderer-backgrounding --disable-background-timer-throttling":""));
        CoreWebView2Environment env;
        try{
            env=await CoreWebView2Environment.CreateAsync(null,profile,options);
        }catch(WebView2RuntimeNotFoundException){
            throw new ApplicationException("缺少 Microsoft Edge WebView2 运行时。安装该组件后重试，也可使用包内的离线样例或其他入口。");
        }
        if(closing)return;
        await view.EnsureCoreWebView2Async(env);
        if(closing)return;
        var core=view.CoreWebView2;
        using(var graphics=CreateGraphics()){
            var width=ClientSize.Width*96.0/graphics.DpiX;
            if(width>=840 && width<1170)view.ZoomFactor=Math.Max(.8,width/1170);
        }
        core.Settings.AreDevToolsEnabled=false;
        core.Settings.AreDefaultContextMenusEnabled=false;
        core.Settings.AreDefaultScriptDialogsEnabled=false;
        core.Settings.IsStatusBarEnabled=false;
        core.Settings.AreHostObjectsAllowed=false;
        core.Settings.IsWebMessageEnabled=true;
        core.Settings.IsZoomControlEnabled=false;
        core.Settings.IsBuiltInErrorPageEnabled=false;
        bool initialPage=true;
        string scheme="";
        core.NavigationStarting+=(s,e)=>{
            scheme=e.Uri.Substring(0,Math.Min(e.Uri.Length,14));
            if(!initialPage || (e.Uri!="about:blank" && !e.Uri.StartsWith("data:text/html",StringComparison.OrdinalIgnoreCase)))e.Cancel=true;
            initialPage=false;
        };
        core.NewWindowRequested+=(s,e)=>e.Handled=true;
        core.PermissionRequested+=(s,e)=>e.State=CoreWebView2PermissionState.Deny;
        core.DownloadStarting+=(s,e)=>e.Cancel=true;
        core.ProcessFailed+=(s,e)=>{
            if(e.ProcessFailedKind==CoreWebView2ProcessFailedKind.BrowserProcessExited ||
               e.ProcessFailedKind==CoreWebView2ProcessFailedKind.RenderProcessExited)
                Failure(new ApplicationException("三维视图进程已退出。重新打开软件后，请核对最后一笔交接。"));
        };
        core.WebMessageReceived+=Receive;
        var line=await pageTask;
        if(closing)return;
        if(line==null||!line.StartsWith("HTML ",StringComparison.Ordinal))
            throw new ApplicationException("本机工作区或内置运行库无法读取。请检查工作区路径和软件完整性。");
        string html=utf8.GetString(Convert.FromBase64String(line.Substring(5)));
        core.NavigationCompleted+=async (s,e)=>{
            try{
                if(closing||ready)return;
                if(!e.IsSuccess)throw new ApplicationException("工作台页面加载失败。"+e.WebErrorStatus+" / "+scheme);
                loading.Visible=false;ready=true;
                if(Testing)await Inspect(core);
            }catch(Exception ex){Failure(ex);}
        };
        if(showCase)html=html.Replace("<body>","<body data-yunxiu='1'>");
        if(showReports)html=html.Replace("<body>","<body data-reports='1'>");
        if(followSession!=null){
            var name=Convert.ToBase64String(utf8.GetBytes(followSession));
            html=html.Replace("<body>","<body data-follow='"+name+"' data-airway='"+followAxis.ToString(System.Globalization.CultureInfo.InvariantCulture)+"'"+(showLive?" data-live='1'":"")+(showFacilities?" data-facilities='1'":"")+(exercise==null?"":" data-exercise='"+exercise+"'")+">");
        }
        // Load the pinned, packaged graphics runtime only in our top-level blank document.
        // NavigateToString keeps its 2 MiB budget for the UI. No network origin or file URL is enabled.
        if(html.Contains("data-bundled-graphics=\"preload\"")){
            string vendor=Path.Combine(Path.GetDirectoryName(script),@"vendor\three.min.js");
            byte[] payload=File.ReadAllBytes(vendor);
            using(var sha=System.Security.Cryptography.SHA256.Create()){
                string hash=BitConverter.ToString(sha.ComputeHash(payload)).Replace("-","").ToLowerInvariant();
                if(hash!="33f62d508b1aab0b5ddb0195afea19903f31a050894a55e26f5812074dec8f0e")
                    throw new ApplicationException("三维引擎与软件包版本不符，请重新完整解压。");
            }
            await core.AddScriptToExecuteOnDocumentCreatedAsync("if(window===window.top && location.href==='about:blank'){\n"+
                utf8.GetString(payload)+"\n}");
            if(closing)return;
        }
        if(Encoding.Unicode.GetByteCount(html)>=2*1024*1024)
            throw new ApplicationException("页面超过桌面版上限。");
        core.NavigateToString(html);
        while(!closing){
            string response=await worker.StandardOutput.ReadLineAsync();
            if(closing)break;
            if(response==null)throw new ApplicationException("工作台进程已退出，请重新启动并检查工作副本。");
            if(response.StartsWith("FILES ",StringComparison.Ordinal)){UpdateTray(response.Substring(6));continue;}
            if(core.Source=="about:blank"){returned++;core.PostWebMessageAsJson(response);}
        }
    }
    private async void Receive(object sender,CoreWebView2WebMessageReceivedEventArgs e){
        origin=e.Source.Substring(0,Math.Min(e.Source.Length,17));
        if(closing||e.Source!="about:blank")return;
        try{
            string msg=e.WebMessageAsJson;
            if(msg.Length>262144||msg.IndexOf('\n')>=0||msg.IndexOf('\r')>=0)return;
            byte[] raw=utf8.GetBytes(msg+"\n");
            await outgoing.WaitAsync();
            try{
                if(!closing){
                    await input.WriteAsync(raw,0,raw.Length);
                    await input.FlushAsync();
                    sent++;
                }
            }
            finally{outgoing.Release();}
        }catch(Exception ex){Failure(ex);}
    }
    private async Task Inspect(CoreWebView2 core){
        string js=@"(()=>{
            const visible=e=>!!(e&&e.clientWidth&&e.clientHeight&&getComputedStyle(e).visibility==='visible');
            const q=selector=>document.querySelector(selector);
            return {ready:document.documentElement.dataset.ready||'',engine:document.getElementById('render').dataset.engine,
                painted:document.getElementById('render').dataset.painted,
                section:document.getElementById('app').dataset.section||'',
                surface:(()=>{
                    const section=q('#app').dataset.section;
                    if(!visible(q('#tabs .active'))||!visible(q('#moduleBar button')))return false;
                    if(['about','no-mine'].includes(section)){
                        const home=q('#projectPage .hp-page');
                        if(!visible(home)||!visible(home.querySelector('h1')))return false;
                        if(home.classList.contains('hp-dashboard'))
                            return visible(home.querySelector('#hpPreview canvas'))&&visible(home.querySelector('.hp-record .hp-activity'));
                        return visible(home.querySelector('.hp-links button'))&&visible(home.querySelector('.hp-work h2'));
                    }
                    if(section==='report')
                        return visible(q('#projectPage #rhStage h1'))&&visible(q('#rhStage .rh-act button'))&&
                            visible(q('#rhStage .rh-empty h2,#rhResult .rh-title h2'));
                    if(section==='full'){
                        const cloud=q('#yxCase[open] #yxHost'), scene=q('#overlayCase[open] #overlayHost');
                        if(cloud)return visible(cloud)&&cloud.dataset.drawn==='true'&&!cloud.dataset.error;
                        if(scene)return visible(scene)&&Number(scene.dataset.ready)>0;
                        return visible(q('#bundleV canvas'))&&!!q('#bundleStats')?.textContent;
                    }
                    if(!['mine','road'].includes(section))return false;
                    return visible(q('#render'))&&q('#render').dataset.painted===section;
                })(),
                call:document.getElementById('task').textContent, frame:document.visibilityState,
                script:!!window.MineView, bridge:!!window.chrome?.webview, width:innerWidth,height:innerHeight,overflow:document.documentElement.scrollWidth>innerWidth+1,
                viewport:document.getElementById('render').clientWidth, error:document.getElementById('empty').innerText.slice(0,150),
                rows:document.querySelectorAll('.treeItem').length, layers:document.querySelectorAll('#tree .check').length,
                editable:document.getElementById('length_m')?.readOnly===false,
                reports:visible(q('#dialog[open] .rp-intro h2'))&&visible(q('#dialog[open] .rp-intro button')),
                yunxiu:document.getElementById('yxHost')?.dataset.ready||'',
                exampleDrawn:document.getElementById('yxHost')?.dataset.drawn||'',
                realtime:document.getElementById('rt')?.open&&document.getElementById('rtView')?.dataset.painted==='mine'?document.getElementById('rtBadge').textContent:'',
                facilities:document.getElementById('rt')?.open&&!document.getElementById('rtVent')?.hidden,
                exercise:document.getElementById('vcScore')?.dataset.exercise||'',
                grade:document.getElementById('vcScore')?.dataset.grade||'',
                targets:document.querySelectorAll('#vcGoals button').length,
                facilityRows:document.querySelectorAll('#vcList button').length,
                projectedFacilities:document.getElementById('yxHost')?.dataset.facilities||'',
                facilityLinks:document.getElementById('yxHost')?.shadowRoot?.querySelectorAll('.yx-facilities button[data-find]').length||0,
                panelOverflow:document.querySelector('.rt-panel').scrollWidth>document.querySelector('.rt-panel').clientWidth+1,
                follow:document.getElementById('yxHost')?.dataset.modelState||'',
                axis:document.getElementById('yxHost')?.dataset.selection||'',
                edition:document.getElementById('yxHost')?.dataset.edition||'',
                watcher:document.getElementById('yxHost')?.dataset.watcher||'',
                exampleError:document.getElementById('yxHost')?.dataset.error||'',
                dialogs:document.querySelectorAll('dialog[open]').length, cards:document.querySelectorAll('.detail .block').length};
            })()";
        bool switched=false;
        string result="";
        for(int i=0;i<400&&!closing;i++){
            await Task.Delay(150);
            result=await core.ExecuteScriptAsync(js);
            if(result.Contains("\"ready\":\"error\"") || (i>65 && sent<2 && returned==0))break;
            if(!result.Contains("\"ready\":\"true\"")||!result.Contains("\"surface\":true"))continue;
            if(showCase&&(!result.Contains("\"yunxiu\":\"406\"")||!result.Contains("\"exampleDrawn\":\"true\"")))continue;
            if(showReports&&!result.Contains("\"reports\":true"))continue;
            if(showLive&&!result.Contains("\"realtime\":\"V"+followAxis.ToString("000",System.Globalization.CultureInfo.InvariantCulture)+"\""))continue;
            if(showFacilities&&!result.Contains("\"facilities\":true"))continue;
            if(exercise!=null&&!result.Contains("\"exercise\":\""+exercise+"\""))continue;
            if(!showLive&&followSession!=null&&(!result.Contains("\"follow\":\"current\"")||
                !result.Contains("\"axis\":\"V"+followAxis.ToString("000",System.Globalization.CultureInfo.InvariantCulture)+"\"")||
                !result.Contains("\"exampleDrawn\":\"true\"")))continue;
            if(roadTest&&!switched){
                switched=true;
                await core.ExecuteScriptAsync("document.getElementById('roadTab').click()");
                continue;
            }
            if(roadTest&&!result.Contains("\"painted\":\"road\""))continue;
            if(!result.Contains("\"overflow\":false"))break;
            await Task.Delay(400);
            using(var f=new FileStream(Path.Combine(diagnosis,"preview.png"),FileMode.CreateNew)){
                await core.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,f);
            }
            File.WriteAllText(Path.Combine(diagnosis,"result.json"),result,utf8);
            Close();return;
        }
        throw new ApplicationException("未通过隐藏窗口自检。"+result+" / "+sent+","+returned+","+origin+","+core.Source.Substring(0,Math.Min(20,core.Source.Length)));
    }
    private void Failure(Exception ex){
        if(failed||closing)return;
        failed=true;Environment.ExitCode=1;
        if(Testing){
            File.WriteAllText(Path.Combine(diagnosis,"failure.txt"),ex.ToString(),utf8);
        }else MessageBox.Show(this,ex.Message,Title,MessageBoxButtons.OK,MessageBoxIcon.Error);
        Close();
    }
    private async void StopDesk(object sender,FormClosingEventArgs e){
        if(canClose)return;
        e.Cancel=true;
        if(closing)return;
        closing=true;
        trayCheck.Stop();trayCheck.Dispose();
        if(tray!=null){tray.Visible=false;tray.Dispose();}
        loading.Text="正在结束监听并等待当前交接完成…";
        loading.Visible=true;loading.BringToFront();
        view.Dispose();
        await Task.Yield();
        try{
            if(worker!=null){
                await outgoing.WaitAsync();
                try{if(input!=null)input.Close();}
                finally{outgoing.Release();}
                // EOF makes the worker finish any transaction before releasing the watcher lock.
                await Task.Run(()=>worker.WaitForExit());
                worker.Dispose();
            }
        }catch(InvalidOperationException){}catch(IOException){}
        finally{canClose=true;Close();}
    }
    [DllImport("user32.dll")]
    private static extern bool AllowSetForegroundWindow(int processId);

    private static string InstanceKey(string workspace){
        // Match desk_api.DEFAULT, including installations where My Documents is redirected.
        if(workspace==null)workspace=Path.Combine(Environment.GetEnvironmentVariable("USERPROFILE")??
            Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),"Documents","3DMine项目");
        using(var user=WindowsIdentity.GetCurrent())
        using(var sha=System.Security.Cryptography.SHA256.Create()){
            string scope=user.User.Value+"\n"+Path.GetFullPath(workspace).TrimEnd('\\').ToUpperInvariant();
            return @"Local\MiningCAD.Desk."+BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(scope)));
        }
    }

    private static void RunWorkspace(string workspace,Func<MiningDesk> create){
        string key=InstanceKey(workspace);
        using(var owner=new Mutex(false,key+".owner"))
        using(var published=new EventWaitHandle(false,EventResetMode.ManualReset,key+".published"))
        using(var activate=new EventWaitHandle(false,EventResetMode.AutoReset,key+".activate"))
        using(var shared=MemoryMappedFile.CreateOrOpen(key+".pid",sizeof(int)))
        using(var pid=shared.CreateViewAccessor(0,sizeof(int))){
            // Either own the workspace or wait for the owner's activation channel.
            // On shutdown publication ends first, ownership only after the worker drains.
            int slot;
            try{slot=WaitHandle.WaitAny(new WaitHandle[]{owner,published});}
            catch(AbandonedMutexException){slot=0;}
            if(slot==1){
                int target=pid.ReadInt32(0);
                if(target>0)AllowSetForegroundWindow(target);
                activate.Set();
                return;
            }
            RegisteredWaitHandle listener=null;
            try{
                using(var self=Process.GetCurrentProcess())pid.Write(0,self.Id);
                // Auto-reset retains a click even before the form has a window handle.
                published.Set();
                using(var desk=create()){
                    desk.FormClosing+=delegate{published.Reset();};
                    desk.Shown+=delegate{
                        listener=ThreadPool.RegisterWaitForSingleObject(activate,delegate{
                            try{desk.BeginInvoke(new MethodInvoker(desk.RestoreDesk));}
                            catch(InvalidOperationException){} // Window closed during dispatch.
                        },null,Timeout.Infinite,false);
                    };
                    Application.Run(desk);
                }
            }finally{
                published.Reset();
                if(listener!=null)listener.Unregister(null);
                owner.ReleaseMutex();
            }
        }
    }

    [STAThread]
    private static int Main(string[] args){
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        string work=null,report=null,follow=null,lesson=null;
        int axis=88;
        bool axisSet=false,live=false,facilities=false;
        bool road=false,yunxiu=false,reports=false;
        try{
            for(int i=0;i<args.Length;i++){
                if(args[i]=="--workspace"&&i+1<args.Length)work=Path.GetFullPath(args[++i]).TrimEnd('\\');
                else if(args[i]=="--self-test"&&i+1<args.Length)report=Path.GetFullPath(args[++i]);
                else if(args[i]=="--road-test")road=true;
                else if(args[i]=="--yunxiu")yunxiu=true;
                else if((args[i]=="--follow"||args[i]=="--live"||args[i]=="--facilities")&&i+1<args.Length&&follow==null){
                    facilities=args[i]=="--facilities";
                    live=facilities||args[i]=="--live";
                    follow=args[++i];
                    if(String.IsNullOrWhiteSpace(follow)||follow.Length>128||follow!=Path.GetFileName(follow)||
                       follow.StartsWith(".")||follow.IndexOfAny(Path.GetInvalidFileNameChars())>=0)return 2;
                }
                else if(args[i]=="--exercise"&&i+1<args.Length&&lesson==null){
                    lesson=args[++i];
                    if(lesson!="V01"&&lesson!="V02"&&lesson!="V03")return 2;
                }
                else if(args[i]=="--airway"&&i+1<args.Length&&!axisSet){
                    if(!Int32.TryParse(args[++i],System.Globalization.NumberStyles.None,
                        System.Globalization.CultureInfo.InvariantCulture,out axis)||axis<1||axis>238)return 2;
                    axisSet=true;
                }
                else if(args[i]=="--reports")reports=true;
                else return 2;
            }
            if(lesson!=null&&!facilities)return 2;
            if((axisSet&&follow==null)||(follow!=null&&(work==null||road||yunxiu||reports)))return 2;
            if(report!=null){
                if(report.StartsWith(@"\\")||Directory.Exists(report)||File.Exists(report))return 2;
                Directory.CreateDirectory(report);
                if(work==null)work=Path.Combine(report,"test-work");
            }
            if(work!=null&&(work.Length<3||work.Contains("\"")||work.StartsWith(@"\\")))return 2;
            if((road&&yunxiu)||(reports&&(road||yunxiu)))return 2;
            Func<MiningDesk> create=()=>new MiningDesk(work,report,road,yunxiu,reports,follow,axis,live,facilities,lesson);
            if(report==null&&!road&&!yunxiu&&!reports&&follow==null)RunWorkspace(work,create);
            else Application.Run(create());
            return Environment.ExitCode;
        }catch(Exception ex){
            if(report==null)MessageBox.Show(ex.Message,Title,MessageBoxButtons.OK,MessageBoxIcon.Error);
            else if(Directory.Exists(report))File.WriteAllText(Path.Combine(report,"failure.txt"),ex.ToString());
            return 1;
        }
    }
}
