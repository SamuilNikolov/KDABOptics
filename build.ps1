$ErrorActionPreference = 'Stop'
$build = 'C:\Program Files\Epic Games\UE_5.6\Engine\Build\BatchFiles\Build.bat'
& python (Join-Path $PSScriptRoot 'prepare.py')
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$projectHash = (Get-FileHash -InputStream ([System.IO.MemoryStream]::new([Text.Encoding]::UTF8.GetBytes($PSScriptRoot))) -Algorithm SHA256).Hash.Substring(0,12)
$aliasPath = Join-Path $env:LOCALAPPDATA "KDABOpticsBuildPath-$projectHash"
if (!(Test-Path -LiteralPath $aliasPath)) {
    New-Item -ItemType Junction -Path $aliasPath -Target $PSScriptRoot | Out-Null
}
if ((Get-Item -LiteralPath $aliasPath).Target -ne $PSScriptRoot) { throw "Unexpected build link" }
& $build KDABOpticsEditor Win64 Development "-Project=$aliasPath\Sim\KDABOptics.uproject" -WaitMutex -NoHotReloadFromIDE -MaxParallelActions=3 -NoUBA
exit $LASTEXITCODE
