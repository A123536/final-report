[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [string] $Stage,
    [string] $Interop = 'D:\Solidworks\SOLIDWORKS\api\redist'
)

$ErrorActionPreference = 'Stop'
$cad = Split-Path $PSScriptRoot -Parent
$source = Join-Path $cad 'v5_stop_bridge_sw7_20261203/native'
$stagePath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Stage)
if (Test-Path -LiteralPath $stagePath) { throw "Use a new staging directory: $stagePath" }
$build = Join-Path ([IO.Path]::GetTempPath()) ('V5_Powered_' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $stagePath, $build | Out-Null
$generator = @('GenerateSolidWorksConcept.cs','BuildV3Assembly.cs','RefineV4Mechanics.cs',
               'AddV3JointSensor.cs','BuildPoweredPrintTrial.cs')
$utilities = @('AuditV3Assembly.cs','PublishPrintPrototype.cs')
foreach ($name in ($generator + $utilities)) {
    Copy-Item -LiteralPath (Join-Path $cad "solidworks/$name") -Destination $build
}
foreach ($name in @('SolidWorks.Interop.sldworks.dll','SolidWorks.Interop.swconst.dll')) {
    Copy-Item -LiteralPath (Join-Path $Interop $name) -Destination $build
}
$diagram = Join-Path $PSScriptRoot 'prepare_print.py'
$meshList = Join-Path $stagePath 'mesh_list.txt'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
$references = @('/nologo','/r:System.Web.Extensions.dll','/r:SolidWorks.Interop.sldworks.dll','/r:SolidWorks.Interop.swconst.dll')

function Invoke-Checked([string] $Executable, [string[]] $Arguments) {
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Executable exited with code $LASTEXITCODE" }
}

Push-Location $build
try {
    Invoke-Checked $compiler ($references + '/main:VPipeRobotSolidWorks.BuildPoweredPrintTrial' +
        '/out:BuildPoweredPrintTrial.exe' + $generator)
    foreach ($file in $utilities) { Invoke-Checked $compiler ($references + $file) }
    Invoke-Checked './BuildPoweredPrintTrial.exe' @($stagePath, $source)
    foreach ($pose in @('ID140','ID150','ID160','Insertion')) {
        $auditArgs = @((Join-Path $stagePath "R02_Powered_$pose.SLDASM"))
        if ($pose -eq 'ID150') { $auditArgs += '--views' }
        Invoke-Checked './AuditV3Assembly.exe' $auditArgs
    }
    Invoke-Checked 'python' @('-B',$diagram,'--list',$meshList)
    foreach ($key in (Get-Content -LiteralPath $meshList)) {
        $file = Join-Path $stagePath "parts/$key.SLDPRT"
        if (!(Test-Path -LiteralPath $file)) {
            Copy-Item -LiteralPath (Join-Path $source "parts/$key.SLDPRT") -Destination $file
        }
    }
    Invoke-Checked './PublishPrintPrototype.exe' @($stagePath,'--mesh-list',$meshList)
}
finally { Pop-Location }
