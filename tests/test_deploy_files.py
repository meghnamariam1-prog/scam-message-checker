"""Static checks on the deployment files (they cannot run in CI against AWS)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROVISION = ROOT / "infra" / "provision.sh"
TEARDOWN = ROOT / "infra" / "teardown.sh"
SERVER_DEPLOY = ROOT / "deploy" / "server-deploy.sh"
CADDYFILE = ROOT / "deploy" / "Caddyfile"
CI = ROOT / ".github" / "workflows" / "ci.yml"


def test_scripts_exist_and_fail_fast():
    for script in (PROVISION, TEARDOWN, SERVER_DEPLOY):
        text = script.read_text()
        assert text.startswith("#!/usr/bin/env bash"), script
        assert "set -euo pipefail" in text, script


def test_provision_stays_inside_college_guardrails():
    text = PROVISION.read_text()
    assert 'REGION="ap-south-1"' in text
    assert "t4g.small" in text and "db.t4g.micro" in text
    assert "policy/tapmi/tapmi-boundary" in text          # roles must carry the boundary
    assert "--no-publicly-accessible" in text             # database is private
    assert "--no-multi-az" in text                        # single zone only
    assert "--manage-master-user-password" in text        # RDS keeps the password
    assert "HttpTokens=required" in text                  # IMDSv2 only
    assert "simulate-principal-policy" in text            # preflight permission check
    for size in re.findall(r"(?:VolumeSize=|--allocated-storage )(\d+)", text):
        assert int(size) <= 50


def test_provision_never_touches_protected_or_tagged_resources():
    text = PROVISION.read_text()
    assert "sg-011116c53e5f13643" not in text             # college default security group
    assert "tapmi:" not in text.replace("policy/tapmi/", "")
    assert "Key=Keep" not in text


def test_server_role_can_only_invoke_gpt_oss_20b():
    text = PROVISION.read_text()
    assert 'BEDROCK_MODEL="openai.gpt-oss-20b-1:0"' in text
    assert '"Resource": "arn:aws:bedrock:$REGION::foundation-model/$BEDROCK_MODEL"' in text
    assert '"bedrock:*"' not in text


def test_no_secrets_or_keys_in_deploy_files():
    pattern = re.compile(r"AKIA[0-9A-Z]{16}|BEGIN (?:RSA |OPENSSH )?PRIVATE KEY|ghp_[A-Za-z0-9]{20,}")
    for path in (PROVISION, TEARDOWN, SERVER_DEPLOY, CADDYFILE):
        assert not pattern.search(path.read_text()), path


def test_log_stream_name_has_no_colon():
    # CloudWatch log stream names may not contain ':' or '*'; image tags contain ':'.
    text = SERVER_DEPLOY.read_text()
    stream_lines = [l for l in text.splitlines() if "awslogs-stream=" in l]
    assert stream_lines
    for line in stream_lines:
        assert "awslogs-stream=app-$1" not in line
        assert "//:/-" in line


def test_teardown_asks_before_deleting():
    assert "read -r" in TEARDOWN.read_text()


def test_ci_promotes_deploy_branch_only_from_main_after_checks():
    text = CI.read_text()
    assert "promote:" in text
    block = text.split("promote:", 1)[1]
    assert "needs: [test, docker]" in block
    assert "refs/heads/main" in block
    assert "refs/heads/deploy" in block
    assert "contents: write" in block
