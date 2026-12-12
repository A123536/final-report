[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [string] $Stage,
    [string] $Interop = 'D:\Solidworks\SOLIDWORKS\api\redist',
    [string] $Parameters = (Join-Path $PSScriptRoot 'parameters.json'),
    [switch] $Drawings
)

$ErrorActionPreference = 'Stop'
$cad = Split-Path -Parent $PSScriptRoot
$source = Join-Path $cad 'print_prototype_20261129'
$solidworks = Join-Path $cad 'solidworks'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$stagePath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Stage)
$parameterPath = (Resolve-Path -LiteralPath $Parameters).Path
if (Test-Path -LiteralPath $stagePath) {
    throw 'Choose a new staging directory so existing CAD documents cannot be overwritten.'
}

function Invoke-Checked([string] $Program, [string[]] $Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Program exited with code $LASTEXITCODE"
    }
}

$build = Join-Path ([IO.Path]::GetTempPath()) ('VPipe_M5_' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $stagePath, $build | Out-Null
Copy-Item -LiteralPath (Join-Path $source 'parts') -Destination $stagePath -Recurse
Get-ChildItem -LiteralPath $source -Filter '*.SLDASM' -File | Copy-Item -Destination $stagePath

$generatorSources = @('GenerateSolidWorksConcept.cs', 'BuildV3Assembly.cs', 'RefineV4Mechanics.cs',
                      'AddV3JointSensor.cs', 'BuildMechanicalPreparation.cs')
$validators = @('BuildV4Motion.cs', 'VerifyMechanicalPreparation.cs', 'VerifyV4Motion.cs')
foreach ($name in ($generatorSources + $validators)) {
    Copy-Item -LiteralPath (Join-Path $solidworks $name) -Destination $build
}
foreach ($name in @('SolidWorks.Interop.sldworks.dll', 'SolidWorks.Interop.swconst.dll')) {
    Copy-Item -LiteralPath (Join-Path $Interop $name) -Destination $build
}

Push-Location $build
try {
    $compilerArgs = @('/nologo', '/r:System.Web.Extensions.dll', '/r:SolidWorks.Interop.sldworks.dll')
    Invoke-Checked $compiler ($compilerArgs + '/r:SolidWorks.Interop.swconst.dll' +
        '/main:VPipeRobotSolidWorks.BuildMechanicalPreparation' + '/out:BuildMechanicalPreparation.exe' + $generatorSources)
    foreach ($name in $validators) {
        Invoke-Checked $compiler ($compilerArgs + $name)
    }
    Invoke-Checked './BuildMechanicalPreparation.exe' @($stagePath, $parameterPath)
    Invoke-Checked './BuildMechanicalPreparation.exe' @($stagePath, '--wheel-fixtures')
    Invoke-Checked './BuildMechanicalPreparation.exe' @($stagePath, '--apply-lock-and-stop')
    $motion = Join-Path $stagePath 'V5_Robot_Motion.SLDASM'
    Copy-Item -LiteralPath (Join-Path $stagePath 'V5_Robot_ID150.SLDASM') -Destination $motion -Force
    Invoke-Checked './BuildV4Motion.exe' @($motion)
    Invoke-Checked './BuildMechanicalPreparation.exe' @($stagePath, '--installed-lock-poses')
    Invoke-Checked './BuildMechanicalPreparation.exe' @($stagePath, '--lock-access', $parameterPath)
    if ($Drawings) {
        Invoke-Checked 'python' @('-B', (Join-Path $PSScriptRoot 'create_drawings.py'), $stagePath)
    }
    Invoke-Checked './VerifyMechanicalPreparation.exe' @($stagePath)
    Invoke-Checked './VerifyV4Motion.exe' @($motion)

    $independent = $stagePath + '_reopen'
    if (Test-Path -LiteralPath $independent) { throw "Independent directory already exists $independent" }
    Copy-Item -LiteralPath $stagePath -Destination $independent -Recurse
    Invoke-Checked './VerifyMechanicalPreparation.exe' @($independent, '--references-only')
    Copy-Item -LiteralPath (Join-Path $independent 'native_copy_reopen.json') -Destination $stagePath
}
finally {
    Pop-Location
    Write-Output "Stage $stagePath. Verification tools $build."
}
