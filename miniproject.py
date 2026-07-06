from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

app = FastAPI(
    title="Team Task Management API",
    description="Hệ thống RESTful API quản lý công việc nhóm nâng cao",
    version="1.0.0",
)

tasks_db: List[Dict[str, Any]] = [
    {
        "id": 1,
        "title": "Thiet ke database Shop AI",
        "description": "Xay dung bang va toi uu index",
        "assignee": "QuyDev",
        "priority": 1,
        "status": "todo",
        "created_at": "2026-07-01T09:00:00Z",
    },
    {
        "id": 2,
        "title": "Code bo API Authen",
        "description": "Trien khai filter verify JWT token",
        "assignee": "FixerQ",
        "priority": 2,
        "status": "done",
        "created_at": "2026-07-01T10:00:00Z",
    },
]


def get_current_iso_timestamp() -> str:
    """Sinh thời gian hiện tại theo chuẩn ISO 8601 kèm hậu tố Z (UTC)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_unified_envelope(
    status_code: int,
    message: str,
    data: Optional[Any] = None,
    error: Optional[str] = None,
    path: str = "/",
) -> Dict[str, Any]:
    """Đóng gói dữ liệu đầu ra tuân thủ nghiêm ngặt Unified Envelope 6 trường."""
    return {
        "statusCode": status_code,
        "message": message,
        "data": data,
        "error": error,
        "timestamp": get_current_iso_timestamp(),
        "path": path,
    }


class TaskCreateSchema(BaseModel):
    title: str = Field(
        ...,
        min_length=3,
        max_length=100,
        description="Tiêu đề công việc từ 3 đến 100 ký tự",
    )
    description: str = Field(
        ..., min_length=1, description="Mô tả không được để trống"
    )
    assignee: str = Field(
        ..., min_length=1, description="Người xử lý không chứa khoảng trắng thừa"
    )
    priority: int = Field(
        ..., ge=1, le=5, description="Độ ưu tiên trong dải từ 1 đến 5"
    )

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs):
        super().__pydantic_init_subclass__(**kwargs)


class TaskStatusUpdateSchema(BaseModel):
    status: str = Field(
        ...,
        pattern="^(todo|in_progress|done)$",
        description="Trạng thái chỉ được nhận một trong các giá trị: todo, in_progress, done",
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
):
    """Bẫy lỗi tự động khi Client vi phạm ràng buộc dữ liệu đầu vào (HTTP 422)."""
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    envelope = build_unified_envelope(
        status_code=status_code,
        message="Lỗi: Dữ liệu đầu vào không hợp lệ hoặc sai định dạng quy định!",
        data=None,
        error="ERR-VAL-422: Validation error at Request Body fields constraint layout.",
        path=request.url.path,
    )
    return JSONResponse(status_code=status_code, content=envelope)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Bẫy các lỗi nghiệp vụ được chủ động bắn ra qua raise HTTPException."""
    error_detail = str(exc.detail)
    envelope = build_unified_envelope(
        status_code=exc.status_code,
        message=error_detail.split(":", 1)[1].strip()
        if ":" in error_detail
        else error_detail,
        data=None,
        error=error_detail if ":" in error_detail else f"ERR-REQS-{exc.status_code}: {error_detail}",
        path=request.url.path,
    )
    return JSONResponse(status_code=exc.status_code, content=envelope)


@app.exception_handler(Exception)
async def global_runtime_exception_handler(request: Request, exc: Exception):
    """Bảo mật OWASP A05: Chặn đứng Stack Trace thô, bọc sạch sẽ lỗi hệ thống (HTTP 500)."""
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    envelope = build_unified_envelope(
        status_code=status_code,
        message="Lỗi hệ thống nghiêm trọng! Vui lòng liên hệ quản trị viên.",
        data=None,
        error=f"ERR-SYS-500: Internal Server Error ({str(exc)})",
        path=request.url.path,
    )
    return JSONResponse(status_code=status_code, content=envelope)


def calculate_team_metrics() -> Tuple[int, int, float]:
    """Duyệt qua danh sách dữ liệu, tính toán số liệu hiệu suất.

    Tuyệt đối không chứa mã FastAPI Response hay HTTPException.
    Return: (tổng_số_công_việc, số_lượng_việc_đã_hoàn_thành, tỷ_lệ_hoàn_thành_phần_trăm)
    """
    total_tasks = len(tasks_db)
    if total_tasks == 0:
        return 0, 0, 0.0

    completed_tasks = sum(1 for task in tasks_db if task["status"] == "done")
    completion_rate_percentage = round((completed_tasks / total_tasks) * 100, 1)

    return total_tasks, completed_tasks, completion_rate_percentage



@app.get("/tasks", status_code=status.HTTP_200_OK)
def get_all_tasks(request: Request, status: Optional[str] = None):
    """Chức năng 1: Xem danh sách công việc hiện có (Hỗ trợ lọc theo trạng thái)."""
    filtered_tasks = tasks_db

    if status:
        filtered_tasks = [
            task for task in tasks_db if task["status"] == status.strip()
        ]

    envelope = build_unified_envelope(
        status_code=status.HTTP_200_OK,
        message="Lấy danh sách công việc thành công!",
        data=filtered_tasks,
        path=request.url.path,
    )
    return envelope


@app.post("/tasks", status_code=status.HTTP_201_CREATED)
def create_task(request: Request, task_in: TaskCreateSchema):
    """Chức năng 2: Tạo mới công việc nhóm (Chặn trùng tiêu đề)."""
    normalized_title = task_in.title.strip()
    for task in tasks_db:
        if task["title"].lower() == normalized_title.lower():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="ERR-TASK-01: Task conflict: Title field duplicates an existing record.",
            )

    max_id = max([task["id"] for task in tasks_db]) if tasks_db else 0
    new_id = max_id + 1

    new_task = {
        "id": new_id,
        "title": normalized_title,
        "description": task_in.description.strip(),
        "assignee": task_in.assignee.strip(),
        "priority": task_in.priority,
        "status": "todo", 
        "created_at": get_current_iso_timestamp(), 
    }

    tasks_db.append(new_task)

    envelope = build_unified_envelope(
        status_code=status.HTTP_201_CREATED,
        message="Khởi tạo công việc mới thành công!",
        data=new_task,
        path=request.url.path,
    )
    return envelope


@app.put("/tasks/{task_id}", status_code=status.HTTP_200_OK)
def update_task_status(
    request: Request, task_id: int, status_in: TaskStatusUpdateSchema
):
    """Chức năng 3: Cập nhật trạng thái tiến độ công việc (Chặn lùi trạng thái)."""
    target_task = None

    for task in tasks_db:
        if task["id"] == task_id:
            target_task = task
            break

    if not target_task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ERR-TASK-03: Task not found: The requested task ID does not exist.",
        )

    if target_task["status"] == "done":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ERR-TASK-04: Operation rejected: Cannot modify status of a completed task.",
        )

    target_task["status"] = status_in.status

    envelope = build_unified_envelope(
        status_code=status.HTTP_200_OK,
        message="Cập nhật tiến độ công việc thành công!",
        data=target_task,
        path=request.url.path,
    )
    return envelope


@app.get("/tasks/analytics/dashboard", status_code=status.HTTP_200_OK)
def get_dashboard_analytics(request: Request):
    """Chức năng 4: Endpoint điều phối nhận dữ liệu Tuple từ hàm tính toán và đóng gói JSON."""
    total_tasks, completed_tasks, completion_rate_percentage = (
        calculate_team_metrics()
    )

    analytics_data = {
        "total_tasks": total_tasks,
        "completed_tasks": completed_tasks,
        "completion_rate_percentage": completion_rate_percentage,
    }

    envelope = build_unified_envelope(
        status_code=status.HTTP_200_OK,
        message="Lấy số liệu thống kê hiệu suất nhóm thành công!",
        data=analytics_data,
        path=request.url.path,
    )
    return envelope