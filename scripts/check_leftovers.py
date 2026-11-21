from pathlib import Path

target1 = "${" + "CLAUDE_SKILL_DIR}"
target2 = "argument-hint"

skills_dir = Path(".agents/skills")
issues = []
for p in skills_dir.rglob("*"):
    if p.is_file():
        txt = p.read_text(encoding="utf-8", errors="ignore")
        if target1 in txt:
            issues.append((str(p), f"contains {target1}"))
        if target2 in txt:
            issues.append((str(p), f"contains {target2}"))

print(f"Total issues found: {len(issues)}")
for path, issue in issues:
    print(f"  {path}: {issue}")
