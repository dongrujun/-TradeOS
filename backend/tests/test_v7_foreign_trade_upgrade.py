import os
os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")

from pathlib import Path

from app.modules.outreach.engine.business_profile_manager import (
    build_business_profile_context,
    load_business_profile,
    save_business_profile,
)
from app.modules.outreach.engine.prompt_builder import build_llm_prompts
from app.services.agent_command_service import _rule_parse_user_command
from app.services.agent_discovery_service import _build_compact_query
from app.services.website_discovery_service import build_google_queries


def _ready_profile() -> dict:
    return {
        "company_name": "Example Machinery Co., Ltd.",
        "brand_name": "Example",
        "website": "https://example.com",
        "country": "China",
        "company_intro": "Manufacturer of filling and packaging equipment.",
        "products": [
            {
                "name": "pharmaceutical filling machine",
                "aliases": ["liquid filling equipment"],
                "applications": ["pharmaceutical production"],
                "strengths": ["custom line integration"],
            }
        ],
        "company_strengths": ["OEM/ODM support"],
        "certifications": ["CE"],
        "proof_points": ["export experience"],
        "target_markets": ["Indonesia"],
        "preferred_buyer_types": ["pharmaceutical manufacturer", "distributor"],
        "excluded_company_types": ["directory"],
        "default_email_language": "English",
        "sender": {
            "name": "Alex Li",
            "title": "International Sales",
            "email": "sales@example.com",
            "whatsapp": "+86 10000000000",
            "phone": "",
        },
    }


def test_business_profile_roundtrip(tmp_path: Path):
    path = tmp_path / "profile.json"
    saved = save_business_profile(_ready_profile(), path=path)
    loaded = load_business_profile(path=path)
    context = build_business_profile_context(loaded)
    assert saved["profile_status"] == "ready"
    assert context["is_configured"] is True
    assert context["product_names"] == ["pharmaceutical filling machine"]
    assert "Alex Li" in context["signature"]


def test_rule_parser_targets_overseas_buyers():
    parsed = _rule_parse_user_command(
        "找印度尼西亚30家制药厂和包装设备经销商，需要独立官网和邮箱"
    )
    assert parsed["country"] == "Indonesia"
    assert parsed["target_countries"] == ["Indonesia"]
    assert parsed["requirements"]["target_count"] == 30
    assert "pharmaceutical manufacturer" in parsed["buyer_types"]
    assert parsed["our_products"] == ["packaging equipment", "packaging machinery"]
    assert "distributor" in parsed["buyer_types"]
    assert "manufacturer" not in parsed["keyword"].lower() or "pharmaceutical manufacturer" in parsed["keyword"].lower()


def test_compact_query_is_buyer_oriented():
    parsed = {
        "our_products": ["pharmaceutical filling machine"],
        "target_countries": ["Indonesia"],
        "buyer_types": ["pharmaceutical manufacturer", "distributor"],
        "search_config": {
            "buyer_role_terms": ["pharmaceutical manufacturer", "distributor"],
            "negative_filter": "-alibaba -directory",
            "start_index": 0,
        },
    }
    query, start_index = _build_compact_query(parsed, "fallback")
    assert query.startswith("Indonesia")
    assert "distributor" in query
    assert "-alibaba" in query
    assert start_index == 0


def test_google_query_expansion_uses_buyer_roles():
    queries = build_google_queries(
        "Indonesia pharmaceutical filling machine distributor importer -alibaba -directory",
        "Indonesia",
    )
    joined = "\n".join(queries).lower()
    assert "distributor importer" in joined
    assert "buyer procurement" in joined
    assert "china supplier" not in joined


def test_outreach_prompt_sells_real_product_not_ai_agent():
    profile = build_business_profile_context(_ready_profile())
    prompts = build_llm_prompts(
        identity={"identity_key": "export_sales_representative", "identity_name": "International Sales"},
        rule={"key": "default", "rule_name": "buyer outreach"},
        knowledge_context={
            "company_name": "PT Pharma Indonesia",
            "industry": "Pharmaceutical manufacturing",
            "country": "Indonesia",
            "website": "https://pharma.example",
            "main_products": "liquid medicine",
            "ai_summary_raw": "Operates pharmaceutical liquid production lines.",
        },
        business_profile=profile,
    )
    combined = prompts["system_prompt"] + prompts["user_prompt"]
    assert "pharmaceutical filling machine" in combined
    assert "外贸AI Agent" not in combined
    assert "外贸AI Agent" not in combined
    assert "Alex Li" in combined
