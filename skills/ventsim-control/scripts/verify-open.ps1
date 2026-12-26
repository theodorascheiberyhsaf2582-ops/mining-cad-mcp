# Explicit optional GUI verification. Do not call as part of normal model or CSV work.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Executable,
    [Parameter(Mandatory)][string]$Model,
    [Parameter(Mandatory)][string]$RunDir,
    [ValidateSet('Minimized','Hidden')][string]$InitialDisplay='Minimized',
    [ValidateRange(5,90)][int]$TimeoutSeconds=30
)
$ErrorActionPreference='Stop'
if(!('VentsimOpenProbeV2' -as [type])){Add-Type -Path (Join-Path $PSScriptRoot 'OpenProbe.cs')}
$exe=(Get-Item -LiteralPath $Executable).FullName
$src=(Get-Item -LiteralPath $Model).FullName
if([IO.Path]::GetFileName($exe) -ine 'VVentsim.exe' -or [IO.Path]::GetExtension($src) -ine '.vsm'){throw 'Expected VVentsim.exe and a .vsm file.'}
if(Test-Path -LiteralPath $RunDir){throw 'Use a new work directory.'}
$dir=(New-Item -Path $RunDir -ItemType Directory).FullName
$token='ventsim-'+[guid]::NewGuid().ToString('N').Substring(0,12)
$work=Join-Path $dir ($token+'.vsm')
$clock=[Diagnostics.Stopwatch]::StartNew()
$hostProcess=[Diagnostics.Process]::GetCurrentProcess()
$console=[VentsimOpenProbeV2]::GetConsoleWindow()
$trace=[ordered]@{source=$src;working_model=$null;original_sha=(Get-FileHash -LiteralPath $src).Hash;success=$false;status='not_started'
    pid=$null;startup_show_request=$InitialDisplay;timeout_seconds=$TimeoutSeconds;events=@();foreground_log=@()
    host=[ordered]@{pid=$PID;session=$hostProcess.SessionId;process=$hostProcess.ProcessName;console_hwnd=$console.ToInt64()
    console_class=[VentsimOpenProbeV2]::WindowClass($console);console_visible=[VentsimOpenProbeV2]::IsWindowVisible($console)
    input_redirected=[Console]::IsInputRedirected;output_redirected=[Console]::IsOutputRedirected;windows_terminal_session=([bool]$env:WT_SESSION)}
    samples=0;max_sample_gap_ms=0;starting_foreground=$null;ending_foreground=$null}
function Event([string]$message){$trace.events+=@([ordered]@{elapsed_ms=[math]::Round($clock.Elapsed.TotalMilliseconds,1);note=$message})}
function Foreground {
    $hwnd=[VentsimOpenProbeV2]::GetForegroundWindow()
    $proc=[VentsimOpenProbeV2]::Owner($hwnd)
    if($trace.foreground_log.Count -eq 0 -or $trace.foreground_log[-1].hwnd -ne $hwnd.ToInt64()){
        $trace.foreground_log+=@([ordered]@{elapsed_ms=[math]::Round($clock.Elapsed.TotalMilliseconds,1);pid=$proc;hwnd=$hwnd.ToInt64();window_class=[VentsimOpenProbeV2]::WindowClass($hwnd)})
    }
    return $proc
}
$target=$null
try{
    $trace.starting_foreground=Foreground
    $trace.host.console_is_initial_foreground=($console.ToInt64() -ne 0 -and $trace.foreground_log[0].hwnd -eq $console.ToInt64())
    if(!$trace.starting_foreground){$trace.status='skipped_no_interactive_foreground';throw 'No interactive foreground window; GUI verification was not started.'}
    # A single-instance handoff could activate or open a model in someone else's existing GUI.
    $existing=@([Diagnostics.Process]::GetProcessesByName('VVentsim')|Where-Object {$_.SessionId -eq $hostProcess.SessionId})
    if($existing.Count){$trace.status='skipped_existing_instance';$trace.existing_pids=@($existing|ForEach-Object Id);throw 'A Ventsim process already exists in this session. No new instance or document was opened.'}
    Copy-Item -LiteralPath $src -Destination $work
    $trace.working_model=$work
    if((Get-FileHash -LiteralPath $work).Hash -ne $trace.original_sha){$trace.status='source_changed';throw 'Working copy hash differs from input snapshot; verification was not started.'}
    $launchAt=$clock.Elapsed.TotalMilliseconds
    $target=[VentsimOpenProbeV2]::Launch($exe,$work,($InitialDisplay -eq 'Hidden'))
    $trace.pid=$target.Id;$trace.status='waiting_for_title';Event 'Dedicated process created.'
    $last=$launchAt;$stable=$null;$observed=[IntPtr]::Zero
    while(($clock.Elapsed.TotalMilliseconds-$launchAt) -lt 1000*$TimeoutSeconds){
        $now=$clock.Elapsed.TotalMilliseconds;$trace.max_sample_gap_ms=[math]::Max($trace.max_sample_gap_ms,[math]::Round($now-$last,1));$last=$now;$trace.samples++
        if((Foreground) -eq $target.Id){$trace.status='stopped_target_became_foreground';throw 'Ventsim activated its own window; stopped without sending input or restoring focus.'}
        if($target.Exited()){$trace.status='exited_before_verification';throw 'Dedicated process exited before verification.'}
        $hwnd=$target.FindDocument($token)
        if($hwnd -ne [IntPtr]::Zero){
            if($hwnd -ne $observed){$observed=$hwnd;$stable=$now;Event 'Title matched the unique model copy.'}
            if($now-$stable -ge 1250){
                $trace.title=[VentsimOpenProbeV2]::Caption($hwnd)
                if([VentsimOpenProbeV2]::Owner($hwnd) -ne $target.Id -or $trace.title -notlike "*$token*"){$observed=[IntPtr]::Zero;$stable=$null;continue}
                $trace.window=[ordered]@{hwnd=$hwnd.ToInt64();visible=[VentsimOpenProbeV2]::IsWindowVisible($hwnd);minimized=[VentsimOpenProbeV2]::IsIconic($hwnd)}
                if((Foreground) -eq $target.Id){$trace.status='stopped_target_became_foreground';throw 'Application became foreground during final verification.'}
                $trace.success=$true;$trace.status='title_verified_no_activation_observed';break
            }
        }else{$observed=[IntPtr]::Zero;$stable=$null}
        Start-Sleep -Milliseconds 50
    }
    if(!$trace.success){$trace.status='timeout_no_stable_title';throw 'No stable window title matching the unique model was verified.'}
}catch{$trace.error=$_.Exception.Message;Event $trace.error}
finally{
    if($target){try{$target.Dispose();Event 'Dedicated process handle closed.'}catch{$trace.success=$false;$trace.status='cleanup_failed';$trace.cleanup_error=$_.Exception.Message}}
    $trace.ending_foreground=Foreground
    $trace.elapsed_ms=[math]::Round($clock.Elapsed.TotalMilliseconds,1)
    $json=$trace|ConvertTo-Json -Depth 8
    [IO.File]::WriteAllText((Join-Path $dir 'trace.json'),$json,[Text.UTF8Encoding]::new($false))
}
$json
if(!$trace.success){exit 2}
