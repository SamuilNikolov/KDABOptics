param([ValidateSet('assemble','capture','stance','play','parts','jet','jetcapture','sitecapture','review','crown')]$Mode='assemble')
$ErrorActionPreference='Stop'
$project = Join-Path $PSScriptRoot 'Sim\KDABOptics.uproject'
$exe = 'C:\Program Files\Epic Games\UE_5.6\Engine\Binaries\Win64\UnrealEditor-Cmd.exe'
$cli = @($project,'-unattended','-NoSplash','-nopause','-nop4','-nosound','-NoLiveCoding','-stdout','-FullStdOutLogOutput')
$test=$Mode
if ($Mode -eq 'crown') {
    $cli += @('-run=pythonscript',"-script=$PSScriptRoot\Scripts\crown_material.py",'-nullrhi')
} elseif ($Mode -eq 'jet') {
    $cli += @('-run=pythonscript',"-script=$PSScriptRoot\Scripts\jet_materials.py",'-nullrhi')
} elseif ($Mode -eq 'parts') {
    $cli += @('-run=pythonscript',"-script=$PSScriptRoot\Scripts\moving_import.py",'-nullrhi')
} elseif ($Mode -eq 'assemble') {
    $cli += @('-run=pythonscript',"-script=$PSScriptRoot\Scripts\assemble.py",'-nullrhi')
} elseif ($Mode -in 'capture','stance','jetcapture','sitecapture','review') {
    if ($Mode -in 'jetcapture','sitecapture','review') {
        if ($Mode -eq 'review') { $cli += '-OpticsReviewFrames' }
        if ($Mode -ne 'review') { $test='capture' }
        $cli += '-OpticsAirline'
        if ($Mode -in 'sitecapture','review') { $cli += '-OpticsScenic' }
    }
    $cli += @('-RenderOffscreen',"-ExecCmds=Automation RunTests Editor.Python.KDABOptics.Render.test_$test",'-TestExit=Automation Test Queue Empty','-ResX=960','-ResY=540')
} else {
    $cli += @('-game','-RenderOffscreen','-ResX=1024','-ResY=576','-ExecCmds=t.MaxFPS 60','-benchmark','-seconds=20')
}
& $exe @cli *> "$PSScriptRoot\Results\$Mode.log"
$code=$LASTEXITCODE
Get-Content "$PSScriptRoot\Results\$Mode.log" -Tail 12
if ($Mode -in 'capture','stance','jetcapture','sitecapture','review') {
    if (!(Select-String -Path "$PSScriptRoot\Results\$Mode.log" -SimpleMatch "Result={Success} Name={test_$test}" -Quiet)) {exit 1}
}
exit $code
