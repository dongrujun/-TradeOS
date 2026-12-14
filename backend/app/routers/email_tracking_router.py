"""
[FILE ROLE NOTE] 邮件追踪路由
功能: 负责像素打开追踪、open 事件写入等逻辑。邮件“已打开几次/首次打开/最后打开”依赖它。
调用方: 邮件 tracking pixel、任务事件时间轴
依赖: 依赖 trade_email_events、trade_outreach_tasks
删除建议: 不能删；打开追踪会失效
"""
import base64
import json

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db

router = APIRouter(tags=["email-tracking"])

TRANSPARENT_GIF = base64.b64decode(
    "R0lGODlhAQABAPAAAAAAAAAAACH5BAEAAAAALAAAAAABAAEAAAICRAEAOw=="
)


@router.get("/api/email/track/open/{token}")
def track_email_open(
    token: str,
    request: Request,
    db: Session = Depends(get_db),
) -> Response:
    try:
        row = db.execute(
            text(
                """
                SELECT TOP 1
                    id,
                    customer_id,
                    COALESCE(open_count, 0) AS open_count
                FROM trade_outreach_tasks
                WHERE open_track_token = :token
                
                """
            ),
            {"token": token},
        ).mappings().first()

        if row:
            task_id = int(row["id"])
            customer_id = row["customer_id"]

            db.execute(
                text(
                    """
                    UPDATE trade_outreach_tasks
                    SET
                        open_count = COALESCE(open_count, 0) + 1,
                        read_status = 'opened',
                        read_at = COALESCE(read_at, GETDATE()),
                        first_opened_at = COALESCE(first_opened_at, GETDATE()),
                        last_opened_at = GETDATE(),
                        updated_at = GETDATE()
                    WHERE id = :task_id
                    """
                ),
                {"task_id": task_id},
            )

            raw_payload = {
                "token": token,
                "user_agent": request.headers.get("user-agent", ""),
                "ip": request.client.host if request.client else "",
                "referer": request.headers.get("referer", ""),
            }

            db.execute(
                text(
                    """
                    INSERT INTO trade_email_events (
                        outreach_task_id,
                        customer_id,
                        event_type,
                        event_value,
                        event_source,
                        event_time,
                        raw_payload,
                        created_at
                    ) VALUES (
                        :outreach_task_id,
                        :customer_id,
                        'opened',
                        :event_value,
                        'tracking_pixel',
                        GETDATE(),
                        :raw_payload,
                        GETDATE()
                    )
                    """
                ),
                {
                    "outreach_task_id": task_id,
                    "customer_id": customer_id,
                    "event_value": token,
                    "raw_payload": json.dumps(raw_payload, ensure_ascii=False),
                },
            )

            db.commit()

    except Exception:
        try:
            db.rollback()
        except Exception:
            pass

    return Response(
        content=TRANSPARENT_GIF,
        media_type="image/gif",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )