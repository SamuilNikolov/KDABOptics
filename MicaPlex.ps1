# Run the KDABOptics visual viewer from any working directory.
param(
    [ValidateSet('B739','A320neo','C172P','DA42','DA62')]
    [string]$Aircraft='B739',
    [switch]$Offline,
    [switch]$Refined,
    [switch]$Realistic,
    [switch]$Autoplay,
    [switch]$PreviewSettings,
    [ValidateSet('clear','scattered','overcast','fog','rain','storm','snow','haze')][string]$Weather='scattered',
    [ValidateRange(0,23.9999)][double]$Hour=20.5,
    [ValidateRange(0,0.2)][double]$FogDensity,
    [ValidateRange(0,7)][int]$CloudStudy=0,
    [ValidateRange(0,8)][double]$SunStops=0,
    [ValidateRange(0,2.5)][double]$ScatterPercent=0,
    [ValidateRange(4,155)][double]$PrimaryField,
    [ValidateRange(4,155)][double]$ContextField,
    [switch]$Horizon,
    [switch]$Ring,
    [ValidateRange(30,240)][double]$Field=135,
    [ValidateRange(-30,90)][double]$Tilt=18,
    [ValidateSet('equidistant','rectilinear','equisolid','stereographic')][string]$Projection='rectilinear',
    [ValidateSet('1:1','4:3','16:9')][string]$Sensor='16:9',
    [ValidateSet('width','diagonal','circle')][string]$Fit='width',
    [ValidateSet(512,768,896,1024,1280,1536)][int]$Edge=1280,
    [ValidateRange(1,6)][int]$Active=2,
    [ValidateRange(1,60)][int]$Hz=45,
    [ValidateSet(768,896,1024,1280,1536)][int]$CubeSize,
    [ValidateRange(12,60)][int]$PlayoutHz,
    [ValidateRange(0,180)][int]$DelayMs=90,
    [switch]$ReserveFrame,
    [ValidateRange(0.5,10)][double]$Mast=6,
    [ValidateRange(5,30000)][int]$Seconds=600
)
$ErrorActionPreference='Stop'
if ($Realistic -and $Offline) { throw 'Realistic mode needs the hybrid site. Omit -Offline to stream the tiles.' }
if ($Ring -and ($PrimaryField -or $ContextField)) { throw 'Use -Field for a ring. PrimaryField and ContextField apply to subject cameras.' }
$studio=Join-Path $PSScriptRoot 'weather_studio.py'
$Cube=1280
$Grid=2
if ($Realistic -and $Active -le 2) { $Cube=1024 }
if ($Ring) {
    $Active=6
    if (!$PSBoundParameters.ContainsKey('Projection')) { $Projection='equisolid' }
    if (!$PSBoundParameters.ContainsKey('Sensor')) { $Sensor='1:1' }
    if (!$PSBoundParameters.ContainsKey('Field')) { $Field=if ($Projection -eq 'rectilinear'){108}else{190} }
    if (!$PSBoundParameters.ContainsKey('Edge')) { $Edge=1024 }
    if (!$PSBoundParameters.ContainsKey('Hz')) { $Hz=30 }
    $Cube=1024
    $Grid=1
}
if ($CubeSize) { $Cube=$CubeSize }
$options=@('view','--panel','--mast',$Mast,'--seconds',$Seconds,'--field',$Field,'--tilt',$Tilt,'--grid',$Grid,
    '--edge',$Edge,'--cube',$Cube,'--hour',$Hour,'--preset',$Weather.ToLowerInvariant(),
    '--active',$Active,'--projection',$Projection,'--sensor',$Sensor,'--fit',$Fit,'--hz',$Hz)
if (!$Realistic -and ($Weather -eq 'scattered')) {
    $options+=@('--coverage',0.62)
    if (!$PSBoundParameters.ContainsKey('FogDensity')) { $options+=@('--fog-density',0.0028) }
}
if ($PSBoundParameters.ContainsKey('FogDensity')) { $options+=@('--fog-density',$FogDensity.ToString('R',[Globalization.CultureInfo]::InvariantCulture)) }
if ($CloudStudy) { $options+=@('--cloud-study',$CloudStudy) }
if ($SunStops) { $options+=@('--sun-stops',$SunStops.ToString('R',[Globalization.CultureInfo]::InvariantCulture)) }
if ($ScatterPercent) { $options+=@('--scatter-percent',$ScatterPercent.ToString('R',[Globalization.CultureInfo]::InvariantCulture)) }
if ($Realistic) { $options+='--realistic' }
if ($PlayoutHz) { $options+=@('--playout-hz',$PlayoutHz,'--delay-ms',$DelayMs) }
if ($ReserveFrame) { $options+='--reserve-frame' }
if ($Autoplay -and !$Ring) { $options+='--autoplay' }
if ($PrimaryField) { $options+=@('--primary-field',$PrimaryField) }
if ($ContextField) { $options+=@('--context-field',$ContextField) }
if ($PreviewSettings) { $options+='--preview-settings' }
if (($Refined -or $Horizon) -and !$Offline) { $options+='--refined' }
if ($Horizon -and !$Offline) { $options+='--horizon' }
if (!$Ring) { $options+=@('--subject',$Aircraft) }
if (!$Offline) { $options+='--hybrid' }
& python $studio @options
exit $LASTEXITCODE
