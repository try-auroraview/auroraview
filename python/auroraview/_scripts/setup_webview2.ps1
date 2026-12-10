# Standalone Windows setup/fix entry point; no Python or AuroraView native module required.
[CmdletBinding()]
param(
    [ValidateSet('Setup', 'Check', 'Fix')][string]$Mode = 'Setup',
    [string]$BundleDir,
    [string]$RuntimeDir,
    [string]$Source,
    [ValidateSet('', 'x64', 'x86', 'arm64')][string]$Architecture = '',
    [switch]$ProcessOnly,
    [switch]$Json
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$EnvName = 'WEBVIEW2_BROWSER_EXECUTABLE_FOLDER'
$ManifestName = 'webview2-manifest.json'
$Stage = $null

function Get-Sha256([string]$Path) {
    $stream = [IO.File]::OpenRead($Path)
    $digest = [Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($digest.ComputeHash($stream))).Replace('-', '').ToLowerInvariant() }
    finally { $digest.Dispose(); $stream.Dispose() }
}

function Get-ChildPath([string]$Root, [string]$Relative) {
    if (-not $Relative -or $Relative.Contains('\') -or $Relative.Contains(':') -or
        $Relative.StartsWith('/') -or ($Relative.Split('/') -contains '..') -or
        ($Relative.Split('/') -contains '.')) {
        throw "Invalid runtime manifest path: $Relative"
    }
    $base = [IO.Path]::GetFullPath($Root).TrimEnd('\', '/') + [IO.Path]::DirectorySeparatorChar
    $result = [IO.Path]::GetFullPath((Join-Path $Root $Relative))
    if (-not $result.StartsWith($base, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Runtime path escapes its directory: $Relative"
    }
    return $result
}

function Invoke-Native([string]$Executable, [string[]]$Arguments) {
    # Windows file names cannot contain quotes. Every path is passed as one argument.
    $quoted = @($Arguments | ForEach-Object {
        if ($_.Contains('"')) { throw 'Unexpected quote in native argument' }
        '"' + $_.TrimEnd('\') + '"'
    }) -join ' '
    $info = [Diagnostics.ProcessStartInfo]::new($Executable, $quoted)
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $process = [Diagnostics.Process]::new()
    $process.StartInfo = $info
    try {
        [void]$process.Start()
        $stdout = $process.StandardOutput.ReadToEndAsync()
        $stderr = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit(120000)) {
            $process.Kill()
            throw "Timed out running $Executable"
        }
        if ($process.ExitCode -ne 0) {
            throw "$Executable exited with $($process.ExitCode): $($stderr.Result) $($stdout.Result)"
        }
    } finally {
        $process.Dispose()
    }
}

function Get-Issues([string]$Root, [string]$Arch, $Manifest) {
    $issues = [Collections.Generic.List[string]]::new()
    $bridge = "EBWebView/$Arch/EmbeddedBrowserWebView.dll"
    foreach ($name in @('msedgewebview2.exe', 'msedge.dll', $bridge)) {
        $path = Get-ChildPath $Root $name
        if (-not [IO.File]::Exists($path)) { $issues.Add("Missing required file: $path") }
    }
    $bridgePath = Get-ChildPath $Root $bridge
    if ([IO.File]::Exists($bridgePath)) {
        $reader = $null
        try {
            $reader = [IO.BinaryReader]::new([IO.File]::OpenRead($bridgePath))
            if ($reader.ReadUInt16() -ne 0x5a4d) { throw 'invalid DOS header' }
            [void]$reader.BaseStream.Seek(60, [IO.SeekOrigin]::Begin)
            $offset = $reader.ReadUInt32()
            [void]$reader.BaseStream.Seek($offset, [IO.SeekOrigin]::Begin)
            if ($reader.ReadUInt32() -ne 0x4550) { throw 'invalid PE header' }
            $machine = $reader.ReadUInt16()
            $expected = @{ x86 = 0x014c; x64 = 0x8664; arm64 = 0xaa64 }[$Arch]
            if ($machine -ne $expected) { throw "PE architecture does not match $Arch" }
        } catch {
            $issues.Add("Invalid bridge ${bridgePath}: $($_.Exception.Message)")
        } finally {
            if ($reader) { $reader.Dispose() }
        }
    }
    if ($Manifest) {
        if ($Manifest.architecture -ne $Arch) { $issues.Add('Bundle architecture does not match requested architecture') }
        foreach ($entry in $Manifest.files.PSObject.Properties) {
            $path = Get-ChildPath $Root $entry.Name
            if (-not [IO.File]::Exists($path)) {
                $issues.Add("Missing bundle file: $path")
            } elseif ((Get-Sha256 $path) -ne $entry.Value) {
                $issues.Add("Checksum mismatch: $path")
            }
        }
    }
    return $issues.ToArray()
}

function Get-SourceRuntime([string]$Root) {
    if ([IO.File]::Exists((Join-Path $Root 'msedgewebview2.exe'))) { return $Root }
    $matches = @(Get-ChildItem -LiteralPath $Root -Filter 'msedgewebview2.exe' -File -Recurse)
    if ($matches.Count -ne 1) { throw 'Repair source must contain exactly one complete runtime' }
    return $matches[0].DirectoryName
}

function Repair-Runtime([string]$Root, $Manifest, [string]$RepairSource, [string]$Workspace) {
    if (-not $Manifest) { throw 'Repair requires webview2-manifest.json from a release bundle' }
    $sourceRoot = $RepairSource
    if (-not $sourceRoot) {
        $uri = [Uri]$Manifest.upstream.url
        if ($uri.Scheme -ne 'https' -or $uri.Host -ne 'msedge.sf.dl.delivery.mp.microsoft.com' -or
            $Manifest.upstream.sha256 -notmatch '^[a-fA-F0-9]{64}$') {
            throw 'No pinned Microsoft repair source; supply -Source with an intact offline bundle'
        }
        $cab = Join-Path $Workspace 'runtime.cab'
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -UseBasicParsing -Uri $uri.AbsoluteUri -OutFile $cab -TimeoutSec 120
        if ((Get-Sha256 $cab) -ne $Manifest.upstream.sha256) {
            throw 'Downloaded repair CAB checksum does not match the pinned release'
        }
        $expanded = Join-Path $Workspace 'expanded'
        [void][IO.Directory]::CreateDirectory($expanded)
        Invoke-Native (Join-Path $env:SystemRoot 'System32/expand.exe') @($cab, '-F:*', $expanded)
        $sourceRoot = $expanded
    } elseif ([IO.File]::Exists($sourceRoot)) {
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $expanded = Join-Path $Workspace 'expanded'
        $archive = [IO.Compression.ZipFile]::OpenRead([IO.Path]::GetFullPath($sourceRoot))
        try {
            foreach ($entry in $archive.Entries) {
                $name = $entry.FullName.TrimEnd('/')
                if ($name) { [void](Get-ChildPath $expanded $name) }
                if (($entry.ExternalAttributes -shr 16 -band 0xf000) -eq 0xa000) {
                    throw 'Repair ZIP must not contain symbolic links'
                }
            }
        } finally { $archive.Dispose() }
        [IO.Compression.ZipFile]::ExtractToDirectory([IO.Path]::GetFullPath($sourceRoot), $expanded)
        $sourceRoot = $expanded
    }
    $sourceRoot = Get-SourceRuntime $sourceRoot
    $sourceIssues = @(Get-Issues $sourceRoot $Manifest.architecture $Manifest)
    if ($sourceIssues.Count) { throw "Repair source failed validation: $($sourceIssues -join '; ')" }
    $count = 0
    foreach ($entry in $Manifest.files.PSObject.Properties) {
        $target = Get-ChildPath $Root $entry.Name
        if ([IO.File]::Exists($target) -and
            (Get-Sha256 $target) -eq $entry.Value) { continue }
        $inputPath = Get-ChildPath $sourceRoot $entry.Name
        [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($target))
        $temporary = $target + '.av-' + [Guid]::NewGuid().ToString('N')
        try {
            [IO.File]::Copy($inputPath, $temporary)
            if ([IO.File]::Exists($target)) { [IO.File]::Replace($temporary, $target, [NullString]::Value) }
            else { [IO.File]::Move($temporary, $target) }
            $count++
        } finally { if ([IO.File]::Exists($temporary)) { [IO.File]::Delete($temporary) } }
    }
    return $count
}

try {
    if (-not $BundleDir) { $BundleDir = $PSScriptRoot }
    $BundleDir = [IO.Path]::GetFullPath($BundleDir)
    $manifestPath = Join-Path $BundleDir $ManifestName
    $manifest = $null
    if ([IO.File]::Exists($manifestPath)) {
        $manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($manifest.schema -ne 1 -or -not $manifest.files -or -not $manifest.files.PSObject.Properties.Count) {
            throw 'Invalid WebView2 release manifest'
        }
    }
    if (-not $RuntimeDir) {
        if ($manifest) { $RuntimeDir = Join-Path $BundleDir 'runtime' }
        elseif ($env:WEBVIEW2_BROWSER_EXECUTABLE_FOLDER) { $RuntimeDir = $env:WEBVIEW2_BROWSER_EXECUTABLE_FOLDER }
        else { throw 'Supply -BundleDir or -RuntimeDir with a complete Fixed Version runtime' }
    }
    $RuntimeDir = [IO.Path]::GetFullPath($RuntimeDir)
    if (-not $Architecture) {
        if ($manifest) { $Architecture = $manifest.architecture }
        elseif ([IntPtr]::Size -eq 4) { $Architecture = 'x86' }
        elseif ([Runtime.InteropServices.RuntimeInformation]::ProcessArchitecture.ToString() -eq 'Arm64') { $Architecture = 'arm64' }
        else { $Architecture = 'x64' }
    }
    if ($Architecture -notin @('x64', 'x86', 'arm64')) { throw 'Unsupported runtime architecture' }
    $issues = @(Get-Issues $RuntimeDir $Architecture $manifest)
    $repaired = 0
    if ($Mode -eq 'Fix' -and $issues.Count) {
        if ($manifest -and $manifest.architecture -ne $Architecture) {
            throw "Bundle architecture $($manifest.architecture) does not match requested $Architecture"
        }
        $tempRoot = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\')
        $Stage = Join-Path $tempRoot ('auroraview-webview2-' + [Guid]::NewGuid().ToString('N'))
        [void][IO.Directory]::CreateDirectory($Stage)
        $repaired = Repair-Runtime $RuntimeDir $manifest $Source $Stage
        $issues = @(Get-Issues $RuntimeDir $Architecture $manifest)
    }
    if ($issues.Count -and $Mode -ne 'Check') { throw ($issues -join '; ') }
    if (-not $issues.Count -and $Mode -ne 'Check') {
        Invoke-Native (Join-Path $env:SystemRoot 'System32/icacls.exe') @(
            $RuntimeDir, '/grant', '*S-1-15-2-2:(OI)(CI)(RX)', '/grant', '*S-1-15-2-1:(OI)(CI)(RX)'
        )
        [Environment]::SetEnvironmentVariable($EnvName, $RuntimeDir, 'Process')
        if (-not $ProcessOnly) { [Environment]::SetEnvironmentVariable($EnvName, $RuntimeDir, 'User') }
    }
    $report = [ordered]@{
        ready = ($issues.Count -eq 0); runtime_dir = $RuntimeDir; architecture = $Architecture
        version = $(if ($manifest) { $manifest.runtime_version } else { $null })
        errors = @($issues); repaired_files = $repaired
        environment_scope = $(if ($Mode -eq 'Check') { 'unchanged' } elseif ($ProcessOnly) { 'Process' } else { 'User' })
    }
    if ($Json) { $report | ConvertTo-Json -Depth 8 -Compress }
    else {
        if ($report.ready) { Write-Host "WebView2 ready: $RuntimeDir ($Architecture)" }
        else { Write-Host ($issues -join "`n") }
        if ($Mode -ne 'Check' -and -not $ProcessOnly) { Write-Host 'Restart already-running editors and launchers to apply the user environment.' }
    }
    if (-not $report.ready) { exit 2 }
} catch {
    if ($Json) { @{ ready = $false; errors = @($_.Exception.Message) } | ConvertTo-Json -Compress }
    else { [Console]::Error.WriteLine($_.Exception.Message) }
    exit 1
} finally {
    if ($Stage -and [IO.Directory]::Exists($Stage)) {
        $resolved = [IO.Path]::GetFullPath($Stage)
        $parent = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\') + '\'
        if (-not $resolved.StartsWith($parent, [StringComparison]::OrdinalIgnoreCase) -or
            -not [IO.Path]::GetFileName($resolved).StartsWith('auroraview-webview2-')) {
            throw 'Refusing cleanup outside the repair workspace'
        }
        Remove-Item -LiteralPath $resolved -Recurse -Force
    }
}
