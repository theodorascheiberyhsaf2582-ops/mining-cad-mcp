using System;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;

public sealed class VentsimOpenProbeV2 : IDisposable
{
    [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)]
    struct StartupInfo {
        public int size; public string reserved, desktop, title;
        public int x,y,width,height,columns,rows,fill,flags;
        public short show, reservedBytes; public IntPtr reservedData,stdin,stdout,stderr;
    }
    [StructLayout(LayoutKind.Sequential)] struct ProcessInfo { public IntPtr process,thread; public int pid,tid; }
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)]
    static extern bool CreateProcessW(string exe,StringBuilder command,IntPtr pa,IntPtr ta,bool inherit,uint flags,IntPtr env,string dir,ref StartupInfo si,out ProcessInfo pi);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
    [DllImport("kernel32.dll",SetLastError=true)] static extern bool TerminateProcess(IntPtr process,uint exit);
    [DllImport("kernel32.dll",SetLastError=true)] static extern uint WaitForSingleObject(IntPtr process,uint ms);
    [DllImport("kernel32.dll")] public static extern IntPtr GetConsoleWindow();
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hwnd,out uint pid);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hwnd);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetWindowTextW(IntPtr hwnd,StringBuilder text,int size);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassNameW(IntPtr hwnd,StringBuilder text,int size);
    delegate bool Callback(IntPtr w,IntPtr arg);
    [DllImport("user32.dll")] static extern bool EnumWindows(Callback cb,IntPtr arg);
    public static int Owner(IntPtr hwnd){uint pid; GetWindowThreadProcessId(hwnd,out pid);return (int)pid;}
    public static string WindowClass(IntPtr hwnd){var b=new StringBuilder(256);GetClassNameW(hwnd,b,b.Capacity);return b.ToString();}
    public static string Caption(IntPtr hwnd){var b=new StringBuilder(2048);GetWindowTextW(hwnd,b,b.Capacity);return b.ToString();}
    readonly IntPtr process;
    bool disposed;
    public readonly int Id;
    VentsimOpenProbeV2(ProcessInfo p){process=p.process;Id=p.pid;}
    public static VentsimOpenProbeV2 Launch(string exe,string model,bool hidden){
        var si=new StartupInfo();
        si.size=Marshal.SizeOf(typeof(StartupInfo));
        si.flags=1; // STARTF_USESHOWWINDOW. This is only the initial show request.
        si.show=(short)(hidden?0:7); // SW_HIDE or SW_SHOWMINNOACTIVE
        ProcessInfo pi;
        if(!CreateProcessW(exe,new StringBuilder("\""+exe+"\" \""+model+"\""),IntPtr.Zero,IntPtr.Zero,false,0,IntPtr.Zero,Path.GetDirectoryName(exe),ref si,out pi))
            throw new Win32Exception(Marshal.GetLastWin32Error());
        CloseHandle(pi.thread);return new VentsimOpenProbeV2(pi);
    }
    public bool Exited(){
        uint wait=WaitForSingleObject(process,0);
        if(wait==0xffffffff)throw new Win32Exception(Marshal.GetLastWin32Error());
        return wait==0;
    }
    public IntPtr FindDocument(string token){
        IntPtr found=IntPtr.Zero;
        EnumWindows(delegate(IntPtr w,IntPtr arg){
            if(Owner(w)==Id && Caption(w).IndexOf(token,StringComparison.OrdinalIgnoreCase)>=0){found=w;return false;}
            return true;
        },IntPtr.Zero);
        return found;
    }
    public void Dispose(){
        if(disposed)return;disposed=true;
        try{
            if(!Exited()&&!TerminateProcess(process,0)&&!Exited())throw new Win32Exception(Marshal.GetLastWin32Error());
            if(WaitForSingleObject(process,5000)!=0)throw new IOException("Dedicated child did not exit.");
        }finally{CloseHandle(process);}
    }
}
