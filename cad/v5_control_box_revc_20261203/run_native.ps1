[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [string] $OutputDirectory,
    [string] $Interop = 'D:\Solidworks\SOLIDWORKS\api\redist',
    [switch] $VerifyOnly
)

$ErrorActionPreference = 'Stop'
$root = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
$source = Join-Path (Split-Path $PSScriptRoot -Parent) 'solidworks/BuildRevCControlBox.cs'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
$build = Join-Path ([IO.Path]::GetTempPath()) ('V5_RevC_' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $build | Out-Null
Copy-Item -LiteralPath $source -Destination $build
foreach ($name in @('SolidWorks.Interop.sldworks.dll', 'SolidWorks.Interop.swconst.dll')) {
    Copy-Item -LiteralPath (Join-Path $Interop $name) -Destination $build
}
Push-Location $build
try {
    & $compiler /nologo /r:System.Web.Extensions.dll /r:SolidWorks.Interop.sldworks.dll /r:SolidWorks.Interop.swconst.dll BuildRevCControlBox.cs
    if ($LASTEXITCODE -ne 0) { throw "Compiler exit code $LASTEXITCODE" }
    $arguments = @($root)
    if ($VerifyOnly) { $arguments += '--verify' }
    & ./BuildRevCControlBox.exe @arguments
    if ($LASTEXITCODE -ne 0) { throw "BuildRevCControlBox exit code $LASTEXITCODE" }
}
finally {
    Pop-Location
}
