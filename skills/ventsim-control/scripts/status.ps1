[CmdletBinding()]
param([string]$Executable)
$ErrorActionPreference = 'Stop'
$instances = @(Get-Process -Name VVentsim -ErrorAction SilentlyContinue | ForEach-Object {
    [pscustomobject]@{ pid = $_.Id; session = $_.SessionId; title = $_.MainWindowTitle; path = $_.Path }
})
$links = @()
$shell = New-Object -ComObject WScript.Shell
$folders = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('CommonDesktopDirectory'))
foreach ($folder in ($folders | Select-Object -Unique)) {
    if (!(Test-Path -LiteralPath $folder -PathType Container)) { continue }
    foreach ($file in (Get-ChildItem -LiteralPath $folder -Filter '*.lnk' -File)) {
        if ($file.BaseName -notmatch '(?i)ventsim') { continue }
        $link = $shell.CreateShortcut($file.FullName)
        $links += [pscustomobject]@{ shortcut=$file.FullName; target=$link.TargetPath }
    }
}
$candidates = @($Executable) + @($links | ForEach-Object {$_.target}) + @($instances | ForEach-Object {$_.path}) + @(
    [IO.Path]::Combine($env:ProgramFiles,'Ventsim DESIGN 6','VVentsim.exe')
)
$app = $null
foreach ($file in $candidates) {
    if ($file -and ([IO.Path]::GetFileName($file) -ieq 'VVentsim.exe') -and (Test-Path -LiteralPath $file -PathType Leaf)) {
        $app = Get-Item -LiteralPath $file
        break
    }
}
if ($Executable -and (!$app -or $app.FullName -ne [IO.Path]::GetFullPath($Executable))) {
    throw 'Explicit VVentsim.exe path was not found.'
}
$result = [ordered]@{ executable=$null; version=$null; vendor_example=$null; default_shortcuts=$links; running=$instances }
if ($app) {
    $result.executable = $app.FullName
    $result.version = $app.VersionInfo.FileVersion
    $example = [IO.Path]::Combine($app.DirectoryName,'examples','DemoMine.vsm')
    if (Test-Path -LiteralPath $example) { $result.vendor_example = $example }
}
$result | ConvertTo-Json -Depth 4
