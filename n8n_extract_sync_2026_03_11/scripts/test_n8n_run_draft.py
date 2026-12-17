import json
from unittest.mock import Mock

import pytest

import n8n_run_draft
from n8n_common import InstanceConfig, RequestError


WORKFLOW_ID = "test-draft"
VERSION_ID = "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"
RUN_KEY = "bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb"
PRIVATE = "synthetic-private.example/test?token=fixture-only"


@pytest.fixture
def draft_cli(tmp_path, monkeypatch):
    fixture = tmp_path / "input.json"
    fixture.write_text(json.dumps({"note": PRIVATE}), encoding="utf-8")
    workflow = {
        "id": WORKFLOW_ID,
        "versionId": VERSION_ID,
        "active": False,
        "activeVersionId": None,
        "isArchived": False,
        "pinData": {},
        "name": PRIVATE,
        "nodes": [
            {"name": "Test Webhook", "type": n8n_run_draft.WEBHOOK_TYPE,
             "parameters": {"httpMethod": "POST"}},
            {"name": "Verify fixture", "type": "n8n-nodes-base.code"},
        ],
        "connections": {
            "Test Webhook": {"main": [[{"node": "Verify fixture", "type": "main", "index": 0}]]},
        },
    }
    instance = InstanceConfig("primary", "https://n8n.example.test", "synthetic-api-key")
    api = Mock(side_effect=[workflow, {"executionId": "1234", "body": PRIVATE}])
    monkeypatch.setattr(n8n_run_draft, "load_config", lambda *args: {})
    monkeypatch.setattr(n8n_run_draft, "get_instances", lambda *args: {"primary": instance})
    monkeypatch.setattr(n8n_run_draft, "http_json_request", api)
    args = [
        "--workflow-id", WORKFLOW_ID, "--trigger-node", "Test Webhook",
        "--destination-node", "Verify fixture", "--fixture", str(fixture),
    ]
    return args, fixture, workflow, api


def execute_args(args):
    return [*args, "--expect-version", VERSION_ID, "--idempotency-key", RUN_KEY, "--execute"]


def test_preview_only_reads_and_omits_private_data(draft_cli, capsys):
    args, _, _, api = draft_cli
    assert n8n_run_draft.main(args) == 0
    output = capsys.readouterr()
    assert json.loads(output.out) == {"workflowId": WORKFLOW_ID, "versionId": VERSION_ID, "status": "ready"}
    assert output.err == ""
    assert api.call_count == 1
    assert api.call_args.args[0] == "GET"
    assert api.call_args.kwargs["follow_redirects"] is False


def test_execute_posts_one_synthetic_webhook_result_and_returns_only_ids(draft_cli, capsys):
    args, _, _, api = draft_cli
    assert n8n_run_draft.main(execute_args(args)) == 0
    assert api.call_count == 2
    post = api.call_args
    assert post.args[:3] == (
        "POST", f"https://n8n.example.test/api/v1/workflows/{WORKFLOW_ID}/run", "synthetic-api-key"
    )
    assert post.kwargs["idempotency_key"] == RUN_KEY
    assert post.kwargs["follow_redirects"] is False
    payload = post.args[3]
    assert payload["destinationNode"] == {"nodeName": "Verify fixture", "mode": "inclusive"}
    assert list(payload["runData"]) == ["Test Webhook"]
    result = payload["runData"]["Test Webhook"][0]
    assert result["executionStatus"] == "success"
    assert result["data"]["main"] == [[{"json": {
        "body": {"note": PRIVATE}, "headers": {}, "params": {}, "query": {}, "executionMode": "test",
    }}]]
    output = capsys.readouterr()
    assert json.loads(output.out) == {
        "executionId": "1234", "workflowId": WORKFLOW_ID, "versionId": VERSION_ID, "status": "started",
    }
    assert output.err == ""


def test_manual_trigger_without_fixture_posts_one_empty_item(draft_cli):
    args, _, workflow, api = draft_cli
    workflow["nodes"][0]["type"] = n8n_run_draft.MANUAL_TRIGGER_TYPE
    assert n8n_run_draft.main(execute_args(args[:-2])) == 0
    result = api.call_args.args[3]["runData"]["Test Webhook"][0]
    assert result["data"]["main"] == [[{"json": {}}]]


@pytest.mark.parametrize("node_type,include_fixture", [
    (n8n_run_draft.MANUAL_TRIGGER_TYPE, True),
    (n8n_run_draft.WEBHOOK_TYPE, False),
])
def test_fixture_presence_must_match_trigger_type(draft_cli, node_type, include_fixture):
    args, _, workflow, api = draft_cli
    workflow["nodes"][0]["type"] = node_type
    assert n8n_run_draft.main(execute_args(args if include_fixture else args[:-2])) == 1
    assert api.call_count == 1


def test_trigger_with_incoming_main_connection_refuses_post(draft_cli, capsys):
    args, _, workflow, api = draft_cli
    workflow["connections"]["Verify fixture"] = {"main": [[{"node": "Test Webhook"}]]}
    assert n8n_run_draft.main(execute_args(args)) == 1
    assert api.call_count == 1
    assert "incoming main connection" in capsys.readouterr().err


@pytest.mark.parametrize("node_type", [
    "n8n-nodes-base.executeWorkflowTrigger", "n8n-nodes-base.scheduleTrigger",
    "n8n-nodes-base.webhook", "custom.trigger",
])
def test_trigger_like_destination_refuses_post(draft_cli, capsys, node_type):
    args, _, workflow, api = draft_cli
    workflow["nodes"][1]["type"] = node_type
    assert n8n_run_draft.main(execute_args(args)) == 1
    assert api.call_count == 1
    assert "destination must be an enabled" in capsys.readouterr().err


@pytest.mark.parametrize("changes", [
    {"active": True},
    {"active": None},
    {"activeVersionId": VERSION_ID},
    {"activeVersion": {"versionId": VERSION_ID}},
    {"isArchived": True},
    {"versionId": RUN_KEY},
    {"id": "different-id"},
    {"pinData": {"substitute": [{"json": {"private": PRIVATE}}]}},
    {"connections": {}},
    {"nodes": []},
])
def test_preflight_guards_refuse_post(draft_cli, capsys, changes):
    args, _, workflow, api = draft_cli
    workflow.update(changes)
    assert n8n_run_draft.main(execute_args(args)) == 1
    assert api.call_count == 1
    output = capsys.readouterr()
    assert not output.out
    assert PRIVATE not in output.err


@pytest.mark.parametrize("fixture_bytes", [
    b"[]", b'{"value":NaN}', b'{"value":1e3000}', b"secret-bearing invalid syntax",
    b" " * (n8n_run_draft.MAX_FIXTURE_BYTES + 1),
])
def test_invalid_fixture_refuses_network(draft_cli, capsys, fixture_bytes):
    args, fixture, _, api = draft_cli
    fixture.write_bytes(fixture_bytes)
    assert n8n_run_draft.main(execute_args(args)) == 1
    api.assert_not_called()
    assert "secret-bearing" not in capsys.readouterr().err


def test_execute_requires_expected_version_and_idempotency_key(draft_cli):
    args, _, _, api = draft_cli
    assert n8n_run_draft.main([*args, "--execute"]) == 1
    api.assert_not_called()


@pytest.mark.parametrize("post_result", [
    {"executionId": PRIVATE}, {"nested": {"message": PRIVATE}}, RequestError("HTTP request failed", 403),
])
def test_ambiguous_submission_fails_closed_without_raw_output(draft_cli, capsys, post_result):
    args, _, workflow, api = draft_cli
    api.side_effect = [workflow, post_result]
    assert n8n_run_draft.main(execute_args(args)) == 1
    output = capsys.readouterr()
    assert PRIVATE not in output.err
    assert "idempotency key" in output.err
    assert not output.out
