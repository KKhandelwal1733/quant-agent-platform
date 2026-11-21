from pathlib import Path
import yaml
import pytest

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
RULES_DIR = WORKSPACE_ROOT / ".agents" / "rules"


def parse_frontmatter(file_path: Path):
    text = file_path.read_text(encoding="utf-8")
    assert text.startswith("---"), f"{file_path.name} must start with YAML frontmatter delimiter '---'"
    parts = text.split("---", 2)
    assert len(parts) >= 3, f"{file_path.name} must have opening and closing '---'"
    frontmatter = yaml.safe_load(parts[1])
    body = parts[2]
    return frontmatter, body, len(text.splitlines())


def test_01_deterministic_math():
    rule_file = RULES_DIR / "01-deterministic-math.md"
    assert rule_file.exists()
    fm, body, total_lines = parse_frontmatter(rule_file)

    assert fm.get("trigger") == "always_on"
    assert total_lines < 50, f"01-deterministic-math.md must be under 50 lines (got {total_lines})"

    # Content checks
    body_lower = body.lower()
    assert "ban llm arithmetic" in body_lower or "never compute" in body_lower
    assert "p&l" in body_lower
    assert "atr" in body_lower
    assert "monte carlo" in body_lower


def test_02_append_only_ledger():
    rule_file = RULES_DIR / "02-append-only-ledger.md"
    assert rule_file.exists()
    fm, body, _ = parse_frontmatter(rule_file)

    assert fm.get("trigger") == "glob"
    globs = fm.get("globs", "")
    assert "packages/ledger_db/**" in globs
    assert "mcp_servers/ledger_mcp/**" in globs
    assert "packages/contracts/**" in globs
    assert "agents/**" in globs

    body_lower = body.lower()
    assert "update" in body_lower
    assert "delete" in body_lower
    assert "forbidden" in body_lower or "immutab" in body_lower


def test_03_hitl_live_gate():
    rule_file = RULES_DIR / "03-hitl-live-gate.md"
    assert rule_file.exists()
    fm, body, _ = parse_frontmatter(rule_file)

    assert fm.get("trigger") == "model_decision"
    assert "description" in fm and len(fm["description"].strip()) > 0

    body_lower = body.lower()
    assert "hitl" in body_lower
    assert "hmac" in body_lower or "token" in body_lower
    assert "diff" in body_lower


def test_04_citation_grounding():
    rule_file = RULES_DIR / "04-citation-grounding.md"
    assert rule_file.exists()
    fm, body, _ = parse_frontmatter(rule_file)

    assert fm.get("trigger") == "model_decision"
    assert "description" in fm and len(fm["description"].strip()) > 0

    body_lower = body.lower()
    assert "source_url" in body_lower
    assert "content_sha256" in body_lower
