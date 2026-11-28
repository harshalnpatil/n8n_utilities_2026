#!/usr/bin/env python3
"""Lightweight REST wrapper for n8n execution logs, activate, deactivate, retry, and stop.

Uses n8n_common helpers (load_config, get_instances, http_json_request, join_url)
so it reads the API key from the same .env.n8n file as the rest of the CLI.

Modes:
  executions   Query execution logs for a workflow or a single execution
  activate     Activate a workflow on the n8n instance
  deactivate   Deactivate a workflow on the n8n instance
  retry        Retry a failed execution (optionally with the latest saved workflow)
  stop         Stop a running execution
"""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from n8n_common import (
    InstanceConfig,
    RequestError,
    SyncError,
    get_instances,
    http_json_request,
    join_url,
    load_config,
    resolve_workspace_root,
)


# ── execution helpers ────────────────────────────────────────────────────

def list_executions(
    instance: InstanceConfig,
    *,
    workflow_id: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 10,
) -> List[Dict[str, Any]]:
    query: Dict[str, Any] = {"limit": limit}
    if workflow_id:
        query["workflowId"] = workflow_id
    if status:
        query["status"] = status
    url = join_url(instance.base_url, "/api/v1/executions", query=query)
    response = http_json_request("GET", url, instance.api_key)
    items = response.get("data") if isinstance(response, dict) else response
    if not isinstance(items, list):
        raise InvalidResponse
    return items


def get_execution(
    instance: InstanceConfig,
    execution_id: str,
    *,
    include_data: bool = False,
) -> Dict[str, Any]:
    query: Dict[str, Any] = {}
    if include_data:
        query["includeData"] = "true"
    url = join_url(instance.base_url, f"/api/v1/executions/{execution_id}", query=query or None)
    return http_json_request("GET", url, instance.api_key)


# ── activate / deactivate helpers ────────────────────────────────────────

def activate_workflow(instance: InstanceConfig, workflow_id: str) -> Dict[str, Any]:
    url = join_url(instance.base_url, f"/api/v1/workflows/{workflow_id}/activate")
    return http_json_request("POST", url, instance.api_key)


def deactivate_workflow(instance: InstanceConfig, workflow_id: str) -> Dict[str, Any]:
    url = join_url(instance.base_url, f"/api/v1/workflows/{workflow_id}/deactivate")
    return http_json_request("POST", url, instance.api_key)


# ── retry / stop helpers ──────────────────────────────────────────────────

def retry_execution(
    instance: InstanceConfig,
    execution_id: str,
    *,
    load_workflow: bool = True,
) -> Dict[str, Any]:
    """Retry an execution, optionally with the latest saved workflow version.

    load_workflow=True (default) replays the original trigger data against the
    CURRENTLY SAVED workflow, which is what the fix-and-rerun loop needs.
    """
    url = join_url(instance.base_url, f"/api/v1/executions/{execution_id}/retry")
    return http_json_request(
        "POST",
        url,
        instance.api_key,
        payload={"loadWorkflow": load_workflow},
        timeout=300,
    )


def stop_execution(instance: InstanceConfig, execution_id: str) -> Dict[str, Any]:
    url = join_url(instance.base_url, f"/api/v1/executions/{execution_id}/stop")
    return http_json_request("POST", url, instance.api_key)


# ── formatters ────────────────────────────────────────────────────────────

class InvalidResponse(ValueError):
    """The execution API returned an unexpected shape."""


_EXECUTION_STATUSES = {"canceled", "crashed", "error", "new", "running", "success", "unknown", "waiting"}
_NODE_STATUSES = {"canceled", "crashed", "error", "running", "success", "waiting"}


def _execution_id(value: Any) -> Optional[str]:
    if type(value) is int and 0 <= value < 10**20:
        return str(value)
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,20}", value):
        return value
    return None


def _workflow_id(value: Any) -> Optional[str]:
    if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,40}", value):
        return value
    return None


def _timestamp(value: Any) -> Optional[str]:
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
        r"(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})", value
    ):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc).isoformat()
    except (ValueError, OverflowError):
        return None


def _status(value: Any, allowed: set[str]) -> str:
    return value if isinstance(value, str) and value in allowed else "unknown"


def _node_outcomes(execution: dict) -> list[dict]:
    data = execution.get("data")
    result = data.get("resultData") if isinstance(data, dict) else None
    runs_by_name = result.get("runData") if isinstance(result, dict) else None
    if not isinstance(runs_by_name, dict):
        return []
    workflow = execution.get("workflowData")
    nodes = workflow.get("nodes") if isinstance(workflow, dict) else None
    indices = {
        node["name"]: index
        for index, node in enumerate(nodes, 1)
        if isinstance(node, dict) and isinstance(node.get("name"), str)
    } if isinstance(nodes, list) else {}
    outcomes = []
    for run_group, (name, runs) in enumerate(runs_by_name.items(), 1):
        if not isinstance(runs, list):
            continue
        for attempt, run in enumerate(runs, 1):
            if not isinstance(run, dict):
                continue
            elapsed = run.get("executionTime")
            outcomes.append({
                "nodeIndex": indices.get(name),
                "runGroup": run_group,
                "attempt": attempt,
                "status": "error" if run.get("error") else _status(run.get("executionStatus"), _NODE_STATUSES),
                "durationMs": elapsed if type(elapsed) is int and 0 <= elapsed < 10**10 else None,
            })
    return outcomes


def summarize_execution(execution: Any, *, workflow_id: Optional[str] = None,
                        include_data: bool = False) -> dict:
    if not isinstance(execution, dict):
        raise InvalidResponse
    execution_id = _execution_id(execution.get("id"))
    if execution_id is None:
        raise InvalidResponse
    summary = {
        "id": execution_id,
        "status": _status(execution.get("status"), _EXECUTION_STATUSES),
        "finished": execution.get("finished") if type(execution.get("finished")) is bool else None,
        "startedAt": _timestamp(execution.get("startedAt") or execution.get("createdAt")),
        "stoppedAt": _timestamp(execution.get("stoppedAt")),
    }
    if workflow_id is not None:
        summary["workflowId"] = workflow_id
    if include_data:
        summary["nodeOutcomes"] = _node_outcomes(execution)
    return summary


def export_execution(execution: dict, path: Path) -> None:
    if os.name == "nt":
        import ctypes

        if path.drive.startswith("\\\\") or any(
            ":" in part or Path(part).is_reserved() for part in path.parts if part != path.anchor
        ):
            raise OSError
        parent = path.parent.resolve(strict=True)
        # GetDriveTypeW returns 4 for mapped drives and other remote volumes.
        if parent.drive.startswith("\\\\") or ctypes.windll.kernel32.GetDriveTypeW(parent.anchor) == 4:
            raise OSError
        path = parent / path.name
    # Exclusive creation prevents overwrites and refuses existing links on every platform.
    # On Windows the file inherits the selected directory's ACL.
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                   "w", encoding="utf-8") as output:
        if not stat.S_ISREG(os.fstat(output.fileno()).st_mode):
            raise OSError
        json.dump(execution, output, indent=2, ensure_ascii=True)
        output.write("\n")


def format_executions_table(executions: List[Dict[str, Any]]) -> str:
    if not executions:
        return "No executions found."
    rows = []
    for ex in executions:
        ex_id = str(ex.get("id") or "?")
        status = str(ex.get("status") or "?")
        workflow_id = ex.get("workflowId") or "?"
        started_raw = ex.get("startedAt") or ex.get("createdAt")
        started = str(started_raw) if started_raw else "?"
        stopped = ex.get("stoppedAt")
        duration = ""
        if started_raw and stopped:
            try:
                s = datetime.fromisoformat(started_raw)
                e = datetime.fromisoformat(stopped)
                delta = e - s
                duration = f"{delta.total_seconds():.1f}s"
            except Exception:
                duration = "?"
        rows.append(f"  {ex_id:<12} {status:<10} {workflow_id:<40} {started:<26} {duration}")
    header = f"  {'ID':<12} {'Status':<10} {'Workflow ID':<40} {'Started':<26} {'Duration'}"
    return header + "\n  " + "-" * len(header) + "\n" + "\n".join(rows)


# ── CLI entry points ─────────────────────────────────────────────────────

def cmd_executions(args: argparse.Namespace) -> None:
    config = load_config(resolve_workspace_root(None, Path(__file__).parent.parent), args.dotenv)
    instances = get_instances(config)
    inst = instances.get(args.instance)
    if not inst:
        raise SyncError(f"Instance '{args.instance}' not found. Available: {', '.join(instances)}")

    if args.execution_id:
        result = get_execution(inst, args.execution_id, include_data=args.include_data or bool(args.export_raw))
        summary = summarize_execution(result, include_data=args.include_data)
        if summary["id"] != args.execution_id:
            raise InvalidResponse
        if args.export_raw:
            export_execution(result, args.export_raw)
            print("Raw execution written to the requested local file.")
        else:
            print(json.dumps(summary, indent=2))
        return
    results = list_executions(inst, workflow_id=args.workflow_id, status=args.status, limit=args.limit)
    summaries = [summarize_execution(item, workflow_id=args.workflow_id) for item in results]
    if args.format == "json":
        print(json.dumps(summaries, indent=2))
    else:
        print(format_executions_table(summaries))


def cmd_activate(args: argparse.Namespace) -> None:
    config = load_config(resolve_workspace_root(None, Path(__file__).parent.parent), args.dotenv)
    instances = get_instances(config)
    inst = instances.get(args.instance)
    if not inst:
        raise SyncError(f"Instance '{args.instance}' not found. Available: {', '.join(instances)}")
    if not args.workflow_id:
        raise SyncError("--workflow-id is required.")
    result = activate_workflow(inst, args.workflow_id)
    if not isinstance(result, dict) or type(result.get("active")) is not bool:
        raise InvalidResponse
    status = "ACTIVE" if result["active"] else "INACTIVE"
    print(f"Workflow {args.workflow_id} is now {status}")


def cmd_deactivate(args: argparse.Namespace) -> None:
    config = load_config(resolve_workspace_root(None, Path(__file__).parent.parent), args.dotenv)
    instances = get_instances(config)
    inst = instances.get(args.instance)
    if not inst:
        raise SyncError(f"Instance '{args.instance}' not found. Available: {', '.join(instances)}")
    if not args.workflow_id:
        raise SyncError("--workflow-id is required.")
    result = deactivate_workflow(inst, args.workflow_id)
    if not isinstance(result, dict) or type(result.get("active")) is not bool:
        raise InvalidResponse
    status = "ACTIVE" if result["active"] else "INACTIVE"
    print(f"Workflow {args.workflow_id} is now {status}")


def cmd_retry(args: argparse.Namespace) -> None:
    config = load_config(resolve_workspace_root(None, Path(__file__).parent.parent), args.dotenv)
    instances = get_instances(config)
    inst = instances.get(args.instance)
    if not inst:
        raise SyncError(f"Instance '{args.instance}' not found. Available: {', '.join(instances)}")
    if not args.execution_id:
        raise SyncError("--execution-id is required.")

    load_wf = args.load_workflow
    payload = {"loadWorkflow": load_wf}

    if args.dry_run:
        print(f"[dry-run] Retry execution {args.execution_id}")
        print(f"[dry-run] payload: {json.dumps(payload)}")
        print(f"[dry-run] loadWorkflow={load_wf} (latest saved workflow)" if load_wf
              else f"[dry-run] loadWorkflow={load_wf} (execution-time workflow)")
        return

    result = retry_execution(inst, args.execution_id, load_workflow=load_wf)
    summary = summarize_execution(result)
    new_id = summary["id"]
    status = summary["status"]
    finished = summary["finished"]
    mode = "latest saved workflow" if load_wf else "execution-time workflow"
    print(f"Retried execution {args.execution_id} -> new execution {new_id}  "
          f"status={status}  finished={finished}  loadWorkflow={load_wf} ({mode})")


def cmd_stop(args: argparse.Namespace) -> None:
    config = load_config(resolve_workspace_root(None, Path(__file__).parent.parent), args.dotenv)
    instances = get_instances(config)
    inst = instances.get(args.instance)
    if not inst:
        raise SyncError(f"Instance '{args.instance}' not found. Available: {', '.join(instances)}")
    if not args.execution_id:
        raise SyncError("--execution-id is required.")

    result = stop_execution(inst, args.execution_id)
    if not isinstance(result, dict):
        raise InvalidResponse
    status = _status(result.get("status"), _EXECUTION_STATUSES)
    print(f"Stopped execution {args.execution_id}  status={status}")


# ── arg parser ────────────────────────────────────────────────────────────

class SafeArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.exit(2, "ERROR: invalid arguments; see --help.\n")


def build_parser() -> argparse.ArgumentParser:
    parser = SafeArgumentParser(description="n8n executions / activate / deactivate / retry / stop",
                                allow_abbrev=False)
    parser.add_argument("--mode", required=True,
                        choices=["executions", "activate", "deactivate", "retry", "stop"])
    parser.add_argument("--instance", default="primary", help="Instance alias (default: primary)")
    parser.add_argument("--dotenv", default="./secrets/.env.n8n", help="Path to .env.n8n file")

    # executions flags
    parser.add_argument("--workflow-id", help="Workflow ID to filter executions by")
    parser.add_argument("--execution-id", help="Single execution ID to fetch / retry / stop")
    parser.add_argument("--status", choices=["error", "success", "waiting"], help="Filter by status")
    parser.add_argument("--limit", type=int, default=10, help="Max executions to return (default: 10)")
    parser.add_argument("--include-data", action="store_true", help="Include safe per-node outcomes (for --execution-id)")
    parser.add_argument("--format", choices=["text", "json"], default="text", help="Output format (default: text)")
    parser.add_argument("--export-raw", metavar="PATH", type=Path,
                        help="Human use only: write sensitive full data to a new private local file")

    # retry flags
    parser.add_argument("--dry-run", action="store_true", help="(retry) Print the request without calling the API")
    parser.add_argument("--load-workflow", dest="load_workflow", action="store_true", default=True,
                        help="(retry) Use the latest saved workflow version (default: True)")
    parser.add_argument("--no-load-workflow", dest="load_workflow", action="store_false",
                        help="(retry) Use the workflow version captured at execution time")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    if args.execution_id and not _execution_id(args.execution_id):
        parser.error("invalid execution ID")
    if args.workflow_id and not _workflow_id(args.workflow_id):
        parser.error("invalid workflow ID")
    if args.mode == "executions" and not (args.execution_id or args.workflow_id):
        parser.error("a selector is required")
    if args.include_data and (args.mode != "executions" or not args.execution_id):
        parser.error("--include-data requires a single execution")
    if args.export_raw:
        if args.mode != "executions" or not args.execution_id or args.include_data:
            parser.error("--export-raw requires a single execution")
        if not (sys.stdin.isatty() and sys.stdout.isatty() and sys.stderr.isatty()):
            parser.exit(2, "ERROR: raw export requires an interactive terminal.\n")
    if args.mode in {"activate", "deactivate"} and not args.workflow_id:
        parser.error("workflow ID required")
    if args.mode in {"retry", "stop"} and not args.execution_id:
        parser.error("execution ID required")

    dispatch = {
        "executions": cmd_executions,
        "activate": cmd_activate,
        "deactivate": cmd_deactivate,
        "retry": cmd_retry,
        "stop": cmd_stop,
    }
    try:
        dispatch[args.mode](args)
    except RequestError as exc:
        detail = str(exc)
    except InvalidResponse:
        detail = "unexpected API response"
    except SyncError:
        detail = "configuration or operation failed"
    except OSError:
        detail = "local I/O failed"
    except Exception:
        detail = "unexpected failure"
    else:
        return
    print(f"ERROR: {args.mode} failed ({detail}); details suppressed", file=sys.stderr)
    sys.exit(1)


if __name__ == "__main__":
    main()
