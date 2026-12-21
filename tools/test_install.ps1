# Run in a fresh PowerShell process against a trusted local build only.
param([Parameter(Mandatory)][string]$ReleaseDir)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
Add-Type -AssemblyName System.IO.Compression.FileSystem,System.Windows.Forms,System.Drawing
$root = Split-Path -Parent $PSScriptRoot
$release = (Get-Item -LiteralPath $ReleaseDir).FullName
$parent = Join-Path $root 'runtime\release'
if ((Split-Path -Parent $release) -ne $parent) { throw 'Expected a local build in runtime\release' }
foreach ($item in @((Join-Path $root 'runtime'), $parent, $release)) {
    if ((Get-Item -LiteralPath $item -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw 'Unexpected path link'
    }
}
$test = Join-Path $release ('test-' + [guid]::NewGuid().ToString('N').Substring(0,8))
[void][IO.Directory]::CreateDirectory($test)
$plain = Join-Path $test 'plain'
$app = Join-Path $test 'app'
$target = Join-Path $test ("project " + [char]0x6D4B + [char]0x8BD5 + '\.agents\skills')
$both = [string[]]@('ug','cad')

function Assert-MatchingFiles([string]$Source, [string]$TargetPath) {
    $files = @(Get-ChildItem -LiteralPath $Source -File -Recurse -Force)
    $copies = @(Get-ChildItem -LiteralPath $TargetPath -File -Recurse -Force)
    if (!$files.Count -or $files.Count -ne $copies.Count) { throw "File count mismatch in $TargetPath" }
    foreach ($file in $files) {
        $dest = Join-Path $TargetPath $file.FullName.Substring($Source.Length+1)
        if ((Get-FileHash -LiteralPath $file.FullName).Hash -ne (Get-FileHash -LiteralPath $dest).Hash) {
            throw "Content mismatch in $dest"
        }
    }
}

function Assert-Refused([scriptblock]$Operation) {
    try { & $Operation | Out-Null }
    catch {
        if ($_.Exception.GetBaseException() -is [IO.IOException]) { return }
        throw
    }
    throw 'Expected a safe stop'
}

$zip = Join-Path $release 'Mechanical-Design-Skills-Only.zip'
$windows = Join-Path $release 'Mechanical-Design-Skills-Windows.zip'
foreach ($archive in @($zip,$windows)) {
    $expected = (Get-FileHash -LiteralPath $archive).Hash + '  ' + (Split-Path -Leaf $archive)
    if ((Get-Content -LiteralPath (Join-Path $release 'SHA256SUMS.txt')) -notcontains $expected) {
        throw 'Bad checksum'
    }
}
[IO.Compression.ZipFile]::ExtractToDirectory($zip,$plain)
[IO.Compression.ZipFile]::ExtractToDirectory($windows,$app)
if (((Get-ChildItem -LiteralPath $plain -Force).Name | Sort-Object) -join ',' -cne 'cad,ug') { throw 'Unexpected ZIP layout' }
if (((Get-ChildItem -LiteralPath $app -Force).Name | Sort-Object) -join ',' -cne 'Install.exe,LICENSE,README.txt') { throw 'Unexpected installer layout' }
$assembly = [Reflection.Assembly]::LoadFrom((Join-Path $app 'Install.exe'))
$stream = $assembly.GetManifestResourceStream('skills.zip')
try {
    if ((Get-FileHash -InputStream $stream).Hash -ne (Get-FileHash -LiteralPath $zip).Hash) {
        throw 'Embedded ZIP differs from the manual download'
    }
} finally { $stream.Dispose() }

[void][Installer]::Install($target,$both)
Assert-MatchingFiles $plain $target
$entry = Join-Path $target 'ug\SKILL.md'
[IO.File]::SetLastWriteTimeUtc($entry, [datetime]'2001-01-01')
$before = [IO.File]::GetLastWriteTimeUtc($entry)
[void][Installer]::Install($target,$both)
if ([IO.File]::GetLastWriteTimeUtc($entry) -ne $before) { throw 'Rewrote an existing skill' }
Assert-MatchingFiles $plain $target
Assert-Refused { [Installer]::Backup($target,$both,$target) }
$saved = [Installer]::Backup($target,$both,$test)
Assert-MatchingFiles $plain $saved
if (Get-ChildItem -LiteralPath $target -Force) { throw 'Unexpected files after backup' }
[void][Installer]::Install($target,@('cad'))
Assert-MatchingFiles (Join-Path $plain 'cad') (Join-Path $target 'cad')
if (Test-Path -LiteralPath (Join-Path $target 'ug')) { throw 'Unexpected additional skill' }
$existing = Join-Path $target 'cad\SKILL.md'
[IO.File]::WriteAllText($existing,'local changes')
Assert-Refused { [Installer]::Install($target,$both) }
Assert-Refused { [Installer]::Backup($target,@('cad'),$test) }
if ((Test-Path -LiteralPath (Join-Path $target 'ug')) -or [IO.File]::ReadAllText($existing) -ne 'local changes') {
    throw 'Conflict changed the destination'
}
[void][Installer]::Install($target,@('ug'))
Assert-MatchingFiles (Join-Path $plain 'ug') (Join-Path $target 'ug')
[IO.File]::WriteAllText((Join-Path $target 'ug\note.txt'),'keep')
Assert-Refused { [Installer]::Backup($target,@('ug'),$test) }
Assert-Refused { [Installer]::Install($target,@('ug')) }
Assert-Refused { [Installer]::Install('relative',$both) }
Assert-Refused { [Installer]::Install($existing,$both) }
Write-Output 'PASS - checksums, archives, Unicode paths, repeat and selective installation, backup and conflict handling'
Write-Output $plain
