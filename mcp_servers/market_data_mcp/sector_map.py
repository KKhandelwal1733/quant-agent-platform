"""
Deterministic NSE sector mapping.
Hardcoded — no external dependencies.
"""

# Maps NSE ticker → sector.  At least 50 major NSE-listed symbols.
NSE_SECTOR_MAP: dict[str, str] = {
    # IT / Technology
    "TCS": "Information Technology",
    "INFY": "Information Technology",
    "WIPRO": "Information Technology",
    "HCLTECH": "Information Technology",
    "TECHM": "Information Technology",
    "LTIM": "Information Technology",
    "PERSISTENT": "Information Technology",
    "COFORGE": "Information Technology",
    "MPHASIS": "Information Technology",
    # Banking
    "HDFCBANK": "Banking",
    "ICICIBANK": "Banking",
    "SBIN": "Banking",
    "KOTAKBANK": "Banking",
    "AXISBANK": "Banking",
    "INDUSINDBK": "Banking",
    "BANKBARODA": "Banking",
    "PNB": "Banking",
    "FEDERALBNK": "Banking",
    "IDFCFIRSTB": "Banking",
    # Financial Services (non-bank)
    "BAJFINANCE": "Financial Services",
    "BAJAJFINSV": "Financial Services",
    "SBILIFE": "Financial Services",
    "HDFCLIFE": "Financial Services",
    "ICICIPRULI": "Financial Services",
    # Oil & Gas / Energy
    "RELIANCE": "Oil & Gas",
    "ONGC": "Oil & Gas",
    "IOC": "Oil & Gas",
    "BPCL": "Oil & Gas",
    "GAIL": "Oil & Gas",
    # Pharma / Healthcare
    "SUNPHARMA": "Pharmaceuticals",
    "DRREDDY": "Pharmaceuticals",
    "CIPLA": "Pharmaceuticals",
    "DIVISLAB": "Pharmaceuticals",
    "APOLLOHOSP": "Healthcare",
    # Automobiles
    "MARUTI": "Automobiles",
    "TATAMOTORS": "Automobiles",
    "M&M": "Automobiles",
    "BAJAJ-AUTO": "Automobiles",
    "HEROMOTOCO": "Automobiles",
    "EICHERMOT": "Automobiles",
    # Metals & Mining
    "TATASTEEL": "Metals & Mining",
    "JSWSTEEL": "Metals & Mining",
    "HINDALCO": "Metals & Mining",
    "COALINDIA": "Metals & Mining",
    # FMCG / Consumer
    "HINDUNILVR": "FMCG",
    "ITC": "FMCG",
    "NESTLEIND": "FMCG",
    "BRITANNIA": "FMCG",
    "TATACONSUM": "FMCG",
    "DABUR": "FMCG",
    "MARICO": "FMCG",
    # Infrastructure / Construction
    "LT": "Infrastructure",
    "ADANIENT": "Infrastructure",
    "ADANIPORTS": "Infrastructure",
    # Cement
    "ULTRACEMCO": "Cement",
    "SHREECEM": "Cement",
    "AMBUJACEM": "Cement",
    # Telecom
    "BHARTIARTL": "Telecom",
    # Power / Utilities
    "NTPC": "Power",
    "POWERGRID": "Power",
    "TATAPOWER": "Power",
    # Chemicals
    "PIDILITIND": "Chemicals",
    "UPL": "Chemicals",
    # Media / Entertainment
    "ZEEL": "Media",
    # Diversified / Conglomerate
    "TITAN": "Consumer Durables",
    "ASIANPAINT": "Consumer Durables",
}


def get_sector(ticker: str) -> str:
    """Return deterministic sector for an NSE ticker, or 'Unknown'."""
    return NSE_SECTOR_MAP.get(ticker.upper(), "Unknown")
