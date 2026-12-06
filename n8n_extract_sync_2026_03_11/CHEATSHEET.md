# n8n Extract Sync — command cheatsheet

Run commands from **your workflows repo** (`n8n_workflows_2026_01_25`). Defaults: `--instance primary --dotenv ./secrets/.env.n8n`. Override any default by passing the flag explicitly. See [REFERENCE.md](REFERENCE.md) for environment variables and behavior notes.

## Setup

### macOS / POSIX

```bash
# Alias (add to your ~/.bashrc, ~/.zshrc, or ~/.bash_profile):
alias n8n="$HOME/Documents/n8n_utilities_2026/n8n_extract_sync_2026_03_11/n8n"
```

### Windows PowerShell

```powershell
# Alias (add to your PowerShell profile for convenience):
# Set-Alias n8n "$HOME\Documents\n8n_utilities_2026\n8n_extract_sync_2026_03_11\n8n.ps1"
```

## Help

```bash
# macOS / POSIX
n8n help                    # list all subcommands
n8n backup --help           # per-command flag reference
```

```powershell
# Windows
..\n8n_utilities_2026\n8n_extract_sync_2026_03_11\n8n.ps1 help
..\n8n_utilities_2026\n8n_extract_sync_2026_03_11\n8n.ps1 backup --help
```

## Backup

```bash
# macOS / POSIX
n8n backup
n8n backup --dry-run
n8n backup --verbose        # show unchanged workflows too
```

```powershell
# Windows
.\n8n backup
.\n8n backup --dry-run
.\n8n backup --verbose
```

## Status

```bash
# macOS / POSIX
n8n status
n8n status --verbose
```

```powershell
# Windows
.\n8n status
.\n8n status --verbose
```

## Push

```bash
# macOS / POSIX
n8n push --dry-run
n8n push --workflow-id <id>                   # single-workflow push (after diff approval)
n8n push --workflow-id <id> --force           # overwrite remote even if it changed since last sync
n8n push --workflow-id <id> --force --dry-run # preview a force push (shows PUSH instead of CONFLICT)
n8n push --verbose                            # show unchanged workflows too
```

```powershell
# Windows
.\n8n push --dry-run
.\n8n push --workflow-id <id>
.\n8n push --workflow-id <id> --force
.\n8n push --workflow-id <id> --force --dry-run
.\n8n push --verbose
```

## Register a local draft

```powershell
.\n8n register --workflow-id <local-draft-id>  # records one reviewed draft as pending creation
.\n8n push --workflow-id <local-draft-id>       # creates it, then refreshes the mirror with its server ID
```

`register` never creates a server workflow and only accepts one workflow ID. Pending drafts are excluded from broad `push` and `sync` runs. Use a targeted push after registration.

## Two-way sync

```bash
# macOS / POSIX
n8n sync --dry-run
n8n sync --verbose
```

```powershell
# Windows
.\n8n sync --dry-run
.\n8n sync --verbose
```

## Workflow diff

```bash
# macOS / POSIX
n8n diff --workflow-id <WORKFLOW_ID>
n8n diff --local-path workflows/primary/<slug>/workflow.json
```

```powershell
# Windows
.\n8n diff --workflow-id <WORKFLOW_ID>
.\n8n diff --local-path workflows/primary/<slug>/workflow.json
```

The default prints a semantic text diff and exits. Use `--format json` for machine parsing or `--include-raw` for a JSON report with the raw line-level diff.
Pass `--browser` to start the viewer at `http://127.0.0.1:8765` and open it. For automated viewer tests, use `--browser --no-browser` to start the server without opening a browser.

## Prepare workflow JSON after edits

```bash
# macOS / POSIX
n8n prepare --workflow-id <WORKFLOW_ID>
n8n prepare --local-path workflows/primary/<slug>/workflow.json
n8n prepare --workflow-id <WORKFLOW_ID> --check
```

```powershell
# Windows
.\n8n prepare --workflow-id <WORKFLOW_ID>
.\n8n prepare --local-path workflows/primary/<slug>/workflow.json
.\n8n prepare --workflow-id <WORKFLOW_ID> --check
```

Mirrors top-level workflow fields into `activeVersion` and validates JSON before `diff` or `push`.

## Review

```bash
# macOS / POSIX
n8n review workflows/primary/<workflow_slug>/workflow.json --quality-gate
n8n review workflows/primary/<workflow_slug>/workflow.json --quality-gate --changed-only
n8n review workflows/primary/<workflow_slug>/workflow.json --quality-gate --include-executions --workflow-id <id>
```

```powershell
# Windows
.\n8n review workflows/primary/<workflow_slug>/workflow.json --quality-gate
.\n8n review workflows/primary/<workflow_slug>/workflow.json --quality-gate --changed-only
.\n8n review workflows/primary/<workflow_slug>/workflow.json --quality-gate --include-executions --workflow-id <id>
```

Outputs: `.n8n_sync/review_context.json`, `.n8n_sync/review_report.md`

`--quality-gate` returns a nonzero exit code only for error-level findings. Advisory findings stay visible in the report, but they do not block the command.

## Credentials copy

```bash
# macOS / POSIX
n8n creds --source secondary --target primary --dry-run
n8n creds --source secondary --target primary --output-report-path cred_copy_report.json
n8n creds --source tertiary --target primary --output-report-path cred_copy_tertiary_report.json
```

```powershell
# Windows
.\n8n creds --source secondary --target primary --dry-run
.\n8n creds --source secondary --target primary --output-report-path cred_copy_report.json
.\n8n creds --source tertiary --target primary --output-report-path cred_copy_tertiary_report.json
```

## Execution logs

```bash
# macOS / POSIX
n8n executions --workflow-id <id>                          # last 10 executions (text table)
n8n executions --workflow-id <id> --limit 20               # more results
n8n executions --workflow-id <id> --status error           # filter to errors only
n8n executions --workflow-id <id> --format json            # filtered JSON output
n8n executions --execution-id <execId>                     # single execution detail
n8n executions --execution-id <execId> --include-data      # include per-node diagnostic summaries
n8n executions --execution-id <execId> --export-raw <private-file>  # interactive human use
```

Execution output includes only IDs, statuses, timings, and per-node outcomes. For a node name, match its one-based index against the workflow snapshot. For interactive human use, export raw data only into a private local directory outside the workspace and shared or synced folders.

```powershell
# Windows
.\n8n executions --workflow-id <id>
.\n8n executions --workflow-id <id> --limit 20
.\n8n executions --workflow-id <id> --status error
.\n8n executions --workflow-id <id> --format json
.\n8n executions --execution-id <execId>
.\n8n executions --execution-id <execId> --include-data
```

## Activate / Deactivate

```bash
# macOS / POSIX
n8n activate --workflow-id <id>        # activate a workflow on the n8n instance
n8n deactivate --workflow-id <id>      # deactivate a workflow on the n8n instance
```

```powershell
# Windows
.\n8n activate --workflow-id <id>
.\n8n deactivate --workflow-id <id>
```

These replace the old `curl` one-liners for activate/deactivate. The API key is read from `--dotenv` (default: `./secrets/.env.n8n`).

## Retry / Stop execution

```bash
# macOS / POSIX
n8n retry --execution-id <id>                 # retry with latest saved workflow (loadWorkflow=true, default)
n8n retry --execution-id <id> --dry-run       # preview the POST URL + payload without calling the API
n8n retry --execution-id <id> --no-load-workflow  # retry with the workflow version captured at execution time
n8n stop  --execution-id <id>                 # stop a running execution
```

```powershell
# Windows
.\n8n retry --execution-id <id>
.\n8n retry --execution-id <id> --dry-run
.\n8n retry --execution-id <id> --no-load-workflow
.\n8n stop  --execution-id <id>
```

`retry` replays the ORIGINAL trigger data from the failed execution. With `loadWorkflow=true` (the default), it runs against the CURRENTLY SAVED workflow on the server, not the version captured when the execution first ran. This is the "report error, fix workflow, push, re-run" closed loop:

1. Inspect the failed run: `n8n executions --execution-id <id> --include-data` (POSIX) or `.\n8n executions --execution-id <id> --include-data` (Windows).
2. Fix the workflow JSON locally, then run the validation gates (`prepare`, `diff`, `review`).
3. Get explicit user approval, then `n8n push --workflow-id <wf-id>` so the fix is live on the server.
4. `n8n retry --execution-id <id>` to re-run with the same input data against the fixed workflow.

**Safety:** retry executes real workflow logic with real data and can cause real side effects (messages, CRM writes, etc.). Only retry when the user explicitly asks. The retry API call waits synchronously for the workflow to finish; the CLI allows up to 300 seconds. If the client still times out, the server-side execution may continue. Check `n8n executions --workflow-id <wf-id>` for a newly created run before submitting another retry.

## Playwright (npm scripts)

```bash
npm run pw:install:wsl
```

```bash
npm run pw:install:windows
```

```bash
npm run pw:test:diff
```

```bash
npm run pw:test:diff:real
```

```bash
npm run pw:test:diff:real:api
```

Real-server test with env overrides (Unix-style):

```bash
DIFF_REAL_INSTANCE=primary DIFF_REAL_WORKFLOW_ID=<id> DIFF_REAL_PORT=8765 npm run pw:test:diff:real
```

WSL browser deps (if prompted):

```bash
sudo npx playwright install-deps chromium
```

## Stash / Pop (local-only)

Temporarily move local workflow exports out of `workflows/` into an ignored `.stash/` tree (for example to test a simulated fresh pull), then restore them byte-for-byte.

```bash
# macOS / POSIX
n8n stash --workflow-id <WORKFLOW_ID>                # stash one export (workflow.json + metadata.json)
n8n stash --all                                      # stash every export for the instance
n8n stash --workflow-id <id> --message "wip test"    # note stored in the manifest
n8n stash --workflow-id <id> --dry-run               # preview; zero writes (incl. .gitignore)
n8n stash list                                       # entries, newest first
n8n stash show                                       # details of newest complete entry
n8n stash show 'stash@{0}'                           # quote the selector
n8n pop                                              # restore newest complete entry
n8n pop 'stash@{1}'                                  # restore an older entry by index
n8n pop <entry-id> --dry-run                         # preview a restore
n8n stash drop 'stash@{0}'                           # discard one entry (explicit selector required)
```

```powershell
# Windows
.\n8n stash --workflow-id <WORKFLOW_ID>
.\n8n stash --all
.\n8n stash --workflow-id <id> --message "wip test"
.\n8n stash --workflow-id <id> --dry-run
.\n8n stash list
.\n8n stash show
.\n8n stash show 'stash@{0}'
.\n8n pop
.\n8n pop 'stash@{1}'
.\n8n pop <entry-id> --dry-run
.\n8n stash drop 'stash@{0}'
```

Behavior notes:

- Local-only: no network, no credentials, no dotenv, and `.n8n_sync/state.json` is never read or written. Restore state later with a normal `n8n backup`/`pull`, never from the stash.
- Stash moves only `workflow.json` and (if present) `metadata.json` from `workflows/<instance>/<dir>/`; unrelated files in the directory stay put. Unregistered local workflows can be stashed by ID.
- Moves are atomic no-replace (exclusive hard link, never an overwriting rename): a racing writer's bytes are never overwritten or deleted. Filesystems without hard links fail safely instead of falling back.
- Pop refuses to overwrite: if a destination file differs from the stashed copy (e.g. a pull landed while stashed), pop exits nonzero, changes nothing, and keeps the entry. After a manual merge, remove the conflict (or make the file identical) and pop again, or drop the entry with `n8n stash drop`.
- Interrupted stash/pop runs keep every byte in `.stash/<entry-id>/` (including quarantine captures recorded in the manifest) with recovery guidance (`n8n pop <entry-id>` / `n8n stash show <entry-id>`); `n8n stash list` marks them `INCOMPLETE`. Pop refuses to run on an INCOMPLETE entry; finish recovery by hand or `drop` it. Cleanup after a successful pop removes only checksum-verified, manifest-recorded names — unknown files inside the entry block the pop; one that appears during cleanup keeps the entry (manifest re-persisted, unique bytes kept) and the pop exits nonzero with no false "entry removed". Locks are never stolen automatically, even old ones — a stuck lock fails with the holder's details and instructions.
- Do not run `stash`/`pop` concurrently with `backup`/`pull`/`push`/`sync` — those writers are not lock-coordinated with stash.

## Windows Task Scheduler

Register the 8-hour scheduled backup task from Windows PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File <UtilityRoot>\scripts\scheduler\2026_03_27_register_scheduled_sync_task.ps1
```

Machine-specific defaults come from `scripts/scheduler/2026_03_27_scheduled_sync.config.psd1`.

## Credentials copy

```powershell
.\n8n creds --source secondary --target primary --dry-run
.\n8n creds --source secondary --target primary --output-report-path cred_copy_report.json
.\n8n creds --source tertiary --target primary --output-report-path cred_copy_tertiary_report.json
```

## Execution logs

```powershell
.\n8n executions --workflow-id <id>                          # last 10 executions (text table)
.\n8n executions --workflow-id <id> --limit 20                # more results
.\n8n executions --workflow-id <id> --status error            # filter to errors only
.\n8n executions --workflow-id <id> --format json             # raw JSON output
.\n8n executions --execution-id <execId>                      # single execution detail
.\n8n executions --execution-id <execId> --include-data       # include per-node diagnostic summaries
```

## Activate / Deactivate

```powershell
.\n8n activate --workflow-id <id>        # activate a workflow on the n8n instance
.\n8n deactivate --workflow-id <id>      # deactivate a workflow on the n8n instance
```

These replace the old `curl` one-liners for activate/deactivate. The API key is read from `--dotenv` (default: `./secrets/.env.n8n`).

## Retry / Stop execution

```powershell
.\n8n retry --execution-id <id>                 # retry with latest saved workflow (loadWorkflow=true, default)
.\n8n retry --execution-id <id> --dry-run       # preview the POST URL + payload without calling the API
.\n8n retry --execution-id <id> --no-load-workflow  # retry with the workflow version captured at execution time
.\n8n stop  --execution-id <id>                 # stop a running execution
```

`retry` replays the ORIGINAL trigger data from the failed execution. With `loadWorkflow=true` (the default), it runs against the CURRENTLY SAVED workflow on the server, not the version captured when the execution first ran. This is the "report error, fix workflow, push, re-run" closed loop:

1. Inspect the failed run: `.\n8n executions --execution-id <id> --include-data`
2. Fix the workflow JSON locally, then run the validation gates (`prepare`, `diff`, `review`).
3. Get explicit user approval, then `.\n8n push --workflow-id <wf-id>` so the fix is live on the server.
4. `.\n8n retry --execution-id <id>` to re-run with the same input data against the fixed workflow.

**Safety:** retry executes real workflow logic with real data and can cause real side effects (messages, CRM writes, etc.). Only retry when the user explicitly asks. The retry API call waits synchronously for the workflow to finish; the CLI allows up to 300 seconds. If the client still times out, the server-side execution may continue. Check `n8n executions --workflow-id <wf-id>` for a newly created run before submitting another retry.

## Folders / Unfiled / Move

```powershell
.\n8n folders                                    # list all folders (ID, name, parentFolderId)
.\n8n folders --format json                      # raw JSON (includes the endpoint that worked)
.\n8n unfiled                                    # list workflows whose folderId is null/empty
.\n8n unfiled --format json                      # raw JSON output
.\n8n move --workflow-id <id> --folder <nameOrId> --dry-run   # preview the planned move
.\n8n move --workflow-id <id> --folder <nameOrId>            # move the workflow into the folder
```

`folders` tries `GET /api/v1/folders` first, then falls back to the internal `GET /rest/folders`; the first endpoint that returns a list wins (the working endpoint is printed / included in `--format json`).

`move` resolves `--folder` by exact folder ID, then case-insensitive exact name, then case-insensitive partial name; an ambiguous partial name errors with the candidate folders. To move, it GETs the workflow, sets `folderId`, and PUTs the full payload back via the public API; if the public PUT rejects `folderId`, it falls back to `PATCH /rest/workflows/{id}` then `POST /rest/workflows/{id}/move`. `--dry-run` prints the source folder (or `unfiled`) and target folder without calling the API.

**Note:** folders are a projects-gated feature. On instances where the folders/projects feature is disabled, `n8n folders` errors (both endpoints 404) and `n8n unfiled` lists every workflow (the public workflows API omits `folderId` when folders are unavailable).

## Diagram

macOS / Linux / WSL:

```bash
./n8n diagram --workflow-id <id>                          # one workflow (MMD + SVG)
./n8n diagram --local-path workflows/primary/<slug>/workflow.json
./n8n diagram --all                                       # all workflows
./n8n diagram --all --no-svg                              # MMD only (fast batch)
./n8n diagram --workflow-id <id> --use-llm                # deterministic + GPT further compression
./n8n diagram --workflow-id <id> --no-svg --output-dir <path>  # custom output location
```

Windows PowerShell:

```powershell
.\n8n diagram --workflow-id <id>                          # one workflow (MMD + SVG)
.\n8n diagram --local-path workflows/primary/<slug>/workflow.json
.\n8n diagram --all                                       # all workflows
.\n8n diagram --all --no-svg                              # MMD only (fast batch)
.\n8n diagram --workflow-id <id> --use-llm                # deterministic + GPT further compression
.\n8n diagram --workflow-id <id> --no-svg --output-dir <path>  # custom output location
```

Generates a simplified Mermaid flowchart (`.mmd`) and rendered SVG (`.svg`) in
`workflow_context/<instance>/<slug>/`. The deterministic mode aggressively
collapses the workflow: only triggers, AI agents, integrations, and responses
stay as individual nodes; everything else (IF, Switch, filter, set, code,
merge, loop) is bypassed with branch labels (Yes/No, Rule N/Fallback)
preserved on edges. AI agent sub-components (model, memory, tools) are shown
inside agent subgraphs with dashed connections. Triggers, error nodes, and
terminal outputs are grouped into functional subgraphs.

`--use-llm` sends the deterministic result to `gpt-5.6-luna` (high effort)
via `OPENAI_API_KEY` for further compression to ~20 nodes with improved
functional grouping and plain-English labels. Falls back to the deterministic
version if the API call fails.

macOS / Linux / WSL:

```bash
./n8n diagram --all --no-svg       # generate MMD for all workflows
./n8n diagram --all                # generate MMD + SVG for all
```

Windows PowerShell:

```powershell
.\n8n diagram --all --no-svg       # generate MMD for all 91 workflows in ~10s
.\n8n diagram --all                # generate MMD + SVG for all (takes a few minutes)
```
