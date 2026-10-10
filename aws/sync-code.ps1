# Safe source staging: agent source of truth -> ignored Docker build context.
# No file is deleted. -Check verifies exact file sets and hashes without writing.
param([switch]$Check)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path $PSScriptRoot -Parent
$runtimeRoot = Join-Path $PSScriptRoot "agent-runtime"
$allowedExtensions = @(".py", ".json", ".md")
$credentialPatterns = @(
    "(?:AKIA|ASIA)[A-Z0-9]{16}",
    "-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
    '(?i)(?:api[_-]?key|secret[_-]?key|access[_-]?key)\s*[:=]\s*["''][^"'']{12,}["'']'
)

function Get-SourceFiles([string]$SourceRoot) {
    Get-ChildItem -LiteralPath $SourceRoot -Recurse -File | Where-Object {
        $allowedExtensions -contains $_.Extension.ToLowerInvariant() -and
        $_.FullName -notmatch "[\\/]__pycache__[\\/]"
    }
}

function Sync-Tree([string]$SourceRoot, [string]$DestinationRoot) {
    $expected = @{}
    foreach ($sourceFile in (Get-SourceFiles $SourceRoot)) {
        $sourceText = Get-Content -Raw -LiteralPath $sourceFile.FullName
        foreach ($pattern in $credentialPatterns) {
            if ($sourceText -match $pattern) {
                throw "credential-like literal detected in reviewed source file: $($sourceFile.FullName)"
            }
        }
        $relative = $sourceFile.FullName.Substring($SourceRoot.Length).TrimStart([char[]]"\/")
        $expected[$relative] = (Get-FileHash -Algorithm SHA256 -LiteralPath $sourceFile.FullName).Hash
        $destinationFile = Join-Path $DestinationRoot $relative
        if (-not $Check) {
            $destinationDirectory = Split-Path $destinationFile -Parent
            New-Item -ItemType Directory -Path $destinationDirectory -Force | Out-Null
            Copy-Item -LiteralPath $sourceFile.FullName -Destination $destinationFile -Force
        }
    }

    $problems = New-Object System.Collections.Generic.List[string]
    foreach ($relative in $expected.Keys) {
        $destinationFile = Join-Path $DestinationRoot $relative
        if (-not (Test-Path -LiteralPath $destinationFile -PathType Leaf)) {
            $problems.Add("missing: $destinationFile")
            continue
        }
        $actualHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $destinationFile).Hash
        if ($actualHash -ne $expected[$relative]) {
            $problems.Add("hash mismatch: $destinationFile")
        }
    }

    if (Test-Path -LiteralPath $DestinationRoot) {
        foreach ($destinationFile in (Get-ChildItem -LiteralPath $DestinationRoot -Recurse -File)) {
            $relative = $destinationFile.FullName.Substring($DestinationRoot.Length).TrimStart([char[]]"\/")
            if (-not $expected.ContainsKey($relative)) {
                $problems.Add("unexpected file (preserved): $($destinationFile.FullName)")
            }
        }
    }
    if ($problems.Count -gt 0) {
        throw ($problems -join [Environment]::NewLine)
    }
}

Sync-Tree `
    (Join-Path $repoRoot "agent\commentator") `
    (Join-Path $runtimeRoot "commentator")
Sync-Tree `
    (Join-Path $repoRoot "agent\personality") `
    (Join-Path $runtimeRoot "personality")
Sync-Tree `
    (Join-Path $repoRoot "agent\eval\fixtures") `
    (Join-Path $runtimeRoot "eval\fixtures")

$mode = if ($Check) { "check" } else { "sync" }
Write-Host "[$mode] reviewed source allowlist staged with exact file-set/hash checks; high-signal credential scan passed"
