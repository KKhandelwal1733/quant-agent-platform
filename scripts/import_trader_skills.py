"""
Script to import, merge, and normalize trader skills into .agents/skills/
"""

import os
import shutil
from pathlib import Path
import yaml
import re

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = WORKSPACE_ROOT / ".agents" / "skills"
V1_DIR = WORKSPACE_ROOT / "temp_trader_skill"
V2_DIR = WORKSPACE_ROOT / "temp_day_trader_skill"

DESCRIPTIONS = {
    "trader-scanner": "Scans equity universes across multiple timeframes using price action, volume spikes, and opening range breakouts to detect high-probability intraday and swing trade setups.",
    "trader-entry": "Evaluates chart setup triggers and calculates precise entry price levels, confirmation criteria, and initial stop distances for intraday and swing trades.",
    "trader-exit": "Formulates trade exit plans with bracket order specifications, profit targets, dynamic trailing stop logic, and mandatory time-based square-off rules.",
    "trader-timemachine": "Replays 60-day historical tick and intraday bar data to simulate and evaluate execution paths and payoff distributions before committing live risk.",
    "trader-screener": "Screens equity universes against fundamental criteria, valuation ratios, SEC filings data, and quarter-over-quarter revenue and margin growth metrics.",
    "trader-copycat": "Parses SEC 13F institutional holdings filings to extract high-conviction portfolio weights and track institutional capital allocation strategies.",
    "trader-rebalance": "Calculates rebalancing orders to transition an existing portfolio to target asset weights while respecting turnover constraints and transaction efficiency.",
    "trader-tax": "Tracks individual tax lots and cost bases to calculate realized gains and losses, identify tax-loss harvesting opportunities, and avoid wash sales.",
    "trader-news": "Monitors breaking financial news headlines, SEC EDGAR 8-K filings, corporate announcements, and intraday price momentum across portfolios and watchlists.",
    "trader-analyst": "Parses SEC EDGAR 10-Q, 10-K, and 8-K financial reports and earnings call transcripts to analyze fundamental trends, margin dynamics, and diluted EPS growth.",
    "trader-budget": "Sizes order quantities according to budget limits, maximum loss tolerance, stop-loss distances, and portfolio weighting allocations.",
    "trader-risk": "Enforces pre-trade risk checks across portfolio and intraday orders, verifying position caps, loss limits, stop requirements, and trading windows.",
    "trader-alerts": "Tracks real-time and delayed price action, stop-loss breaches, bracket order milestones, market clock sessions, and scheduled square-off triggers.",
    "trader-broker": "Generates and formats executable order tickets for paper and live brokerage submission subject to explicit human-in-the-loop authorization.",
}

PLATFORM_ROUTING = """
## Platform Tool Routing (NSE/US)

All quantitative computations, live market data feeds, institutional disclosures, and state mutations must route deterministically through the platform's four FastMCP servers:
- `market_data_mcp`: Real-time and delayed quotes, historical OHLCV data, NSE/BSE and US market feeds, order books, and ticker resolution.
- `filings_news_mcp`: Corporate regulatory disclosures, SEC 8-K/10-Q/10-K filings, BSE/NSE corporate announcements, FII/DII institutional flows, and promoter shareholding/pledge metrics.
- `risk_math_mcp`: Deterministic mathematical calculations including position sizing, ATR/volatility stop calculations, trailing stops, risk-reward ratios, portfolio weighting, asset correlation matrices, 60-day trade replay simulations, and Monte Carlo drawdown evaluations. LLM arithmetic is strictly prohibited under Rule 01.
- `ledger_mcp`: Append-only transactional ledger, execution audit logging, paper trading state, order tracking, and PostgreSQL state persistence.
"""


def clean_frontmatter(skill_name: str, body: str) -> str:
    desc = DESCRIPTIONS[skill_name]
    fm_dict = {
        "name": skill_name,
        "description": desc,
    }
    fm_yaml = yaml.dump(fm_dict, sort_keys=False).strip()
    return f"---\n{fm_yaml}\n---\n\n{body.strip()}\n"


def replace_claude_skill_dir(text: str) -> str:
    # Replace ${CLAUDE_SKILL_DIR}/ or ${CLAUDE_SKILL_DIR} with relative paths
    text = text.replace("${CLAUDE_SKILL_DIR}/", "./")
    text = text.replace("${CLAUDE_SKILL_DIR}", ".")
    text = text.replace("$CLAUDE_SKILL_DIR/", "./")
    text = text.replace("$CLAUDE_SKILL_DIR", ".")
    return text


def extract_body(md_path: Path) -> str:
    raw = md_path.read_text(encoding="utf-8")
    if raw.startswith("---"):
        parts = raw.split("---", 2)
        if len(parts) >= 3:
            return parts[2]
    return raw


def import_all():
    SKILLS_DIR.mkdir(parents=True, exist_ok=True)

    skills_to_import = [
        # 4 day-trader only
        ("trader-scanner", "v2"),
        ("trader-entry", "v2"),
        ("trader-exit", "v2"),
        ("trader-timemachine", "v2"),
        # 4 trader-skill only
        ("trader-screener", "v1"),
        ("trader-copycat", "v1"),
        ("trader-rebalance", "v1"),
        ("trader-tax", "v1"),
        # 6 overlapping (v2 base with v1 rules preserved)
        ("trader-alerts", "overlap"),
        ("trader-analyst", "overlap"),
        ("trader-broker", "overlap"),
        ("trader-budget", "overlap"),
        ("trader-news", "overlap"),
        ("trader-risk", "overlap"),
    ]

    for skill_name, origin in skills_to_import:
        target_skill_dir = SKILLS_DIR / skill_name
        target_skill_dir.mkdir(parents=True, exist_ok=True)

        if origin == "v1":
            src_dir = V1_DIR / skill_name
            # Copy all files except SKILL.md and __pycache__
            for item in src_dir.iterdir():
                if item.name in ("SKILL.md", "__pycache__"):
                    continue
                if item.is_file():
                    shutil.copy2(item, target_skill_dir / item.name)
            body = extract_body(src_dir / "SKILL.md")

        elif origin == "v2":
            src_dir = V2_DIR / skill_name
            for item in src_dir.iterdir():
                if item.name in ("SKILL.md", "__pycache__"):
                    continue
                if item.is_file():
                    shutil.copy2(item, target_skill_dir / item.name)
            body = extract_body(src_dir / "SKILL.md")

        elif origin == "overlap":
            src_v1 = V1_DIR / skill_name
            src_v2 = V2_DIR / skill_name

            # Copy all files from v2 first, then any extra example files from v1
            for item in src_v2.iterdir():
                if item.name in ("SKILL.md", "__pycache__"):
                    continue
                if item.is_file():
                    shutil.copy2(item, target_skill_dir / item.name)

            for item in src_v1.iterdir():
                if item.name in ("SKILL.md", "__pycache__"):
                    continue
                if item.is_file() and not (target_skill_dir / item.name).exists():
                    shutil.copy2(item, target_skill_dir / item.name)

            # Build merged body
            body_v1 = extract_body(src_v1 / "SKILL.md")
            body_v2 = extract_body(src_v2 / "SKILL.md")

            if skill_name == "trader-budget":
                # v2 already has weights mode from v1, keep v2 body which preserves both
                body = body_v2

            elif skill_name == "trader-risk":
                # v2 focuses on intraday; merge v1 portfolio check rules explicitly
                body = body_v2
                # Ensure portfolio order checks (rebalance, tax) are stated
                if "trader-rebalance or trader-tax" not in body:
                    body = body.replace(
                        "Every order written by trader-budget or trader-broker's flatten passes through it.",
                        "Every order written by trader-budget, trader-rebalance, trader-tax, or trader-broker's flatten passes through it."
                    )

            elif skill_name == "trader-analyst":
                # v2 body has call transcripts and facts; ensure metrics file generation for trader-screener is kept
                body = body_v2
                if "trader/metrics.json" not in body and "metrics" in body_v1:
                    # Append metrics explanation for screener
                    screener_sec = "\n\n## Portfolio & Screener Metrics (v1 Integration)\n\n" \
                                   "Writes `trader/metrics.json` with `--metrics`: one row per company (TTM revenue, net income and diluted EPS, the latest margins and growth) for `trader-screener`.\n" \
                                   "Run: `python facts.py AAPL AXP GOOGL KO BAC --metrics trader/metrics.json`\n"
                    body = body + screener_sec

            elif skill_name == "trader-alerts":
                body = body_v2
                if "quote --holdings" not in body:
                    holdings_sec = "\n\n## Portfolio Holdings Quotes (v1 Integration)\n\n" \
                                   "Fetches delayed quotes for all holdings across `trader/portfolio.json` and `trader/targets.json`:\n" \
                                   "Run: `python ./alerts.py quote --holdings --write` -> updates `trader/prices.json`.\n"
                    body = body + holdings_sec

            elif skill_name == "trader-broker":
                body = body_v2
                if "trader-rebalance" not in body:
                    portfolio_sec = "\n\n## Portfolio Order Execution (v1 Integration)\n\n" \
                                    "In addition to day-trading bracket and flatten orders, trader-broker executes single orders generated by `trader-budget`, `trader-rebalance`, and `trader-tax` following risk checks and user authorization.\n"
                    body = body + portfolio_sec

            elif skill_name == "trader-news":
                body = body_v2
                if "trader/targets.json" not in body:
                    news_sec = "\n\n## Portfolio & Targets News Monitoring (v1 Integration)\n\n" \
                               "In addition to watchlists and trade setups, trader-news tracks portfolio holdings (`trader/portfolio.json`) and copycat targets (`trader/targets.json`).\n" \
                               "Run: `python ./news.py --portfolio trader/portfolio.json`\n"
                    body = body + news_sec

        # Clean relative paths
        body = replace_claude_skill_dir(body)

        # Append Platform Tool Routing section if not already present
        if "## Platform Tool Routing (NSE/US)" not in body:
            body = body.rstrip() + "\n\n" + PLATFORM_ROUTING.strip() + "\n"

        # Construct final SKILL.md
        final_content = clean_frontmatter(skill_name, body)
        (target_skill_dir / "SKILL.md").write_text(final_content, encoding="utf-8")
        print(f"Imported and normalized: {skill_name}")


if __name__ == "__main__":
    import_all()
