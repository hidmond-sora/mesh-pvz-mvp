from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class NetworkConfig:
    period_days: int = 30
    storage_threshold_days: int = 10
    long_storage_multiplier: float = 2.0
    pvz_total_cells: int = 100
    pvz_mesh_quota: float = 0.25

    van_cost_per_trip: float = 600.0
    avg_orders_per_van: int = 12
    mesh_city_hours: int = 12

    base_city_cost: float = 145.0
    base_city_hours: int = 36
    base_intercity_cost: float = 260.0
    mesh_intercity_cost: float = 340.0
    base_intercity_hours: int = 72

    buyer_delivery_price: float = 0.0
    sla_bonus: float = 10.0
    sla_fine: float = 50.0
    logistics_error_cost: float = 85.0
    return_mesh_cost: float = 45.0

    @property
    def mesh_quota_cells(self) -> int:
        return int(self.pvz_total_cells * self.pvz_mesh_quota)

    @property
    def local_leg_cost_per_order(self) -> float:
        return round(self.van_cost_per_trip / max(1, self.avg_orders_per_van), 2)


@dataclass
class CategorySpec:
    name: str
    seller_storage_daily: float
    pvz_pay_daily: float
    mp_cost_daily: float
    pvz_cost_daily: float
    return_delivery_cost: float
    sale_prob_30d: float
    avg_sale_days: int
    seller_one_off: float
    pvz_pay_one_off: float
    mp_cost_one_off: float
    pvz_cost_one_off: float
    note: str = ""


DEFAULT_CATEGORIES: Dict[str, CategorySpec] = {
    "Маленький": CategorySpec(
        name="Маленький",
        seller_storage_daily=4.0,
        pvz_pay_daily=2.5,
        mp_cost_daily=0.5,
        pvz_cost_daily=1.5,
        return_delivery_cost=200.0,
        sale_prob_30d=0.75,
        avg_sale_days=6,
        seller_one_off=20.0,
        pvz_pay_one_off=15.0,
        mp_cost_one_off=3.0,
        pvz_cost_one_off=8.0,
        note="Косметика, аксессуары, чехлы",
    ),
    "Средний": CategorySpec(
        name="Средний",
        seller_storage_daily=8.0,
        pvz_pay_daily=5.0,
        mp_cost_daily=1.0,
        pvz_cost_daily=3.0,
        return_delivery_cost=450.0,
        sale_prob_30d=0.65,
        avg_sale_days=9,
        seller_one_off=35.0,
        pvz_pay_one_off=25.0,
        mp_cost_one_off=5.0,
        pvz_cost_one_off=14.0,
        note="Мелкая электроника, бытовые товары",
    ),
    "Крупный": CategorySpec(
        name="Крупный",
        seller_storage_daily=20.0,
        pvz_pay_daily=12.0,
        mp_cost_daily=4.0,
        pvz_cost_daily=8.0,
        return_delivery_cost=800.0,
        sale_prob_30d=0.35,
        avg_sale_days=24,
        seller_one_off=60.0,
        pvz_pay_one_off=35.0,
        mp_cost_one_off=8.0,
        pvz_cost_one_off=25.0,
        note="Крупногабарит / редкий спрос",
    ),
}


@dataclass
class PVZNode:
    pvz_id: str
    city: str
    name: str
    used_mesh_cells: int = 0
    balance_rub: float = 0.0
    is_peak_hour: bool = False
    is_available: bool = True


@dataclass
class StockItem:
    item_id: str
    title: str
    category: str
    seller_name: str
    pvz_id: str
    city: str
    qty_total: int
    qty_reserved: int = 0
    stored_days: int = 0
    cells_used: int = 1
    seller_balance_rub: float = 0.0
    long_storage_alert: bool = False

    @property
    def qty_available(self) -> int:
        return max(0, self.qty_total - self.qty_reserved)


@dataclass
class OrderRecord:
    order_id: str
    item_id: str
    title: str
    category: str
    qty: int
    origin_pvz_id: str
    dest_city: str
    dest_pvz_id: str
    route_type: str
    status: str
    base_mp_cost: float
    mesh_mp_cost: float
    mp_effect_rub: float
    pvz_earned_rub: float
    seller_fee_rub: float
    eta_hours: int
    route_reason: str
    events: List[str] = field(default_factory=list)


def _weighted_storage_days(days: int, cfg: NetworkConfig) -> float:
    normal = min(days, cfg.storage_threshold_days)
    extra = max(0, days - cfg.storage_threshold_days)
    return normal + extra * cfg.long_storage_multiplier


def evaluate_category_placement(spec: CategorySpec, cfg: NetworkConfig) -> Dict[str, Any]:
    """Оценка выгоды размещения категории на полке ПВЗ (Лист 3 Excel-модели)."""
    p = spec.sale_prob_30d
    expected_days = round(p * spec.avg_sale_days + (1.0 - p) * cfg.period_days, 2)
    expected_return_saving = round(p * spec.return_delivery_cost, 2)

    w_sale = _weighted_storage_days(spec.avg_sale_days, cfg)
    w_full = _weighted_storage_days(cfg.period_days, cfg)
    expected_weighted_days = p * w_sale + (1.0 - p) * w_full

    expected_storage_fee = round(spec.seller_storage_daily * expected_weighted_days, 2)
    seller_net_benefit = round(
        expected_return_saving - expected_storage_fee - spec.seller_one_off, 2
    )

    denom = spec.return_delivery_cost + spec.seller_storage_daily * (w_full - w_sale)
    min_sale_prob = (
        round((spec.seller_storage_daily * w_full + spec.seller_one_off) / denom, 4)
        if denom > 0
        else 0.0
    )

    recommended = seller_net_benefit >= 0
    return {
        "category": spec.name,
        "note": spec.note,
        "sale_prob_30d_pct": round(p * 100, 1),
        "avg_sale_days": spec.avg_sale_days,
        "expected_days": expected_days,
        "expected_return_saving_rub": expected_return_saving,
        "expected_storage_fee_rub": expected_storage_fee,
        "seller_net_benefit_rub": seller_net_benefit,
        "min_sale_prob_pct": round(min_sale_prob * 100, 1),
        "recommended": recommended,
        "decision": "Выгодно" if recommended else "Не рекомендовать",
    }


def calc_storage_delta(
    spec: CategorySpec,
    cfg: NetworkConfig,
    old_days: int,
    add_days: int,
) -> Dict[str, Any]:
    """Считает начисления за интервал дней хранения с учётом 2x после порога."""
    old_days = max(0, int(old_days))
    add_days = max(0, int(add_days))
    new_days = old_days + add_days

    normal_days = max(
        0,
        min(new_days, cfg.storage_threshold_days) - min(old_days, cfg.storage_threshold_days),
    )
    extra_days = add_days - normal_days

    seller_storage = (
        spec.seller_storage_daily * normal_days
        + spec.seller_storage_daily * cfg.long_storage_multiplier * extra_days
    )
    pvz_payout = (
        spec.pvz_pay_daily * normal_days
        + spec.pvz_pay_daily * cfg.long_storage_multiplier * extra_days
    )
    pvz_cost = spec.pvz_cost_daily * add_days
    pvz_net = pvz_payout - pvz_cost
    mp_daily_cost = spec.mp_cost_daily * add_days

    return {
        "seller_storage": round(seller_storage, 2),
        "pvz_payout": round(pvz_payout, 2),
        "pvz_net": round(pvz_net, 2),
        "mp_daily_cost": round(mp_daily_cost, 2),
        "is_over_threshold": new_days > cfg.storage_threshold_days,
    }


def evaluate_order_route(
    spec: CategorySpec,
    cfg: NetworkConfig,
    origin_pvz: PVZNode,
    dest_pvz: PVZNode,
    has_stock: bool,
    force_hub: bool = False,
) -> Dict[str, Any]:
    """Сравнивает Mesh (ПВЗ -> ПВЗ) и Базу (Хаб + Магистраль) для одного заказа."""
    is_same_city = origin_pvz.city.strip().lower() == dest_pvz.city.strip().lower()
    base_cost = cfg.base_city_cost if is_same_city else cfg.base_intercity_cost
    base_hours = cfg.base_city_hours if is_same_city else cfg.base_intercity_hours

    pvz_payout = round(spec.pvz_pay_one_off + cfg.sla_bonus, 2)
    local_leg = cfg.local_leg_cost_per_order if is_same_city else cfg.mesh_intercity_cost
    mp_mesh_total = round(pvz_payout + local_leg + spec.mp_cost_one_off, 2)
    potential_mp_effect = round(base_cost - mp_mesh_total, 2)

    pvz_net_profit = round((spec.pvz_pay_one_off - spec.pvz_cost_one_off) + cfg.sla_bonus, 2)
    seller_fee = round(spec.seller_one_off, 2)

    can_use_mesh = (
        not force_hub
        and is_same_city
        and has_stock
        and origin_pvz.is_available
        and dest_pvz.is_available
        and potential_mp_effect >= 0
    )

    if can_use_mesh:
        return {
            "route_type": "MESH",
            "reason": "Прямой маршрут ПВЗ → ПВЗ выгоден и проходит по ограничениям",
            "base_mp_cost": base_cost,
            "mesh_mp_cost": mp_mesh_total,
            "mp_effect_rub": potential_mp_effect,
            "pvz_earned_rub": pvz_net_profit,
            "seller_fee_rub": seller_fee,
            "eta_hours": cfg.mesh_city_hours,
        }

    if force_hub:
        reason = "Выбран маршрут через хаб и магистраль"
    elif not is_same_city:
        reason = f"Межгород: Mesh дороже ({potential_mp_effect:+.2f} ₽) — выбран хаб"
    elif not has_stock:
        reason = "Недостаточно остатка на ПВЗ отправления — заказ уходит через хаб"
    elif not (origin_pvz.is_available and dest_pvz.is_available):
        reason = "Узел маршрута недоступен — переключение на хаб"
    else:
        reason = f"Mesh уходит в минус ({potential_mp_effect:+.2f} ₽) — выбираем хаб"

    return {
        "route_type": "HUB",
        "reason": reason,
        "base_mp_cost": base_cost,
        "mesh_mp_cost": mp_mesh_total,
        "mp_effect_rub": 0.0,
        "pvz_earned_rub": 0.0,
        "seller_fee_rub": 0.0,
        "eta_hours": base_hours,
    }
