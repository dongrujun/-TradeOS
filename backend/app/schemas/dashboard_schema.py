from __future__ import annotations

from typing import List

from pydantic import BaseModel, Field


class DashboardKpiData(BaseModel):
    total_customers: int = 0
    has_email_customers: int = 0
    new_customers_today: int = 0
    total_tasks: int = 0
    draft_tasks: int = 0
    total_sent: int = 0
    today_sent: int = 0
    total_opened: int = 0
    total_replied: int = 0
    open_rate: float = 0.0
    reply_rate: float = 0.0


class DashboardNamedValue(BaseModel):
    name: str
    value: int


class DashboardTrendItem(BaseModel):
    date: str
    value: int


class DashboardFunnelData(BaseModel):
    pool: int = 0
    sent: int = 0
    opened: int = 0
    replied: int = 0


class DashboardOverviewData(BaseModel):
    kpis: DashboardKpiData
    industry_distribution: List[DashboardNamedValue] = Field(default_factory=list)
    province_distribution: List[DashboardNamedValue] = Field(default_factory=list)
    trend_7d: List[DashboardTrendItem] = Field(default_factory=list)
    funnel: DashboardFunnelData


class DashboardOverviewResponse(BaseModel):
    success: bool = True
    data: DashboardOverviewData


class DashboardProvinceDetailData(BaseModel):
    province: str
    city_distribution: List[DashboardNamedValue] = Field(default_factory=list)


class DashboardProvinceDetailResponse(BaseModel):
    success: bool = True
    data: DashboardProvinceDetailData