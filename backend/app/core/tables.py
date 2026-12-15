"""Canonical TradeOS table names in enterprise DBs (prefix: trade_)."""
from __future__ import annotations

import os

PREFIX = (os.getenv("TRADEOS_TABLE_PREFIX", "trade_") or "trade_").strip()
if PREFIX and not PREFIX.endswith("_"):
    PREFIX = PREFIX + "_"


def T(name: str) -> str:
    """Map logical short name → physical table, e.g. customers → trade_customers."""
    bare = (name or "").strip()
    if bare.startswith(PREFIX):
        return bare
    return f"{PREFIX}{bare}"


# Logical → physical (for imports / DDL docs)
CUSTOMERS = T("customers")
CUSTOMER_INTERACTIONS = T("customer_interactions")
DISCOVERY_TASKS = T("discovery_tasks")
DISCOVERY_SETTINGS = T("discovery_settings")
AI_WALLET = T("ai_wallet")
DISCOVERED_WEBSITES = T("discovered_websites")
RAW_PAGES = T("raw_pages")
PARSED_PAGES = T("parsed_pages")
COMPANY_PROFILES = T("company_profiles")
OUTREACH_TASKS = T("outreach_tasks")
EMAIL_EVENTS = T("email_events")
MAIL_ACCOUNTS = T("mail_accounts")
ERP_CUSTOMER_CACHE = T("erp_customer_cache")
AI_ANALYSIS_LOGS = T("ai_analysis_logs")
TASKS = T("tasks")
SOURCE_TASKS = T("source_tasks")
APP_USERS = T("app_users")
USER_ACTION_LOGS = T("user_action_logs")
