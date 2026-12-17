# n8n Extract Sync — reference

Behavior notes, configuration, and edge cases. **Commands:** [CHEATSHEET.md](CHEATSHEET.md).

## Configuration and environment

Copy `secrets/.env.n8n.example` to `secrets/.env.n8n` and add API keys. Use Python 3.10+.

The scripts read configuration from `secrets/.env.n8n` (dotenv file) and/or environment variables. **Environment variables take precedence** over the dotenv file.

### Required variables per instance

Only the instances you want to sync need to be configured. An instance is enabled when both its base URL and API key are present.

| Instance | Base URL Variable | API Key Variable |
|----------|------------------|------------------|
| `primary` | `N8N_PRIMARY_BASE_URL` | `N8N_PRIMARY_API_KEY` |
| `secondary` | `N8N_SECONDARY_BASE_URL` | `N8N_SECONDARY_API_KEY` |
| `tertiary` | `N8N_TERTIARY_BASE_URL` | `N8N_TERTIARY_API_KEY` |

### Example `.env.n8n` file

```
N8N_PRIMARY_BASE_URL=https://your-primary.example.com
N8N_PRIMARY_API_KEY=your_api_key_here
N8N_SECONDARY_BASE_URL=https://your-secondary.app.n8n.cloud
N8N_SECONDARY_API_KEY=your_api_key_here
N8N_TERTIARY_BASE_URL=https://your-tertiary.app.n8n.cloud
N8N_TERTIARY_API_KEY=your_api_key_here
```

### Removing an instance from backup

To stop backing up `secondary` or `tertiary`, remove (or comment out) both of that instance's URL and API key variables in `secrets/.env.n8n`. Also remove any matching `N8N_*` environment variables set in Windows or the scheduled task environment, because environment variables override the dotenv file.

Disabling an instance does **not** delete its existing `workflows/<instance>/` backup or its sync state. Do not delete the local workflow folder merely to disable an endpoint. Local workflow deletion only occurs when an enabled, reachable n8n instance reports that a previously tracked workflow was deleted or archived.

With `--mode backup --instance all`, unreachable configured instances are reported as a partial failure (exit code 3), but reachable instances are still backed up and their sync state is saved. The scheduled runner commits and pushes those successful backups before reporting the partial failure.

### PowerShell (inline env)

```powershell
$env:N8N_PRIMARY_BASE_URL = "https://your-primary.example.com"
$env:N8N_PRIMARY_API_KEY = "your_api_key_here"
```

### Windows console encoding

The sync CLI now falls back to ASCII status symbols automatically when Python stdout cannot encode Unicode, which avoids `UnicodeEncodeError` in legacy Windows PowerShell/code page setups.

If you still want UTF-8 symbols on Windows, use one of these before running the scripts:

```powershell
$env:PYTHONUTF8 = "1"
```

```powershell
$env:PYTHONIOENCODING = "utf-8"
```

To force plain ASCII output even on UTF-8 terminals:

```powershell
$env:N8N_SYNC_ASCII = "1"
```

### Dotenv path (`--dotenv`)

Pass `--dotenv` with the path to your `.env.n8n` file (absolute or relative to your project root). For example `--dotenv secrets/.env.n8n`. You can also skip the dotenv file and set environment variables directly.

## Credential migration

Copy credential placeholders from secondary/tertiary instances to the primary instance so workflows can reference them after migration. **Actual credential values** must be filled in manually.

- Only placeholders are created (name + type matching). OAuth credentials need re-authorization in the UI.
- Credentials already on the target (same name + type) are skipped.
- Some credential types (e.g. custom community credentials) may require manual creation if schema is unavailable.

## Execution logs

Query execution logs from the n8n REST API via the CLI. Requires either `--workflow-id` or `--execution-id`.

| Flag | Default | Description |
|------|---------|-------------|
| `--workflow-id <id>` | — | Filter executions by workflow ID |
| `--execution-id <id>` | — | Fetch a single execution by ID |
| `--status <status>` | all | Filter by status: `error`, `success`, `waiting` |
| `--limit <N>` | 10 | Max executions to return |
| `--include-data` | off | Include per-node outcomes (only with `--execution-id`) |
| `--format <fmt>` | text | Output format: `text` (condensed table) or `json` (allowlisted diagnostic summary) |
| `--export-raw <path>` | off | Write full execution data to a new local file from an interactive terminal. Requires `--execution-id`. |

The text table shows execution ID, status, workflow ID, start time, and duration. Single-execution diagnostics are always JSON and omit the response's workflow ID. With `--include-data`, each node outcome includes the one-based node index from the execution's workflow snapshot (when available), a run group, attempt number, status, and elapsed milliseconds. Payloads, headers, node names, URLs, and error text are omitted. Shared n8n, Supabase, and OpenAI HTTP errors report only the status or failure category.

For human inspection, use `--export-raw` in a terminal with unredirected input and output. Choose a new file inside a private local directory outside source control and synced folders. The CLI requests owner-only permissions on POSIX. On Windows the file inherits the directory ACL. The export can contain live credentials and private data. Automations that used raw JSON on stdout must switch to the diagnostic schema or process the data privately.

## Run an inactive draft

The `run-draft` command previews or starts a partial manual execution via the public run endpoint documented by the target instance. The endpoint requires the `workflow:execute` API key and project scopes. It is documented on the primary instance running n8n 3.5.6.

```powershell
n8n run-draft --workflow-id <id> --trigger-node "Test Webhook" --destination-node "Verify fixture" --fixture ./fixture.json
n8n run-draft --workflow-id <id> --trigger-node "Test Webhook" --destination-node "Verify fixture" --fixture ./fixture.json --expect-version <reviewed-version-uuid> --idempotency-key <new-uuid> --execute
n8n run-draft --workflow-id <id> --trigger-node "Manual Trigger" --destination-node "Verify result" --expect-version <reviewed-version-uuid> --idempotency-key <new-uuid> --execute
```

Omit `--fixture` for a Manual Trigger. Its simulated output contains one empty item. For a POST Webhook, provide a UTF-8 JSON object of at most 16 KiB as the fixture. The simulated Webhook output has that body and empty headers, route parameters, and query parameters. The run exercises the downstream nodes through the named destination, inclusive. Use synthetic values and review the saved graph and intended side effects before executing. The server does not register a webhook listener or exercise the Webhook node's authentication with this method.

The preview validates the current inactive, unpublished, unarchived draft and returns its version. Execution checks that version again before dispatch. The server loads the latest saved version on dispatch and does not accept a version precondition, so coordinate with other editors before running. Use a trigger with no incoming main connections and a reachable Code, Edit Fields, No Operation or Respond to Webhook destination. These restrictions preserve a partial run. Drafts with saved pin data are refused because they may skip downstream nodes.

The POST returns an execution ID upon dispatch. Use `n8n executions --execution-id <id>` to check status. Per-node results are available only when n8n retains them. If a submission response is lost, use the same idempotency key and identical inputs to retry the same logical run.

## Activate / Deactivate

Activate or deactivate a workflow on the n8n instance. Requires `--workflow-id`.

These replace the old `curl.exe` one-liners. The API key is read from the same `.env.n8n` file as the rest of the CLI.

| Flag | Default | Description |
|------|---------|-------------|
| `--workflow-id <id>` | — | Workflow ID to activate or deactivate |

The command prints the workflow name, ID, and resulting active status.

## Diff review before push (localhost)

The diff UI loads **before** from the live remote and local `workflow.json` as **after**. Review in side-by-side `n8n-demo` diff mode, then use **Approve & Push** to run the push command (see cheatsheet).

- **Remote-drift guard:** approval is blocked if the remote workflow changed after the diff loaded; reload and review again.
- You can target by `--workflow-id` or `--local-path` to a tracked workflow file (see cheatsheet).

## Playwright (WSL + PowerShell)

- In WSL, browser launch may require Linux system packages; use `sudo npx playwright install-deps chromium` if prompted.
- Optional env overrides for the real-server test: `DIFF_REAL_INSTANCE`, `DIFF_REAL_WORKFLOW_ID`, `DIFF_REAL_PORT` (see cheatsheet).

## Remote-deletion pruning

When a workflow is deleted on the n8n instance, or marked archived by the n8n API (`archived`, `isArchived`, or `archivedAt`), the sync tool treats it as absent from the local mirror and can clean up the local copy:

- **backup** and **sync-two-way:** workflows in local state but missing on the remote are detected. In a real run the local workflow directory and state record are **hard-deleted**; with `--dry-run` the planned deletion is shown (tagged `DELETE`) without mutating files or state.
- **status:** reports stale/deleted-remote records (tagged `STALE`) but never mutates files or state.
- With **`--workflow-id`**, only that workflow is considered for pruning; unrelated workflows are not affected.

## Workflow ID casing

n8n workflow IDs are mixed-case strings (e.g. `AqMMz1UVLUKiblon`), but **local folder names are always lowercased** by `slugify()`. For example, folder `zoho_crm_agent_aqmmz1uvlukiblon` stores workflow ID `AqMMz1UVLUKiblon`. The canonical (original-case) ID is preserved in `state.json` and `metadata.json`.

All CLI lookups (`--workflow-id`) are **case-insensitive** (`aqmmz1uvlukiblon` and `AqMMz1UVLUKiblon` resolve to the same record).

## Codex skills

- **Workflow review skill:** keep the private skill files in `C:\Users\harsh\Documents\n8n_workflows_2026_01_25\skills\n8n-workflow-review\` rather than vendoring them in this repo. Use that external folder for workflow Q&A, comparisons, or improvement suggestions.

## Folders / Unfiled / Move

Folder-management commands backed by `scripts/n8n_folders.py`. The API key is read from the same `.env.n8n` file as the rest of the CLI.

### `folders`

Lists every folder in the instance project. Tries `GET /api/v1/folders` first; if that 404s or errors, falls back to the internal `GET /rest/folders`. The first endpoint that returns a list wins, and the working endpoint is printed (and included in `--format json` as `endpoint`).

| Flag | Default | Description |
|------|---------|-------------|
| `--format <fmt>` | text | `text` (table: ID, Name, ParentFolderId) or `json` (raw payload + endpoint) |

### `unfiled`

Lists workflows whose `folderId` is null/empty, using `list_workflows` from `n8n_common`.

| Flag | Default | Description |
|------|---------|-------------|
| `--format <fmt>` | text | `text` (table: ID, Name) or `json` (raw workflow summaries) |

### `move`

Moves a workflow into a folder. `--folder` resolves by exact folder ID, then case-insensitive exact name, then case-insensitive partial name; an ambiguous partial match errors with the candidate folders (pass the folder ID to disambiguate).

To move, the command GETs the workflow, sets `folderId`, and PUTs the full payload (`name`, `nodes`, `connections`, `settings`, `staticData`, `folderId`) back via the public `PUT /api/v1/workflows/{id}`. If the public PUT rejects `folderId`, it falls back to `PATCH /rest/workflows/{id}` with `{"folderId": "<id>"}`, then `POST /rest/workflows/{id}/move` with the same body. The method that succeeded is printed.

| Flag | Default | Description |
|------|---------|-------------|
| `--workflow-id <id>` | — | Workflow ID to move (required) |
| `--folder <nameOrId>` | — | Target folder ID or name (required) |
| `--dry-run` | off | Print the planned move (source folder / target folder) without calling the API |

### Folders feature availability

Folders are part of n8n projects, which is a license-gated feature. On instances where the feature is disabled (e.g. a community/development build without a projects license):

- `n8n folders` errors because neither `/api/v1/folders` nor `/rest/folders` is registered (both return 404).
- `n8n unfiled` lists every workflow, because the public `/api/v1/workflows` response omits `folderId` entirely when folders are unavailable.
- `n8n move` cannot run because there are no folders to resolve `--folder` against.

The commands still work on instances where the folders feature is enabled.

## Stash / Pop

`scripts/n8n_stash.py` (dispatched as `n8n stash ...` / `n8n pop ...`) temporarily moves local workflow export files out of `workflows/<instance>/<dir>/` into an ignored `.stash/<entry-id>/` tree and restores them later. It is strictly local: no network, no dotenv, no credentials, no telemetry, and `.n8n_sync/state.json` is never read or written.

### Storage layout

```
.stash/<entry-id>/manifest.json                 versioned transaction manifest
.stash/<entry-id>/workflows/<instance>/<dir>/…  stashed files, mirroring the
                                                original relative paths
```

`<entry-id>` is an immutable UTC stamp with a random suffix (e.g. `20261112T103000.123456Z-ab12cd34`), so entries sort chronologically. The manifest records identity, time, message, instance, per-file original relative path, size, SHA-256, and the transaction state (`committing` → `committed`, `restoring` → removed on success; `incomplete-rollback` / `incomplete-restore` after interruptions). No secrets and no sync state are stored.

### Safety rules

- **Explicit scope only.** Bare `n8n stash` fails; use `--workflow-id <id>` (one export) or `--all` (every export under `workflows/<instance>/`). Selection matches local export files only, so unregistered workflows work. `--dry-run` performs zero writes, including the `.gitignore` update.
- **Export files only.** `workflow.json` plus optional `metadata.json` move; anything else in the directory stays. Absolute paths, `..`, drive letters, symlink/junction/reparse traversal (including on `.stash/`, entry directories, manifests, payload ancestors, and destinations — links are rejected no matter where they resolve), and case-colliding entries are rejected before any reads or mutations.
- **Atomic manifest before moves.** The manifest is written atomically before any file moves, and progress is persisted per file. Before each move the source is atomically captured (renamed) into an operation-owned quarantine path inside the entry (`.captured/…`, recorded as `capture_path` in the manifest) and checksum-verified there; the publish to the mirrored stash path is exclusive no-replace, and the quarantine name is unlinked only after verification. The mutable current source pathname is never unlinked, so a racing writer's replacement at the source path always survives. If a capture grabs a racing writer's file instead of the payload, it is restored to the vacant source path (or retained in quarantine when that path was re-occupied) and the stash fails closed. Failures roll back by reconciling the ACTUAL filesystem state (not recorded states); the entry directory is cleaned up only when every original path is verified restored and no unique payload bytes remain — otherwise the entry is retained as `incomplete-rollback` with exact recovery paths (including quarantine captures).
- **No-overwrite moves.** Destinations are created exclusively: hard link where supported (fails if the destination exists on any platform), or an exclusive-create (`O_CREAT|O_EXCL`) + checksum-verified copy fallback where they are not. A racing writer's bytes at a destination are never overwritten; a replaced source is never deleted. Quarantine/payload names inside the entry are only removed after their bytes verify against the manifest.
- **Pop never overwrites and never discards.** The whole entry is preflighted — manifest validity, a scan for unknown (unmanifested) paths, payload checksums, non-regular payload detection, and a reconciliation of BOTH locations for every file — before any mutation. A payload path that exists but is not a regular file (e.g. a directory) refuses the whole restore instead of being treated as missing, because it may hold unique bytes. Missing destinations are restored by the no-replace move; byte-identical destinations count as already-restored; a stashed copy that already moved (stale progress manifest) counts as restored only after the destination validates against the manifest hash; any different content or non-regular destination aborts with a nonzero exit and leaves both sides untouched. There is no three-way merge and no `--force`.
- **Verified cleanup.** After a fully verified restore, cleanup removes ONLY manifest-recorded names that still verify against the manifest (payload leftovers, quarantine captures, manifest last) and rmdir's ONLY empty directories. Atomic-write temp names (`manifest.json.tmp-*`) prove nothing: only the exact temp file of a live atomic write belongs to that write (which renames or unlinks it itself), so any temp file found later is unknown. Unknown paths refuse the restore in preflight; an unknown path that appears during cleanup keeps the entry alive — the in-memory manifest is re-persisted so the entry stays recoverable, unique bytes are never discarded, the run exits nonzero, and "entry removed" is printed only after the entry directory's removal is actually verified. `stash drop` is different: it is an explicit user-authorized discard of the whole entry (extras included), but it verifies payloads first and refuses to traverse or remove through any symlink/junction.
- **Verified removal.** A stash entry is deleted only after every restored file matches its recorded SHA-256, and `stash drop` verifies payload checksums before removing anything.
- **Interrupted restores resume safely.** Re-running `n8n pop <entry-id>` on an `incomplete-restore` entry re-verifies everything; already-restored files (including moves that completed before the manifest was persisted) are detected by content and the remainder is moved. Entries in `committing`/`incomplete-rollback` are refused until manually reviewed.
- **Exclusive lock.** Mutations take `.stash/.lock` (bounded wait). Locks are never stolen automatically, no matter how old: a contending run fails closed with the holder's details and recovery guidance (remove the lock file only when certain nothing is running). Release only removes the exact lock file the run created, never a replacement written by someone else. `list`/`show` never lock. Other writers (`backup`, `pull`, `push`, `sync`, `folders`) are NOT lock-coordinated with stash — stop them before stashing.
- **Gitignore handling.** Before the first real stash, `/.stash/` is appended once to the consuming workspace `.gitignore` (and the utility repo's if different), preserving existing bytes and newlines. A symlinked or non-regular `.gitignore` is rejected. The utility gitignore path can be redirected with the `N8N_STASH_UTILITY_GITIGNORE` environment variable (used by the test suite for isolation).

Restoration does not restore old sync state: after popping, run `n8n backup`/`pull` to re-establish the baseline, exactly as after any manual edit.

## Decisions and open questions

_Add reverse-chronological notes here as needed (lightweight decisions, no ceremony)._

- **2026-08-15 — Folder endpoints on the primary instance:** The primary self-hosted instance (n8n 2.33.7, development build) does not expose a folders endpoint. `GET /api/v1/folders` and `GET /rest/folders` both return 404, and `/api/v1/workflows` summaries omit `folderId`. Folders/projects are a license-gated feature on this instance, so the real-move smoke test could not be performed. The `folders`/`unfiled`/`move` commands are unit-tested with mocked HTTP and wired into the CLI; they will work on any instance where the folders feature is enabled.
