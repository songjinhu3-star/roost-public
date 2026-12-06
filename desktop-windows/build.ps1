param(
    [Parameter(Mandatory=$true)][string]$WebViewRuntime,
    [Parameter(Mandatory=$true)][string]$OutputDirectory
)
$ErrorActionPreference = 'Stop'
$out = New-Item -ItemType Directory -Path $OutputDirectory -Force
foreach ($file in 'Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll','WebView2Loader.dll','WebView2-LICENSE.txt') {
    Copy-Item -LiteralPath (Join-Path $WebViewRuntime $file) -Destination $out -Force
}
Copy-Item -LiteralPath "$PSScriptRoot/terminal","$PSScriptRoot/terminal_host.py" -Destination $out -Recurse -Force
$csc = "$env:WINDIR/Microsoft.NET/Framework64/v4.0.30319/csc.exe"
& $csc /nologo /utf8output /codepage:65001 /target:winexe "/win32icon:$PSScriptRoot/agent.ico" /platform:x64 "/out:$out\LectureMargin.exe" "/r:$out\Microsoft.Web.WebView2.Core.dll" "/r:$out\Microsoft.Web.WebView2.WinForms.dll" "$PSScriptRoot\Desktop.cs" "$PSScriptRoot\TerminalPanel.cs"
if ($LASTEXITCODE) { throw 'Desktop build failed' }


[IO.File]::WriteAllText((Join-Path $out.FullName 'roost-root.txt'), (Split-Path $PSScriptRoot -Parent))
