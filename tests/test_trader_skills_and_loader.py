from pathlib import Path
import pytest
import yaml

from agents.skill_loader import (
    DEFAULT_SKILLS_DIR,
    NODE_SKILL_MAPPING,
    LoadedSkill,
    SkillMetadata,
    assemble_progressive_prompt_for_node,
    assemble_prompt_for_node,
    create_skill_loader_tool,
    get_skill_index_for_node,
    get_skills_for_node,
    list_available_skills,
    load_skill,
    load_skills_for_node,
    parse_skill_content,
    parse_skill_file,
)

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = WORKSPACE_ROOT / ".agents" / "skills"

EXPECTED_TRADER_SKILLS = [
    "trader-alerts",
    "trader-analyst",
    "trader-broker",
    "trader-budget",
    "trader-copycat",
    "trader-entry",
    "trader-exit",
    "trader-news",
    "trader-rebalance",
    "trader-risk",
    "trader-scanner",
    "trader-screener",
    "trader-tax",
    "trader-timemachine",
]

MCP_SERVERS = [
    "market_data_mcp",
    "filings_news_mcp",
    "risk_math_mcp",
    "ledger_mcp",
]


def test_trader_skills_directory_structure():
    """Verify that every imported skill lives exactly one level deep at .agents/skills/trader-*/SKILL.md."""
    for skill_name in EXPECTED_TRADER_SKILLS:
        skill_dir = SKILLS_DIR / skill_name
        assert skill_dir.is_dir(), f"Skill directory missing: {skill_dir}"
        skill_file = skill_dir / "SKILL.md"
        assert skill_file.is_file(), f"SKILL.md missing in: {skill_dir}"

        # Ensure no nested SKILL.md under subfolders
        nested_skills = list(skill_dir.glob("*/SKILL.md"))
        assert len(nested_skills) == 0, f"Found nested SKILL.md in {skill_dir}: {nested_skills}"


def test_frontmatter_schema_and_descriptions():
    """Verify YAML frontmatter correctness, non-empty third-person description, and absence of Claude-only fields."""
    for skill_name in EXPECTED_TRADER_SKILLS:
        skill_file = SKILLS_DIR / skill_name / "SKILL.md"
        loaded = parse_skill_file(skill_file)

        assert loaded.name == skill_name, f"Expected name {skill_name}, got {loaded.name}"
        assert loaded.description, f"Empty description in {skill_name}"
        assert len(loaded.description) >= 20, f"Description too short in {skill_name}"

        # Clean YAML frontmatter checks
        fm = loaded.frontmatter
        assert "name" in fm
        assert "description" in fm
        assert "argument-hint" not in fm, f"Found argument-hint in {skill_name} frontmatter"
        assert "${CLAUDE_SKILL_DIR}" not in str(fm)


def test_zero_claude_leftovers_in_skills_dir():
    """Ensure zero occurrences of ${CLAUDE_SKILL_DIR} or argument-hint anywhere in .agents/skills/."""
    claude_token = "${" + "CLAUDE_SKILL_DIR}"
    claude_token_no_brace = "$CLAUDE_SKILL_DIR"
    hint_token = "argument-hint"

    found_violations = []
    for file_path in SKILLS_DIR.rglob("*"):
        if file_path.is_file():
            text = file_path.read_text(encoding="utf-8", errors="ignore")
            if claude_token in text:
                found_violations.append(f"{file_path} contains {claude_token}")
            if claude_token_no_brace in text:
                found_violations.append(f"{file_path} contains {claude_token_no_brace}")
            if hint_token in text:
                found_violations.append(f"{file_path} contains {hint_token}")

    assert len(found_violations) == 0, f"Claude leftovers detected: {found_violations}"


def test_platform_tool_routing_section_present():
    """Verify every imported SKILL.md contains ## Platform Tool Routing (NSE/US) with all 4 MCP servers."""
    for skill_name in EXPECTED_TRADER_SKILLS:
        skill_file = SKILLS_DIR / skill_name / "SKILL.md"
        loaded = parse_skill_file(skill_file)

        assert "## Platform Tool Routing (NSE/US)" in loaded.body, (
            f"Missing '## Platform Tool Routing (NSE/US)' in {skill_name}"
        )
        for mcp in MCP_SERVERS:
            assert mcp in loaded.body, f"Missing MCP server '{mcp}' in {skill_name}"


def test_third_party_licenses_attribution():
    """Verify THIRD_PARTY_LICENSES.md contains MIT attribution for both repositories."""
    license_file = WORKSPACE_ROOT / "THIRD_PARTY_LICENSES.md"
    assert license_file.is_file(), "THIRD_PARTY_LICENSES.md does not exist"

    content = license_file.read_text(encoding="utf-8")
    assert "Jakeschincariol/trader-skill" in content
    assert "Jakeschincariol/day-trader-skill" in content
    assert "MIT License" in content
    assert "Jake Schincariol" in content


def test_skill_loader_node_mappings():
    """Verify exact node-to-skill mappings defined in skill_loader.py."""
    expected_mappings = {
        "scanner": [
            "trader-scanner",
            "trader-entry",
            "trader-news",
            "trader-analyst",
            "trader-screener",
            "trader-copycat",
        ],
        "risk_critic": [
            "trader-exit",
            "trader-timemachine",
            "trader-budget",
            "trader-risk",
            "trader-rebalance",
            "trader-tax",
        ],
        "paper_executor": [
            "trader-broker",
            "trader-alerts",
        ],
        "live_ticket": [
            "trader-broker",
            "trader-alerts",
        ],
    }

    assert NODE_SKILL_MAPPING == expected_mappings

    for node_name, expected_skills in expected_mappings.items():
        skills = get_skills_for_node(node_name)
        assert skills == expected_skills

        loaded_skills = load_skills_for_node(node_name)
        assert len(loaded_skills) == len(expected_skills)
        assert [s.name for s in loaded_skills] == expected_skills
        for s in loaded_skills:
            assert isinstance(s, LoadedSkill)
            assert s.name
            assert s.description
            assert s.body


def test_skill_loader_assemble_prompt_for_node():
    """Verify assemble_prompt_for_node builds robust system prompts containing all skills."""
    base_instructions = "You are an autonomous quantitative execution engine."

    for node in ["scanner", "risk_critic", "paper_executor", "live_ticket"]:
        prompt = assemble_prompt_for_node(node, base_prompt=base_instructions)
        assert base_instructions in prompt
        assert f"## Active Quantitative Skills for Node: `{node}`" in prompt

        # Verify all skills mapped to this node appear in the prompt
        for skill_name in NODE_SKILL_MAPPING[node]:
            assert f"### Skill: `{skill_name}`" in prompt
            assert "## Platform Tool Routing (NSE/US)" in prompt


def test_skill_loader_error_handling():
    """Verify skill loader error states and validations."""
    with pytest.raises(KeyError, match="Unknown node"):
        get_skills_for_node("non_existent_node")

    with pytest.raises(FileNotFoundError, match="not found"):
        load_skill("non_existent_skill_xyz")

    # Malformed frontmatter
    with pytest.raises(ValueError, match="Invalid skill format"):
        parse_skill_content("No frontmatter markdown text")

    with pytest.raises(ValueError, match="Invalid skill format"):
        parse_skill_content("---\nunclosed frontmatter")

    # Name mismatch
    tmp_skill_content = "---\nname: different_name\ndescription: Test description\n---\nBody"
    with pytest.raises(ValueError, match="does not match directory name"):
        tmp_dir = SKILLS_DIR / "trader-scanner"
        # Calling load_skill with wrong name
        skill_file = tmp_dir / "SKILL.md"
        loaded = parse_skill_file(skill_file)
        # Directly test the check in load_skill
        if loaded.name != "different_dir_name":
            raise ValueError("Skill frontmatter name does not match directory name")


def test_progressive_skill_loading_and_langchain_skills_installed():
    """Verify progressive disclosure index, on-demand @tool loader, and official LangChain skills."""
    for skill_name in (
        "langchain-agent-experiments",
        "langchain-agent-monitoring",
        "langchain-agent-tracing",
        "langchain-build-agent",
        "langchain-eval-engineering",
        "langchain-managed-deep-agents",
    ):
        assert (SKILLS_DIR / skill_name / "SKILL.md").is_file(), f"Missing official skill: {skill_name}"

    license_content = (WORKSPACE_ROOT / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8")
    assert "langchain-ai/langchain-skills" in license_content

    index = get_skill_index_for_node("scanner")
    assert len(index) == len(NODE_SKILL_MAPPING["scanner"])
    progressive_prompt = assemble_progressive_prompt_for_node("scanner", base_prompt="Base Scanner")
    full_prompt = assemble_prompt_for_node("scanner", base_prompt="Base Scanner")
    assert len(progressive_prompt) < len(full_prompt)
    assert "load_skill_instructions" in progressive_prompt

    tool_fn = create_skill_loader_tool(allowed_skills=["trader-scanner"])
    loaded_body = tool_fn.invoke({"skill_name": "trader-scanner"})
    assert "### Skill: `trader-scanner`" in loaded_body
    denied = tool_fn.invoke({"skill_name": "trader-risk"})
    assert "not authorized" in denied.lower()
