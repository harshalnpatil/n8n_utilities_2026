<#
.SYNOPSIS
    CLI wrapper for n8n extract/sync utilities.
.DESCRIPTION
    Thin wrapper that bakes in defaults (--instance primary, --dotenv ./secrets/.env.n8n)
    and shortens invocations. Run  .\n8n help  to see all subcommands.
.EXAMPLE
    .\n8n backup
    .\n8n status
    .\n8n push --dry-run
    .\n8n diff --workflow-id abc123
    .\n8n review workflows/primary/my_wf/workflow.json
#>

# Do not use a param block here. PowerShell tries to bind single-dash
# pass-through flags like -w as script/common parameters before
# ValueFromRemainingArguments can capture them.
$Command = if ($args.Count -gt 0) { [string]$args[0] } else { $null }
# @() keeps a lone remaining argument a real array. (Assigning an if-result
# unrolls single-element collections, which made @Rest splat a scalar string
# into characters for external commands.)
$Rest = @()
if ($args.Count -gt 1) { $Rest = @($args[1..($args.Count - 1)]) }

$ErrorActionPreference = 'Stop'

# ── paths ────────────────────────────────────────────────────────────────
$ScriptsDir = Join-Path $PSScriptRoot 'scripts'
$SyncScript = Join-Path $ScriptsDir 'n8n_sync.py'
$DiffScript = Join-Path $ScriptsDir 'workflow_diff_server.py'
$ReviewScript = Join-Path $ScriptsDir 'review_workflow.py'
$PrepareScript = Join-Path $ScriptsDir 'workflow_prepare.py'
$ExecutionsScript = Join-Path $ScriptsDir 'n8n_executions.py'
$RunDraftScript   = Join-Path $ScriptsDir 'n8n_run_draft.py'
$FoldersScript    = Join-Path $ScriptsDir 'n8n_folders.py'
$DiagramScript    = Join-Path $ScriptsDir 'n8n_diagram.py'
$StashScript      = Join-Path $ScriptsDir 'n8n_stash.py'

# ── defaults ─────────────────────────────────────────────────────────────
$DefaultInstance = 'primary'
$DefaultDotenv   = './secrets/.env.n8n'

# ── helpers ──────────────────────────────────────────────────────────────
function Has-Flag([string]$flag, [string[]]$args) {
    foreach ($a in $args) { if ($a -eq $flag) { return $true } }
    return $false
}

function Inject-Defaults([string[]]$extra) {
    $out = @()
    $hasInstance = Has-Flag '--instance' $extra
    $hasDotenv   = Has-Flag '--dotenv'   $extra
    if (-not $hasInstance) { $out += '--instance', $DefaultInstance }
    if (-not $hasDotenv)   { $out += '--dotenv',   $DefaultDotenv }
    $out += $extra
    return $out
}

# ── subcommands ──────────────────────────────────────────────────────────
function Show-Help {
    Write-Host ''
    Write-Host '  n8n CLI wrapper — subcommands' -ForegroundColor Cyan
    Write-Host ''
    Write-Host '    backup   [flags]       Pull all workflows from server to local repo'
    Write-Host '    pull     [flags]       Alias for backup'
    Write-Host '    status   [flags]       Show drift between local and server'
    Write-Host '    push     [flags]       Push local changes to server'
    Write-Host '    register --workflow-id <id>  Register one local draft, then target push to create it'
    Write-Host '    sync     [flags]       Two-way sync (sync-two-way mode)'
    Write-Host '    diff     [flags]       Print semantic diff (use --browser for the viewer)'
    Write-Host '    prepare  [flags]       Mirror top-level workflow fields into activeVersion and validate JSON'
    Write-Host '    review   <path> [flags]  Generate review context or run the quality gate for a workflow'
    Write-Host '    executions [flags]     Query execution logs for a workflow or single execution'
    Write-Host '    run-draft [flags]      Preview or start one inactive draft in manual mode'
    Write-Host '    activate [flags]      Activate a workflow on the n8n instance'
    Write-Host '    deactivate [flags]    Deactivate a workflow on the n8n instance'
    Write-Host '    retry [flags]         Retry a failed execution (latest saved workflow by default)'
    Write-Host '    stop [flags]          Stop a running execution'
    Write-Host '    folders [flags]       List all folders in the instance project'
    Write-Host '    unfiled [flags]       List workflows whose folderId is null/empty'
    Write-Host '    move [flags]          Move a workflow into a folder'
    Write-Host '    diagram [flags]       Generate simplified Mermaid + SVG diagram for a workflow'
    Write-Host '    stash [flags]         Move local workflow exports into ignored .stash/ (list/show/drop)'
    Write-Host '    pop [selector]        Restore a stash entry (default: newest complete)'
    Write-Host '    help                   Show this message'
    Write-Host ''
    Write-Host '  Defaults: --instance primary --dotenv ./secrets/.env.n8n' -ForegroundColor DarkGray
    Write-Host '  Override: .\n8n backup --instance secondary' -ForegroundColor DarkGray
    Write-Host '  Pass-through: any extra flags are forwarded to the underlying script.' -ForegroundColor DarkGray
    Write-Host '  Per-command help: .\n8n backup --help' -ForegroundColor DarkGray
    Write-Host ''
}

switch ($Command) {

    { $_ -in 'backup', 'pull', 'status', 'push', 'register' } {
        $args2 = Inject-Defaults $Rest
        $mode = if ($Command -eq 'pull') { 'backup' } else { $Command }
        python $SyncScript --mode $mode @args2
        exit $LASTEXITCODE
    }

    'sync' {
        $args2 = Inject-Defaults $Rest
        python $SyncScript --mode sync-two-way @args2
    }

    'diff' {
        $args2 = Inject-Defaults $Rest
        python $DiffScript @args2
    }

    'prepare' {
        $args2 = Inject-Defaults $Rest
        python $PrepareScript @args2
    }

    'review' {
        $args2 = Inject-Defaults $Rest
        python $ReviewScript @args2
    }

    'executions' {
        $args2 = Inject-Defaults $Rest
        python $ExecutionsScript --mode executions @args2
        exit $LASTEXITCODE
    }

    'run-draft' {
        $args2 = Inject-Defaults $Rest
        python $RunDraftScript @args2
        exit $LASTEXITCODE
    }

    'activate' {
        $args2 = Inject-Defaults $Rest
        python $ExecutionsScript --mode activate @args2
        exit $LASTEXITCODE
    }

    'deactivate' {
        $args2 = Inject-Defaults $Rest
        python $ExecutionsScript --mode deactivate @args2
        exit $LASTEXITCODE
    }

    'retry' {
        $args2 = Inject-Defaults $Rest
        python $ExecutionsScript --mode retry @args2
        exit $LASTEXITCODE
    }

    'stop' {
        $args2 = Inject-Defaults $Rest
        python $ExecutionsScript --mode stop @args2
        exit $LASTEXITCODE
    }

    'folders' {
        $args2 = Inject-Defaults $Rest
        python $FoldersScript --mode folders @args2
    }

    'unfiled' {
        $args2 = Inject-Defaults $Rest
        python $FoldersScript --mode unfiled @args2
    }

    'move' {
        $args2 = Inject-Defaults $Rest
        python $FoldersScript --mode move @args2
    }

    'diagram' {
        $args2 = Inject-Defaults $Rest
        python $DiagramScript @args2
    }

    { $_ -in 'stash', 'pop' } {
        # n8n_stash.py is local-only: no --instance/--dotenv defaults are injected.
        python $StashScript $Command @Rest
    }

    { $_ -in 'help', '--help', '-h', '', $null } {
        Show-Help
    }

    default {
        Write-Host "Unknown command: $Command" -ForegroundColor Red
        Show-Help
        exit 1
    }
}
