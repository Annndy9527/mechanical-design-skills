[CmdletBinding()]
param(
    [Parameter(Mandatory, Position = 0)]
    [string] $Journal,
    [string[]] $JournalArgs = @(),
    [string] $NxRoot = $env:UGII_BASE_DIR
)

$ErrorActionPreference = 'Stop'
$source = Get-Item -LiteralPath $Journal -ErrorAction Stop
if ($source.PSIsContainer) { throw "Expected an NX journal file: $Journal" }

if ($NxRoot) {
    $runner = (Get-Item -LiteralPath (Join-Path $NxRoot 'NXBIN/run_journal.exe')).FullName
} else {
    $runner = (Get-Command run_journal.exe -CommandType Application -ErrorAction Stop).Source
}

if ($JournalArgs.Count) {
    & $runner $source.FullName -args @JournalArgs
} else {
    & $runner $source.FullName
}
if ($LASTEXITCODE -ne 0) { throw "NX journal exited with code $LASTEXITCODE ($($source.Name))" }
