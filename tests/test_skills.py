from pathlib import Path
import subprocess
import sys
import yaml
import pytest

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = WORKSPACE_ROOT / ".agents" / "skills"

MANDATORY_FOOTER = (
    "Did you execute today's recommended trade(s), modify any quantities/prices, or keep all holdings the same? "
    "Reply with 'Accepted', 'Kept Same', or your exact trade details so I can sync Live_Portfolio_Master_Tracker on your next run."
)


def parse_skill_frontmatter(file_path: Path):
    text = file_path.read_text(encoding="utf-8")
    assert text.startswith("---")
    parts = text.split("---", 2)
    fm = yaml.safe_load(parts[1])
    return fm, parts[2]


def test_daily_post_close_audit_skill_structure():
    skill_file = SKILLS_DIR / "daily-post-close-audit" / "SKILL.md"
    assert skill_file.exists()
    fm, body = parse_skill_frontmatter(skill_file)
    assert fm.get("name") == "daily-post-close-audit"
    assert "description" in fm

    # Template check
    template_file = SKILLS_DIR / "daily-post-close-audit" / "resources" / "report_template.md"
    assert template_file.exists()
    template_content = template_file.read_text(encoding="utf-8")

    # Sections A through J
    for section_letter in ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J"]:
        assert f"Section {section_letter}:" in template_content, f"Report template must contain Section {section_letter}"

    # Exact mandatory footer
    assert MANDATORY_FOOTER in template_content, "Report template must end with the exact mandatory footer"


def test_run_audit_black_box_script():
    script_file = SKILLS_DIR / "daily-post-close-audit" / "scripts" / "run_audit.py"
    assert script_file.exists()

    proc = subprocess.run(
        [sys.executable, str(script_file)],
        capture_output=True,
        text=True,
        check=True
    )

    rendered_report = proc.stdout
    for section_letter in ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J"]:
        assert f"Section {section_letter}:" in rendered_report

    assert MANDATORY_FOOTER in rendered_report


def test_eval_and_verify_skill_structure():
    skill_file = SKILLS_DIR / "eval-and-verify" / "SKILL.md"
    assert skill_file.exists()
    fm, body = parse_skill_frontmatter(skill_file)
    assert fm.get("name") == "eval-and-verify"
    assert "description" in fm
    assert "pytest" in body.lower()
