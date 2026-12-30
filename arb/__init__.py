"""Solana research workbench. All amounts are atomic integers unless labeled."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("ARB_DATA", ROOT / "data")).resolve()
WSOL = "So11111111111111111111111111111111111111112"
SLOT = 481573110
MINT = "Qs37PWxDELar6hguZk5yo7Tp1rmaPUrxbZ9b2U6pump"
MRIYA = "MriyaNN8TMp6qRWjfr723PK7xgQK7yCt7Kg2v2PQu7X"
FORJ = "ForJStzZTerircvt5o3wwfLRSSAigTTLPktFeVZMGmuv"
PRISM_PAYER = "4pSHYthWmXkcVvRAaTi3ggY1KRKUtBxR8V4rNHimks4N"
PRISM = "Prism8hsRo6Ww5jiN5Zeh3YDPLZHqHduCPSAV7JF7qv"
SOL = 10**9
TARGET = "42FS3eks1d6XTnLAzffEuP4sxEyBMuq6ymA4CGM2aUquMqSU8FiLBaMvroBzmaj6g2WJkfNU6HzUrg5jhA3eKogM"
TRIGGER = "HXn8QtUYHEgwMnHyq2ZLxACJxshgxP7mWptfuBDdYCVx7C6fiAaU6xg9iqAPVd5MxRLEJ11Y85NHEcLbjXAWhPT"
PUMP = "H9kmtgWJ8h9dJ4SXwfvhYbHMWc9SZmUNRvuRgLuKAPhS"


def mint_id(mint):
    return MINT if mint.upper() == "HAMX" else WSOL if mint.upper() in ("SOL", "WSOL") else mint


def address(value):
    return {"mriya": MRIYA, "forj": FORJ, "prism": PRISM_PAYER}.get(value.lower(), value)
