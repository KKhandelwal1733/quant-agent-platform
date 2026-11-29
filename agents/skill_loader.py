"""
Skill Loader for Headless Cloud Run LangGraph Nodes.

Dynamically loads and parses .agents/skills/trader-*/SKILL.md to assemble
system prompts for specialized quantitative execution nodes:
- scanner: trader-scanner, trader-entry, trader-news, trader-analyst, trader-screener, trader-copycat
- risk_critic: trader-exit, trader-timemachine, trader-budget, trader-risk, trader-rebalance, trader-tax
- paper_executor: trader-broker, trader-alerts
- live_ticket: trader-broker, trader-alerts
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional
import yaml
from langchain_core.tools import tool
from pydantic import BaseModel, Field

DEFAULT_SKILLS_DIR = Path(__file__).resolve().parents[1] / ".agents" / "skills"

NODE_SKILL_MAPPING: Dict[str, List[str]] = {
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


class SkillMetadata(BaseModel):
    """Pydantic model representing normalized skill YAML frontmatter."""
    name: str = Field(..., description="Unique skill name identifier matching folder name")
    description: str = Field(..., description="Concise third-person description of skill purpose")


class LoadedSkill(BaseModel):
    """Pydantic model representing a parsed and validated skill."""
    name: str
    description: str
    frontmatter: Dict[str, Any]
    body: str
    file_path: Path


def parse_skill_content(raw_text: str, file_path: Optional[Path] = None) -> LoadedSkill:
    """
    Parses raw SKILL.md markdown text containing YAML frontmatter and markdown body.
    """
    clean_text = raw_text.strip()
    if not clean_text.startswith("---"):
        raise ValueError(
            f"Invalid skill format: SKILL.md must start with YAML frontmatter delimiters ('---'). "
            f"File: {file_path or 'inline string'}"
        )

    parts = clean_text.split("---", 2)
    if len(parts) < 3:
        raise ValueError(
            f"Invalid skill format: Unclosed YAML frontmatter delimiters ('---'). "
            f"File: {file_path or 'inline string'}"
        )

    raw_yaml = parts[1].strip()
    body = parts[2].strip()

    try:
        parsed_fm = yaml.safe_load(raw_yaml)
    except yaml.YAMLError as e:
        raise ValueError(f"Failed to parse YAML frontmatter in {file_path or 'inline string'}: {e}") from e

    if not isinstance(parsed_fm, dict):
        raise ValueError(f"YAML frontmatter must be a dictionary. Got {type(parsed_fm)} in {file_path}")

    # Validate mandatory fields
    meta = SkillMetadata(**parsed_fm)

    return LoadedSkill(
        name=meta.name,
        description=meta.description,
        frontmatter=parsed_fm,
        body=body,
        file_path=file_path or Path(""),
    )


def parse_skill_file(skill_file: Path) -> LoadedSkill:
    """
    Reads and parses a SKILL.md file from disk.
    """
    if not skill_file.exists():
        raise FileNotFoundError(f"Skill file not found: {skill_file}")

    content = skill_file.read_text(encoding="utf-8")
    return parse_skill_content(content, file_path=skill_file)


def load_skill(skill_name: str, skills_dir: Optional[Path] = None) -> LoadedSkill:
    """
    Loads a single skill by folder name from skills_dir (defaults to .agents/skills).
    """
    base_dir = Path(skills_dir) if skills_dir else DEFAULT_SKILLS_DIR
    skill_file = base_dir / skill_name / "SKILL.md"
    if not skill_file.exists():
        raise FileNotFoundError(
            f"Skill '{skill_name}' not found at {skill_file}"
        )

    loaded = parse_skill_file(skill_file)
    if loaded.name != skill_name:
        raise ValueError(
            f"Skill frontmatter name '{loaded.name}' does not match directory name '{skill_name}'"
        )
    return loaded


def get_skills_for_node(node_name: str) -> List[str]:
    """
    Returns the list of skill names registered for a LangGraph node.
    """
    if node_name not in NODE_SKILL_MAPPING:
        valid_nodes = ", ".join(NODE_SKILL_MAPPING.keys())
        raise KeyError(f"Unknown node '{node_name}'. Valid nodes are: {valid_nodes}")
    return list(NODE_SKILL_MAPPING[node_name])


def load_skills_for_node(node_name: str, skills_dir: Optional[Path] = None) -> List[LoadedSkill]:
    """
    Loads all LoadedSkill objects assigned to a given node.
    """
    skill_names = get_skills_for_node(node_name)
    return [load_skill(name, skills_dir=skills_dir) for name in skill_names]


def assemble_prompt_for_node(
    node_name: str,
    base_prompt: str = "",
    skills_dir: Optional[Path] = None,
) -> str:
    """
    Dynamically assembles the full system prompt for a headless Cloud Run LangGraph node
    by loading all mapped skills from .agents/skills/trader-*/SKILL.md.
    """
    skills = load_skills_for_node(node_name, skills_dir=skills_dir)

    sections: List[str] = []
    if base_prompt.strip():
        sections.append(base_prompt.strip())

    sections.append(f"## Active Quantitative Skills for Node: `{node_name}`")
    sections.append(
        f"This node is provisioned with {len(skills)} modular quantitative trading skills. "
        "Strictly adhere to the constraints, mathematical limits, and platform tool routing specified below."
    )

    for skill in skills:
        sections.append("---")
        sections.append(f"### Skill: `{skill.name}`")
        sections.append(f"**Description**: {skill.description}\n")
        sections.append(skill.body)

    return "\n\n".join(sections) + "\n"


def list_available_skills(skills_dir: Optional[Path] = None) -> List[str]:
    """
    Scans the skills directory and returns all folder names containing a valid SKILL.md.
    """
    base_dir = Path(skills_dir) if skills_dir else DEFAULT_SKILLS_DIR
    if not base_dir.exists():
        return []

    available = []
    for entry in sorted(base_dir.iterdir()):
        if entry.is_dir() and (entry / "SKILL.md").is_file():
            available.append(entry.name)
    return available


def load_scanner_skills(skills_dir: Optional[Path] = None) -> List[LoadedSkill]:
    """Load all skills mapped to the research-scanner node."""
    return load_skills_for_node("scanner", skills_dir=skills_dir)


def load_risk_critic_skills(skills_dir: Optional[Path] = None) -> List[LoadedSkill]:
    """Load all skills mapped to the risk-critic node."""
    return load_skills_for_node("risk_critic", skills_dir=skills_dir)


def load_paper_executor_skills(skills_dir: Optional[Path] = None) -> List[LoadedSkill]:
    """Load all skills mapped to the paper-executor node."""
    return load_skills_for_node("paper_executor", skills_dir=skills_dir)


def load_live_ticket_skills(skills_dir: Optional[Path] = None) -> List[LoadedSkill]:
    """Load all skills mapped to the live-ticket node."""
    return load_skills_for_node("live_ticket", skills_dir=skills_dir)


def assemble_scanner_prompt(base_prompt: str = "", skills_dir: Optional[Path] = None) -> str:
    """Assemble complete system prompt for the research-scanner node."""
    return assemble_prompt_for_node("scanner", base_prompt=base_prompt, skills_dir=skills_dir)


def assemble_risk_critic_prompt(base_prompt: str = "", skills_dir: Optional[Path] = None) -> str:
    """Assemble complete system prompt for the risk-critic node."""
    return assemble_prompt_for_node("risk_critic", base_prompt=base_prompt, skills_dir=skills_dir)


def get_skill_index_for_node(
    node_name: str,
    skills_dir: Optional[Path] = None,
) -> List[SkillMetadata]:
    """Return lightweight YAML frontmatter metadata (name + description) for progressive disclosure."""
    skills = load_skills_for_node(node_name, skills_dir=skills_dir)
    return [SkillMetadata(name=s.name, description=s.description) for s in skills]


def assemble_progressive_prompt_for_node(
    node_name: str,
    base_prompt: str = "",
    skills_dir: Optional[Path] = None,
) -> str:
    """
    Assemble a lean progressive-disclosure prompt containing only skill metadata (name + description).
    Full SKILL.md bodies are loaded on demand via `create_skill_loader_tool`.
    """
    index = get_skill_index_for_node(node_name, skills_dir=skills_dir)
    sections: List[str] = []
    if base_prompt.strip():
        sections.append(base_prompt.strip())

    sections.append(f"## Available Quantitative Skills for Node: `{node_name}`")
    sections.append(
        "Use `load_skill_instructions(skill_name)` when you need detailed rules, constraints, "
        "or tool-routing instructions for a specific skill:"
    )
    for meta in index:
        sections.append(f"- `{meta.name}`: {meta.description}")
    return "\n\n".join(sections) + "\n"


def create_skill_loader_tool(
    allowed_skills: Optional[List[str]] = None,
    skills_dir: Optional[Path] = None,
):
    """Create a LangChain @tool that loads full SKILL.md instructions on demand."""
    allowed_set = set(allowed_skills) if allowed_skills is not None else None

    @tool("load_skill_instructions")
    def load_skill_instructions(skill_name: str) -> str:
        """Load the full SKILL.md instructions for an authorized quantitative trading skill."""
        if allowed_set is not None and skill_name not in allowed_set:
            valid = ", ".join(sorted(allowed_set))
            return f"Skill '{skill_name}' is not authorized for this node. Authorized skills: {valid}"
        try:
            loaded = load_skill(skill_name, skills_dir=skills_dir)
        except (FileNotFoundError, ValueError) as exc:
            return f"Unable to load skill '{skill_name}': {exc}"
        return f"### Skill: `{loaded.name}`\n**Description**: {loaded.description}\n\n{loaded.body}"

    return load_skill_instructions


__all__ = [
    "DEFAULT_SKILLS_DIR",
    "NODE_SKILL_MAPPING",
    "SkillMetadata",
    "LoadedSkill",
    "parse_skill_content",
    "parse_skill_file",
    "load_skill",
    "get_skills_for_node",
    "load_skills_for_node",
    "get_skill_index_for_node",
    "assemble_prompt_for_node",
    "assemble_progressive_prompt_for_node",
    "create_skill_loader_tool",
    "list_available_skills",
    "load_scanner_skills",
    "load_risk_critic_skills",
    "load_paper_executor_skills",
    "load_live_ticket_skills",
    "assemble_scanner_prompt",
    "assemble_risk_critic_prompt",
]

