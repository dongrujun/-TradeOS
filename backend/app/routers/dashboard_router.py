"""
[FILE ROLE NOTE] 仪表盘路由
功能: 负责首页/仪表盘统计接口。KPI 卡片、概览数据、近期任务等通常从这里出来。
调用方: 首页仪表盘与统计卡片
依赖: 调用 dashboard_service
删除建议: 不建议删；首页统计会缺失
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.dashboard_schema import (
    DashboardOverviewResponse,
    DashboardProvinceDetailResponse,
)
from app.services.dashboard_service import DashboardService

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/overview", response_model=DashboardOverviewResponse)
def get_dashboard_overview(
    db: Session = Depends(get_db),
) -> DashboardOverviewResponse:
    try:
        data = DashboardService.get_overview(db)
        return DashboardOverviewResponse(success=True, data=data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"加载仪表盘数据失败: {str(e)}")


@router.get("/province-detail", response_model=DashboardProvinceDetailResponse)
def get_dashboard_province_detail(
    province: str = Query(...),
    db: Session = Depends(get_db),
) -> DashboardProvinceDetailResponse:
    try:
        data = DashboardService.get_province_city_detail(db, province=province)
        return DashboardProvinceDetailResponse(success=True, data=data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"加载省份城市明细失败: {str(e)}")

@router.get("/funnel-detail")
def get_dashboard_funnel_detail(
    stage: str = Query("opened"),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    try:
        data = DashboardService.get_funnel_detail(
            db=db,
            stage=stage,
            date_from=date_from,
            date_to=date_to,
            page=page,
            page_size=page_size,
        )
        return {"success": True, "data": data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"加载漏斗客户明细失败: {str(e)}")
