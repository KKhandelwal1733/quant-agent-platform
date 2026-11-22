"""Deterministic NSE sector map for concentration alerts.

Maps 50+ NSE tickers to their GICS-style sector classification.
This is a pure, hardcoded mapping — no database, no network.
"""

SECTOR_MAP: dict[str, str] = {
    # --- Banking & Financial Services ---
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
    "AUBANK": "Banking",
    "BANDHANBNK": "Banking",
    # --- NBFC / Financial Services ---
    "BAJFINANCE": "Financial Services",
    "BAJAJFINSV": "Financial Services",
    "HDFCLIFE": "Financial Services",
    "SBILIFE": "Financial Services",
    "ICICIPRULI": "Financial Services",
    "KFINTECH": "Financial Services",
    "MUTHOOTFIN": "Financial Services",
    "CHOLAFIN": "Financial Services",
    # --- IT / Technology ---
    "TCS": "IT",
    "INFY": "IT",
    "WIPRO": "IT",
    "HCLTECH": "IT",
    "TECHM": "IT",
    "LTIM": "IT",
    "COFORGE": "IT",
    "MPHASIS": "IT",
    "PERSISTENT": "IT",
    # --- Energy / Oil & Gas ---
    "RELIANCE": "Energy",
    "ONGC": "Energy",
    "NTPC": "Energy",
    "POWERGRID": "Energy",
    "BPCL": "Energy",
    "IOC": "Energy",
    "GAIL": "Energy",
    "ADANIGREEN": "Energy",
    "TATAPOWER": "Energy",
    # --- Metals & Mining ---
    "TATASTEEL": "Metals",
    "JSWSTEEL": "Metals",
    "HINDALCO": "Metals",
    "COALINDIA": "Metals",
    "VEDL": "Metals",
    "NMDC": "Metals",
    # --- Automobile ---
    "MARUTI": "Automobile",
    "TATAMOTORS": "Automobile",
    "M&M": "Automobile",
    "BAJAJ-AUTO": "Automobile",
    "HEROMOTOCO": "Automobile",
    "EICHERMOT": "Automobile",
    "ASHOKLEY": "Automobile",
    # --- Pharma / Healthcare ---
    "SUNPHARMA": "Pharma",
    "DRREDDY": "Pharma",
    "CIPLA": "Pharma",
    "DIVISLAB": "Pharma",
    "APOLLOHOSP": "Pharma",
    "BIOCON": "Pharma",
    "LUPIN": "Pharma",
    # --- FMCG / Consumer ---
    "HINDUNILVR": "FMCG",
    "ITC": "FMCG",
    "NESTLEIND": "FMCG",
    "BRITANNIA": "FMCG",
    "DABUR": "FMCG",
    "MARICO": "FMCG",
    "TATACONSUM": "FMCG",
    "GODREJCP": "FMCG",
    "COLPAL": "FMCG",
    # --- Cement / Construction ---
    "ULTRACEMCO": "Cement",
    "SHREECEM": "Cement",
    "AMBUJACEM": "Cement",
    "ACC": "Cement",
    "DALMIABJH": "Cement",
    # --- Telecom ---
    "BHARTIARTL": "Telecom",
    "IDEA": "Telecom",
    # --- Commodities / ETFs ---
    "GOLDBEES": "Commodities",
    "SILVERBEES": "Commodities",
    # --- Real Estate ---
    "DLF": "Real Estate",
    "GODREJPROP": "Real Estate",
    "OBEROIRLTY": "Real Estate",
    # --- Infra ---
    "LT": "Infrastructure",
    "ADANIENT": "Infrastructure",
    "ADANIPORTS": "Infrastructure",
    "SIEMENS": "Infrastructure",
    "ABB": "Infrastructure",
    # --- Media / Entertainment ---
    "ZEEL": "Media",
    "PVR": "Media",
    # --- Insurance ---
    "LICI": "Insurance",
    "GICRE": "Insurance",
    "NIACL": "Insurance",
    # --- Chemicals ---
    "PIDILITIND": "Chemicals",
    "UPL": "Chemicals",
    "SRF": "Chemicals",
}


def get_sector(ticker: str) -> str:
    """Return sector for a given NSE ticker, or 'Unknown' if unmapped."""
    return SECTOR_MAP.get(ticker.upper(), "Unknown")
