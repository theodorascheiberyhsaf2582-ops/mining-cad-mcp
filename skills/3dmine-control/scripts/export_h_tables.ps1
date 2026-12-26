# 只用于本地可信的教学库副本。不要把原库、未知来源或含链接的库交给此脚本。
[CmdletBinding()]
param([Parameter(Mandatory)][string]$MdbCopy, [Parameter(Mandatory)][string]$OutDir)
$ErrorActionPreference = 'Stop'

function Get-LocalTeachingPath([string]$InputPath) {
    $p = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($InputPath)
    if ($p -notmatch '^[a-zA-Z]:\\' -or $p.Substring(2) -match '[:;"]' -or
        [IO.DriveInfo]::new($p.Substring(0,3)).DriveType -ne 'Fixed') { throw '只允许本地固定盘的普通路径' }
    $part = $p
    while ($part) {
        if (Test-Path -LiteralPath $part) {
            if ((Get-Item -LiteralPath $part -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
                throw "不接受链接或重解析点 $part"
            }
        }
        $part = [IO.Path]::GetDirectoryName($part)
    }
    return $p
}

$src = Get-LocalTeachingPath $MdbCopy
$dir = Get-LocalTeachingPath $OutDir
if ([IO.Path]::GetExtension($src) -ne '.mdb' -or ![IO.File]::Exists($src)) { throw '需要现有教学 .mdb 副本' }
if ((Test-Path -LiteralPath $dir) -or ![IO.Directory]::Exists([IO.Path]::GetDirectoryName($dir))) {
    throw '请指定现有父目录下的全新输出目录'
}
$hash = (Get-FileHash -LiteralPath $src -Algorithm SHA256).Hash
$null = New-Item -ItemType Directory -Path $dir
$snap = Join-Path $dir 'snapshot.mdb'
[IO.File]::Copy($src,$snap,$false)
(Get-Item -LiteralPath $snap -Force).IsReadOnly = $true
if ((Get-FileHash -LiteralPath $snap).Hash -ne $hash) { throw '复制期间数据发生变化' }

$names = @('定位表','测斜表','岩性表','化验表')
$cn = New-Object -ComObject ADODB.Connection
try {
    $cn.Mode = 1 # adModeRead
    $cn.ConnectionTimeout = 7
    $cn.CommandTimeout = 8
    $cn.Open("Provider=Microsoft.ACE.OLEDB.12.0;Data Source=$snap;Mode=Read;")
    if ($cn.Mode -ne 1) { throw '未能确认只读模式' }
    $rs = $cn.OpenSchema(20) # adSchemaTables
    $tables = @()
    while (!$rs.EOF) {
        if ($rs.Fields.Item('TABLE_TYPE').Value -eq 'TABLE') { $tables += $rs.Fields.Item('TABLE_NAME').Value }
        $rs.MoveNext()
    }
    $rs.Close()
    foreach ($name in $names) {
        if ($name -notin $tables) { throw "未找到本地表 $name" }
        $rs = $cn.Execute("SELECT * FROM [$name]")
        $rows = @(while (!$rs.EOF) {
            $row = [ordered]@{}
            for ($i=0; $i -lt $rs.Fields.Count; $i++) {
                $f = $rs.Fields.Item($i)
                $v = $f.Value
                if ($v -is [double] -or $v -is [single]) {
                    $v = $v.ToString('R',[Globalization.CultureInfo]::InvariantCulture)
                } elseif ($v -is [IFormattable]) {
                    $v = $v.ToString($null,[Globalization.CultureInfo]::InvariantCulture)
                } elseif ($null -ne $v -and $v -isnot [string] -and $v -isnot [DBNull]) {
                    throw "不支持的字段类型 $name $($f.Name)"
                }
                $row[$f.Name] = $v
            }
            [pscustomobject]$row
            $rs.MoveNext()
        })
        $rs.Close()
        if (!$rows.Count) { throw "空表 $name" }
        $rows | Export-Csv -LiteralPath (Join-Path $dir "$name.csv") -NoTypeInformation -Encoding UTF8 -NoClobber
        Write-Output "$name $($rows.Count)"
    }
} finally {
    if ($cn.State -eq 1) { $cn.Close() }
    if ((Get-FileHash -LiteralPath $snap).Hash -ne $hash -or (Get-FileHash -LiteralPath $src).Hash -ne $hash) {
        throw '导出前后文件哈希不一致，勿使用本次结果'
    }
}
$hash | Set-Content -LiteralPath (Join-Path $dir 'snapshot.sha256') -Encoding ASCII
Write-Output "SHA256 $hash"
