#!/usr/bin/env python3
"""Start one partial manual execution of an inactive, saved workflow."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

from n8n_common import (
    RequestError,
    SyncError,
    get_instances,
    http_json_request,
    join_url,
    load_config,
    resolve_workspace_root,
)


MAX_FIXTURE_BYTES = 16_384
UUID_PATTERN = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
WEBHOOK_TYPE = "n8n-nodes-base.webhook"
MANUAL_TRIGGER_TYPE = "n8n-nodes-base.manualTrigger"
REGULAR_DESTINATION_TYPES = {
    "n8n-nodes-base.code",
    "n8n-nodes-base.noOp",
    "n8n-nodes-base.respondToWebhook",
    "n8n-nodes-base.set",
}


class DraftRunError(ValueError):
    """A failure with an allowlisted message for the terminal."""


class SafeArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "ERROR: invalid run-draft arguments. Run n8n run-draft --help.\n")


def read_fixture(path: Path) -> dict:
    try:
        with path.open("rb") as fixture:
            data = fixture.read(MAX_FIXTURE_BYTES + 1)
    except OSError:
        raise DraftRunError("fixture must be a readable UTF-8 JSON object") from None
    if len(data) > MAX_FIXTURE_BYTES:
        raise DraftRunError("fixture exceeds 16 KiB")
    try:
        body = json.loads(data.decode("utf-8-sig"))
        json.dumps(body, allow_nan=False)
    except (ValueError, RecursionError):
        raise DraftRunError("fixture must contain valid UTF-8 JSON with finite values") from None
    if not isinstance(body, dict):
        raise DraftRunError("fixture must contain a JSON object")
    return body


def check_draft(workflow: dict, args: argparse.Namespace) -> str:
    if not isinstance(workflow, dict) or workflow.get("id") != args.workflow_id:
        raise DraftRunError("workflow ID does not match the requested ID")
    if (
        workflow.get("active") is not False
        or workflow.get("isArchived") is not False
        or "activeVersionId" not in workflow
        or workflow["activeVersionId"] is not None
        or workflow.get("activeVersion") is not None
    ):
        raise DraftRunError("workflow must be explicitly inactive, unpublished and unarchived")
    version_id = workflow.get("versionId")
    if not isinstance(version_id, str) or not re.fullmatch(UUID_PATTERN, version_id):
        raise DraftRunError("workflow version ID is unavailable")
    if args.expect_version and version_id != args.expect_version:
        raise DraftRunError("saved workflow version differs from the reviewed version")
    if workflow.get("pinData") not in (None, {}):
        raise DraftRunError("workflow contains saved pin data")

    nodes = workflow["nodes"]
    by_name = {node["name"]: node for node in nodes}
    if len(by_name) != len(nodes):
        raise DraftRunError("workflow node names are ambiguous")
    trigger = by_name.get(args.trigger_node, {})
    if trigger.get("disabled", False) is not False:
        raise DraftRunError("the trigger must be enabled")
    if args.fixture is None:
        if trigger.get("type") != MANUAL_TRIGGER_TYPE:
            raise DraftRunError("without a fixture, the selected trigger must be a Manual Trigger")
    elif trigger.get("type") != WEBHOOK_TYPE or trigger.get("parameters", {}).get("httpMethod") != "POST":
        raise DraftRunError("with a fixture, the selected trigger must be a POST Webhook")
    destination = by_name.get(args.destination_node)
    if (
        not destination
        or args.destination_node == args.trigger_node
        or destination.get("type") not in REGULAR_DESTINATION_TYPES
        or destination.get("disabled", False) is not False
    ):
        raise DraftRunError("the destination must be an enabled Code, Edit Fields, No Operation or Respond to Webhook node")

    # n8n can fall back to a full run unless the supplied run data reaches
    # the destination from a graph root.
    main_edges = {
        name: {edge["node"] for output in outputs.get("main", []) for edge in output or []}
        for name, outputs in workflow["connections"].items()
    }
    if any(args.trigger_node in children for children in main_edges.values()):
        raise DraftRunError("the selected trigger has an incoming main connection")
    pending = [args.trigger_node]
    visited = set()
    while pending:
        name = pending.pop()
        if name == args.destination_node:
            return version_id
        if name not in visited:
            visited.add(name)
            pending.extend(main_edges.get(name, ()))
    raise DraftRunError("destination is unreachable from the trigger through main connections")


def run_draft(args: argparse.Namespace) -> dict:
    body = read_fixture(args.fixture) if args.fixture is not None else None
    workspace = resolve_workspace_root(None, Path(__file__))
    instance = get_instances(load_config(workspace, args.dotenv)).get(args.instance)
    if instance is None:
        raise DraftRunError("the selected instance is not configured")
    origin = urlsplit(instance.base_url)
    if (
        origin.scheme != "https"
        or not origin.hostname
        or origin.username is not None
        or origin.query
        or origin.fragment
    ):
        raise DraftRunError("the selected instance must have an HTTPS base URL")
    url = join_url(instance.base_url, f"/api/v1/workflows/{args.workflow_id}")
    workflow = http_json_request("GET", url, instance.api_key, timeout=15, follow_redirects=False)
    version_id = check_draft(workflow, args)
    summary = {"workflowId": args.workflow_id, "versionId": version_id, "status": "ready"}
    if not args.execute:
        return summary

    # Match the output of one successful trigger task in resultData.runData.
    trigger_item = {}
    if body is not None:
        trigger_item = {"headers": {}, "params": {}, "query": {}, "body": body, "executionMode": "test"}
    payload = {
        "runData": {args.trigger_node: [{
            "startTime": 0,
            "executionIndex": 0,
            "source": [],
            "executionTime": 0,
            "executionStatus": "success",
            "data": {"main": [[{"json": trigger_item}]]},
        }]},
        "destinationNode": {"nodeName": args.destination_node, "mode": "inclusive"},
    }
    try:
        response = http_json_request(
            "POST", f"{url}/run", instance.api_key, payload, timeout=15,
            idempotency_key=args.idempotency_key, follow_redirects=False,
        )
    except RequestError as exc:
        raise DraftRunError(f"manual run request failed ({exc}); reuse the same idempotency key if retrying") from None
    execution_id = response.get("executionId") if isinstance(response, dict) else None
    if not isinstance(execution_id, str) or not re.fullmatch(r"[0-9]{1,20}", execution_id):
        raise DraftRunError("unexpected run response; reuse the same idempotency key if retrying")
    return {**summary, "status": "started", "executionId": execution_id}


def main(argv: list[str] | None = None) -> int:
    parser = SafeArgumentParser(
        prog="n8n run-draft", allow_abbrev=False,
        description="Preview or start a manual run of a saved inactive workflow with an explicit trigger and destination.",
    )
    parser.add_argument("--instance", default="primary")
    parser.add_argument("--dotenv", default="./secrets/.env.n8n")
    parser.add_argument("--workflow-id", required=True)
    parser.add_argument("--expect-version", help="Reviewed draft version UUID")
    parser.add_argument("--trigger-node", required=True, help="Name of the Manual Trigger or POST Webhook node")
    parser.add_argument("--destination-node", required=True, help="Name of the last node to execute")
    parser.add_argument("--fixture", type=Path, help="Required for POST Webhook. Local JSON file with the synthetic body.")
    parser.add_argument("--idempotency-key", help="UUID for one logical execution. Reuse it if retrying.")
    parser.add_argument("--execute", action="store_true", help="Submit the manual run. Default previews with no POST.")
    args = parser.parse_args(argv)
    try:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", args.workflow_id):
            raise DraftRunError("invalid workflow ID")
        for value in (args.expect_version, args.idempotency_key):
            if value is not None and not re.fullmatch(UUID_PATTERN, value):
                raise DraftRunError("expected version and idempotency key must be lowercase UUIDs")
        if args.execute and not (args.expect_version and args.idempotency_key):
            raise DraftRunError("--execute requires --expect-version and --idempotency-key")
        summary = run_draft(args)
    except (DraftRunError, RequestError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except (SyncError, OSError, ValueError, TypeError, KeyError, AttributeError):
        print("ERROR: workflow preflight failed due to configuration, local I/O or an unexpected response.", file=sys.stderr)
        return 1
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
