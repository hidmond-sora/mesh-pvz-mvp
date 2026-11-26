import threading
from dataclasses import asdict
from pathlib import Path
from typing import Optional

from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field
from starlette.responses import FileResponse, JSONResponse
from starlette.staticfiles import StaticFiles

from engine import MeshLogisticsEngine

app = FastAPI(
    title="Mesh-доставка ПВЗ MVP (RWB / ТОП ИИ СТАРТ)",
    version="0.4.0",
    description="Прототип маршрутизации ПВЗ ↔ ПВЗ vs Хаб + Магистраль, учёт остатков, 5 сценариев и расчёт экономики.",
)

engine = MeshLogisticsEngine()
state_lock = threading.Lock()

STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class AcceptStockRequest(BaseModel):
    title: str
    category: str
    seller_name: str
    pvz_id: str
    qty: int = Field(default=5, gt=0)
    cells_needed: int = Field(default=1, gt=0)


class CreateOrderRequest(BaseModel):
    item_id: str
    dest_pvz_id: str
    qty: int = Field(default=1, gt=0)
    force_hub: bool = False


class ReturnOrderRequest(BaseModel):
    order_id: str


class LogisticsErrorRequest(BaseModel):
    order_id: str
    new_dest_pvz_id: Optional[str] = None


class AdvanceDaysRequest(BaseModel):
    days: int = Field(default=10, gt=0)


def _serialize_result(payload: dict) -> JSONResponse:
    status_code = 200 if payload.get("ok", True) else 400
    return JSONResponse(status_code=status_code, content=jsonable_encoder(payload))


@app.get("/")
def index():
    html_file = STATIC_DIR / "index.html"
    if html_file.exists():
        return FileResponse(str(html_file))
    return {"message": "API работает. Откройте /docs для проверки эндпоинтов или добавьте static/index.html."}


@app.get("/api/state")
def get_state():
    with state_lock:
        return {
            "config": asdict(engine.cfg),
            "categories": {k: asdict(v) for k, v in engine.categories.items()},
            "placement_recommendations": engine.get_placement_recommendations(),
            "pvz_nodes": {k: asdict(v) for k, v in engine.pvz_nodes.items()},
            "stocks": {
                k: {**asdict(v), "qty_available": v.qty_available}
                for k, v in engine.stocks.items()
            },
            "orders": [asdict(o) for o in engine.orders],
            "summary": engine.get_summary(),
            "logs": engine.logs[:40],
        }


@app.post("/api/reset")
def reset_demo():
    with state_lock:
        engine.reset_demo()
    return {"ok": True, "message": "Демо-состояние сброшено к исходному виду."}


@app.post("/api/stock/accept")
def accept_stock(req: AcceptStockRequest):
    with state_lock:
        res = engine.accept_stock(
            title=req.title,
            category=req.category,
            seller_name=req.seller_name,
            pvz_id=req.pvz_id,
            qty=req.qty,
            cells_needed=req.cells_needed,
        )
    return _serialize_result(res)


@app.post("/api/orders")
def create_order(req: CreateOrderRequest):
    with state_lock:
        res = engine.create_order(
            item_id=req.item_id,
            dest_pvz_id=req.dest_pvz_id,
            qty=req.qty,
            force_hub=req.force_hub,
        )
    return _serialize_result(res)


@app.post("/api/orders/{order_id}/deliver")
def deliver_order(order_id: str):
    with state_lock:
        res = engine.assemble_and_deliver(order_id=order_id)
    return _serialize_result(res)


@app.post("/api/orders/return")
def return_order(req: ReturnOrderRequest):
    with state_lock:
        res = engine.return_order(order_id=req.order_id)
    return _serialize_result(res)


@app.post("/api/orders/logistics-error")
def logistics_error(req: LogisticsErrorRequest):
    with state_lock:
        res = engine.simulate_logistics_error(
            order_id=req.order_id,
            new_dest_pvz_id=req.new_dest_pvz_id,
        )
    return _serialize_result(res)


@app.post("/api/time/advance")
def advance_time(req: AdvanceDaysRequest):
    with state_lock:
        res = engine.advance_days(days=req.days)
    return _serialize_result(res)


@app.post("/api/scenarios/{scenario_num}")
def run_scenario(scenario_num: int):
    with state_lock:
        res = engine.run_scenario(scenario_num=scenario_num)
    return _serialize_result(res)
