<#
.SYNOPSIS
    One-click full-portfolio end-to-end verification script for QuantumVista Studio v9.0
    (26 C++20 engines) and QShield PQC Enterprise v2.0 (7 zero-dependency C++20 engines)
    = 33 C++20 engines (PowerShell 5.1 strict-mode safe, pure ASCII).

.DESCRIPTION
    Executes the complete pure-software dual-repository verification pipeline (17 stages):
      1. Portfolio-wide Markdown link, 33-engine CMake/build_native parity, v9.0.0/v2.0.0
         version parity, and frontend UI-hygiene audit
      2. QuantumVista Studio v9.0 (01-quantum-cloud-platform):
         doctor, pytest -q, Node JS engine tests, frontend tsc --noEmit, Vite build,
         bench-summary, example 13 pure-software, example 14 Shor ECDLP / Grover PoW / FTQC
      3. QShield PQC Enterprise v2.0 (02-pqc-security-platform):
         doctor, pytest -q, CLI bench, CLI demo, example 05 Bitcoin PQC migration,
         frontend tsc --noEmit, Vite build
      4. GitHub open-source pre-flight audit (secrets, tracked caches, OSS files,
         Python AST, Markdown links, file sizes)

    Prints a crisp PASS/FAIL summary table with per-stage exit codes and elapsed seconds,
    and exits with status code 0 only if all stages succeed (non-zero otherwise).

.PARAMETER StopOnFailure
    Abort remaining stages immediately after the first failing stage.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts/verify_all.ps1

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts/verify_all.ps1 -StopOnFailure
#>

[CmdletBinding()]
param(
    [switch]$StopOnFailure
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Continue"

try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    $OutputEncoding = [System.Text.Encoding]::UTF8
} catch {
    # Non-interactive host without console handle; ignore safely.
}
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONDONTWRITEBYTECODE = "1"

$WorkspaceRoot = Split-Path -Parent $PSScriptRoot
$QvRoot = Join-Path $WorkspaceRoot "01-quantum-cloud-platform"
$QvFrontend = Join-Path $QvRoot "frontend"
$QsRoot = Join-Path $WorkspaceRoot "02-pqc-security-platform"
$QsFrontend = Join-Path $QsRoot "frontend"

function Resolve-PythonExecutable {
    param(
        [Parameter(Mandatory = $true)]
        [string]$RepoRoot,
        [string]$FallbackRepoRoot = ""
    )

    $candidates = @(
        (Join-Path $RepoRoot ".venv\Scripts\python.exe")
    )
    if (-not [string]::IsNullOrWhiteSpace($FallbackRepoRoot)) {
        $candidates += (Join-Path $FallbackRepoRoot ".venv\Scripts\python.exe")
    }

    foreach ($cand in $candidates) {
        if (Test-Path -LiteralPath $cand -PathType Leaf) {
            return $cand
        }
    }

    $cmd = Get-Command "python" -ErrorAction SilentlyContinue
    if ($null -ne $cmd -and -not [string]::IsNullOrWhiteSpace($cmd.Source)) {
        return $cmd.Source
    }

    return $candidates[0]
}

function Resolve-ToolExecutable {
    param(
        [Parameter(Mandatory = $true)]
        [string]$ToolName
    )

    $cmd = Get-Command $ToolName -ErrorAction SilentlyContinue
    if ($null -ne $cmd -and -not [string]::IsNullOrWhiteSpace($cmd.Source)) {
        return $cmd.Source
    }
    return $ToolName
}

function Invoke-VerifyStage {
    param(
        [Parameter(Mandatory = $true)]
        [int]$Index,
        [Parameter(Mandatory = $true)]
        [int]$Total,
        [Parameter(Mandatory = $true)]
        [string]$Name,
        [Parameter(Mandatory = $true)]
        [string]$WorkingDir,
        [Parameter(Mandatory = $true)]
        [string]$Executable,
        [Parameter(Mandatory = $true)]
        [string[]]$Arguments,
        [Parameter(Mandatory = $true)]
        [AllowEmptyCollection()]
        [System.Collections.ArrayList]$ResultList
    )

    $divider = "-" * 90
    Write-Output ""
    Write-Output $divider
    Write-Output ("[{0}/{1}] {2}" -f $Index, $Total, $Name)
    Write-Output ("  CWD : {0}" -f $WorkingDir)
    Write-Output ("  CMD : {0} {1}" -f $Executable, ($Arguments -join " "))
    Write-Output $divider

    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $exitCode = 1

    if (-not (Test-Path -LiteralPath $WorkingDir -PathType Container)) {
        Write-Output ("[ERROR] Working directory not found: {0}" -f $WorkingDir)
    } elseif (-not (Test-Path -LiteralPath $Executable -PathType Leaf)) {
        Write-Output ("[ERROR] Executable not found: {0}" -f $Executable)
    } else {
        Push-Location -LiteralPath $WorkingDir
        try {
            $global:LASTEXITCODE = 0
            & $Executable @Arguments
            if ($null -eq $global:LASTEXITCODE) {
                $exitCode = 0
            } else {
                $exitCode = [int]$global:LASTEXITCODE
            }
        } catch {
            Write-Output ("[ERROR] Stage threw exception: {0}" -f $_.Exception.Message)
            $exitCode = 1
        } finally {
            Pop-Location
        }
    }

    $sw.Stop()
    $passed = ($exitCode -eq 0)
    $statusText = if ($passed) { "PASS" } else { "FAIL" }
    Write-Output ("--> [{0}] {1} (exit={2}, elapsed={3:F2}s)" -f $statusText, $Name, $exitCode, $sw.Elapsed.TotalSeconds)

    [void]$ResultList.Add([PSCustomObject]@{
        Index      = $Index
        Stage      = $Name
        Status     = $statusText
        Passed     = $passed
        ExitCode   = $exitCode
        ElapsedSec = [Math]::Round($sw.Elapsed.TotalSeconds, 2)
    })
}

$QvPython = Resolve-PythonExecutable -RepoRoot $QvRoot -FallbackRepoRoot $QsRoot
$QsPython = Resolve-PythonExecutable -RepoRoot $QsRoot -FallbackRepoRoot $QvRoot
$RootPython = Resolve-PythonExecutable -RepoRoot $QvRoot -FallbackRepoRoot $QsRoot
$NodeExe = Resolve-ToolExecutable -ToolName "node"
$NpxCmd = Resolve-ToolExecutable -ToolName "npx.cmd"
$NpmCmd = Resolve-ToolExecutable -ToolName "npm.cmd"

$Stages = @(
    @{
        Name       = "Portfolio: Link, CMake (33), Version & UI-Hygiene"
        WorkingDir = $WorkspaceRoot
        Executable = $RootPython
        Arguments  = @("scripts/verify_portfolio_links_and_versions.py")
    },
    @{
        Name       = "QuantumVista v9.0: CLI doctor (26/26 C++20)"
        WorkingDir = $QvRoot
        Executable = $QvPython
        Arguments  = @("-m", "quantumvista.cli", "doctor")
    },
    @{
        Name       = "QuantumVista v9.0: pytest -q"
        WorkingDir = $QvRoot
        Executable = $QvPython
        Arguments  = @("-m", "pytest", "-q", "-p", "no:cacheprovider")
    },
    @{
        Name       = "QuantumVista v9.0: Node JS engine tests"
        WorkingDir = $QvRoot
        Executable = $NodeExe
        Arguments  = @("tests/test_js_engine.mjs")
    },
    @{
        Name       = "QuantumVista v9.0: frontend tsc --noEmit"
        WorkingDir = $QvFrontend
        Executable = $NpxCmd
        Arguments  = @("tsc", "--noEmit")
    },
    @{
        Name       = "QuantumVista v9.0: frontend Vite build"
        WorkingDir = $QvFrontend
        Executable = $NpmCmd
        Arguments  = @("run", "build")
    },
    @{
        Name       = "QuantumVista v9.0: CLI bench-summary"
        WorkingDir = $QvRoot
        Executable = $QvPython
        Arguments  = @("-m", "quantumvista.cli", "bench-summary")
    },
    @{
        Name       = "QuantumVista v9.0: example 13 pure-software"
        WorkingDir = $QvRoot
        Executable = $QvPython
        Arguments  = @("examples/13_pure_software_v8_noise_compare_and_csv_solvers.py")
    },
    @{
        Name       = "QuantumVista v9.0: example 14 Shor ECDLP & Grover PoW"
        WorkingDir = $QvRoot
        Executable = $QvPython
        Arguments  = @("examples/14_quantum_bitcoin_ecdlp_shor_and_grover_pow.py")
    },
    @{
        Name       = "QShield PQC v2.0: CLI doctor (7/7 C++20 KAT)"
        WorkingDir = $QsRoot
        Executable = $QsPython
        Arguments  = @("-m", "qshield", "doctor")
    },
    @{
        Name       = "QShield PQC v2.0: pytest -q"
        WorkingDir = $QsRoot
        Executable = $QsPython
        Arguments  = @("-m", "pytest", "-q", "-p", "no:cacheprovider")
    },
    @{
        Name       = "QShield PQC v2.0: CLI bench (AVX2+OpenMP)"
        WorkingDir = $QsRoot
        Executable = $QsPython
        Arguments  = @("-m", "qshield", "bench", "--iterations", "10")
    },
    @{
        Name       = "QShield PQC v2.0: CLI demo (end-to-end)"
        WorkingDir = $QsRoot
        Executable = $QsPython
        Arguments  = @("-m", "qshield", "demo")
    },
    @{
        Name       = "QShield PQC v2.0: example 05 Bitcoin PQC migration"
        WorkingDir = $QsRoot
        Executable = $QsPython
        Arguments  = @("examples/05_bitcoin_quantum_audit_and_pqc_migration.py")
    },
    @{
        Name       = "QShield PQC v2.0: frontend tsc --noEmit"
        WorkingDir = $QsFrontend
        Executable = $NpxCmd
        Arguments  = @("tsc", "--noEmit")
    },
    @{
        Name       = "QShield PQC v2.0: frontend Vite build"
        WorkingDir = $QsFrontend
        Executable = $NpmCmd
        Arguments  = @("run", "build")
    },
    @{
        Name       = "Portfolio: GitHub open-source pre-flight audit"
        WorkingDir = $WorkspaceRoot
        Executable = $RootPython
        Arguments  = @("scripts/github_preflight_audit.py")
    }
)

$totalTimer = [System.Diagnostics.Stopwatch]::StartNew()
$banner = "=" * 90
Write-Output $banner
Write-Output "  Pure-Software Dual-Flagship Portfolio v9.0 / v2.0 (33 C++20 engines) -- Full End-to-End Verification"
Write-Output ("  Workspace : {0}" -f $WorkspaceRoot)
Write-Output ("  Started   : {0}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"))
Write-Output $banner

$results = New-Object System.Collections.ArrayList
$totalStages = $Stages.Count
for ($i = 0; $i -lt $totalStages; $i++) {
    $stage = $Stages[$i]
    Invoke-VerifyStage `
        -Index ($i + 1) `
        -Total $totalStages `
        -Name $stage.Name `
        -WorkingDir $stage.WorkingDir `
        -Executable $stage.Executable `
        -Arguments $stage.Arguments `
        -ResultList $results

    if ($StopOnFailure -and $results.Count -gt 0 -and -not $results[$results.Count - 1].Passed) {
        $lastRes = $results[$results.Count - 1]
        Write-Output ""
        Write-Output ("[ABORT] -StopOnFailure set; stopping after failed stage: {0}" -f $lastRes.Stage)
        break
    }
}

$totalTimer.Stop()

$passedCount = @($results | Where-Object { $_.Passed }).Count
$failedCount = @($results | Where-Object { -not $_.Passed }).Count
$overallStatus = if ($failedCount -eq 0 -and $results.Count -eq $totalStages) { "PASS" } else { "FAIL" }

Write-Output ""
Write-Output $banner
Write-Output "  VERIFICATION SUMMARY"
Write-Output $banner
Write-Output ("  {0,-3}  {1,-52}  {2,-6}  {3,4}  {4,10}" -f "#", "Stage", "Status", "Exit", "Elapsed")
Write-Output ("  {0,-3}  {1,-52}  {2,-6}  {3,4}  {4,10}" -f "---", ("-" * 52), "------", "----", "----------")

foreach ($r in $results) {
    $elapsedFmt = "{0:F2}s" -f $r.ElapsedSec
    Write-Output ("  {0,-3}  {1,-52}  {2,-6}  {3,4}  {4,10}" -f $r.Index, $r.Stage, $r.Status, $r.ExitCode, $elapsedFmt)
}

Write-Output $banner
Write-Output ("  OVERALL: {0} | Passed: {1}/{2} | Failed: {3} | Total Elapsed: {4:F2}s" -f `
    $overallStatus, $passedCount, $totalStages, $failedCount, $totalTimer.Elapsed.TotalSeconds)
Write-Output $banner

if ($failedCount -gt 0 -or $results.Count -ne $totalStages) {
    exit 1
}
exit 0
