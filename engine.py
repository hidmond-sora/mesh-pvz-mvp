from typing import Any, Dict, List, Optional, cast

from models_and_math import (
    DEFAULT_CATEGORIES,
    CategorySpec,
    NetworkConfig,
    OrderRecord,
    PVZNode,
    StockItem,
    calc_storage_delta,
    evaluate_category_placement,
    evaluate_order_route,
)


class MeshLogisticsEngine:
    """Движок логистики, остатков, начислений и 5 сценариев для MVP."""

    def __init__(self) -> None:
        self.cfg: NetworkConfig = NetworkConfig()
        self.categories: Dict[str, CategorySpec] = {}
        self.current_day: int = 1
        self.logs: List[str] = []
        self.pvz_nodes: Dict[str, PVZNode] = {}
        self.stocks: Dict[str, StockItem] = {}
        self.orders: List[OrderRecord] = []
        self._order_seq: int = 1
        self._item_seq: int = 4
        self.reset_demo()

    def reset_demo(self) -> None:
        self.cfg = NetworkConfig()
        self.categories = {
            k: CategorySpec(**vars(v)) for k, v in DEFAULT_CATEGORIES.items()
        }
        self.current_day = 1
        self.logs = []

        self.pvz_nodes = {
            "PVZ-1": PVZNode(
                pvz_id="PVZ-1",
                city="Йошкар-Ола",
                name="ПВЗ №1 (Центр, ул. Комсомольская)",
                used_mesh_cells=12,
                balance_rub=0.0,
                is_peak_hour=False,
                is_available=True,
            ),
            "PVZ-2": PVZNode(
                pvz_id="PVZ-2",
                city="Йошкар-Ола",
                name="ПВЗ №2 (Сомбатхей, ул. Воинов-Интернационалистов)",
                used_mesh_cells=6,
                balance_rub=0.0,
                is_peak_hour=False,
                is_available=True,
            ),
            "PVZ-3": PVZNode(
                pvz_id="PVZ-3",
                city="Йошкар-Ола",
                name="ПВЗ №3 (Гомзово, вечерний пик)",
                used_mesh_cells=22,
                balance_rub=0.0,
                is_peak_hour=True,
                is_available=True,
            ),
            "PVZ-KZN": PVZNode(
                pvz_id="PVZ-KZN",
                city="Казань",
                name="ПВЗ Казань (другой город)",
                used_mesh_cells=5,
                balance_rub=0.0,
                is_peak_hour=False,
                is_available=True,
            ),
        }

        self.stocks = {
            "ITM-1": StockItem(
                item_id="ITM-1",
                title="Чехол MagSafe + стекло",
                category="Маленький",
                seller_name="ИП ТехноМир",
                pvz_id="PVZ-1",
                city="Йошкар-Ола",
                qty_total=15,
                qty_reserved=0,
                stored_days=6,
                cells_used=5,
                seller_balance_rub=0.0,
                long_storage_alert=False,
            ),
            "ITM-2": StockItem(
                item_id="ITM-2",
                title="Беспроводные наушники Lite",
                category="Средний",
                seller_name="ООО ЗвукПро",
                pvz_id="PVZ-1",
                city="Йошкар-Ола",
                qty_total=8,
                qty_reserved=0,
                stored_days=9,
                cells_used=4,
                seller_balance_rub=0.0,
                long_storage_alert=False,
            ),
            "ITM-3": StockItem(
                item_id="ITM-3",
                title="Настольный обогреватель XL",
                category="Крупный",
                seller_name="ООО ТеплоДом",
                pvz_id="PVZ-1",
                city="Йошкар-Ола",
                qty_total=3,
                qty_reserved=0,
                stored_days=24,
                cells_used=3,
                seller_balance_rub=0.0,
                long_storage_alert=True,
            ),
        }

        self.orders = []
        self._order_seq = 1
        self._item_seq = len(self.stocks) + 1
        self._log(
            f"Демо-состояние инициализировано (День 1). Лимит ячеек Mesh на ПВЗ: {self.cfg.mesh_quota_cells}."
        )

    def _log(self, message: str) -> None:
        self.logs.insert(0, f"[День {self.current_day}] {message}")

    def get_placement_recommendations(self) -> List[Dict[str, Any]]:
        return [
            evaluate_category_placement(spec, self.cfg)
            for spec in self.categories.values()
        ]

    def accept_stock(
        self,
        title: str,
        category: str,
        seller_name: str,
        pvz_id: str,
        qty: int,
        cells_needed: int = 1,
    ) -> Dict[str, Any]:
        if category not in self.categories:
            return {"ok": False, "error": f"Неизвестная категория: {category}"}
        if pvz_id not in self.pvz_nodes:
            return {"ok": False, "error": f"Неизвестный ПВЗ: {pvz_id}"}
        if qty <= 0 or cells_needed <= 0:
            return {"ok": False, "error": "Количество и ячейки должны быть больше 0"}

        pvz = self.pvz_nodes[pvz_id]
        if pvz.is_peak_hour:
            return {
                "ok": False,
                "error": f"На {pvz.name} сейчас вечерний пик — приёмка/сборка перенесены вне пика",
            }

        quota = self.cfg.mesh_quota_cells
        if pvz.used_mesh_cells + cells_needed > quota:
            return {
                "ok": False,
                "error": (
                    f"Превышена квота ячеек на {pvz.name}: занято {pvz.used_mesh_cells}, "
                    f"запрошено +{cells_needed}, лимит {quota}"
                ),
            }

        pvz.used_mesh_cells += cells_needed
        item_id = f"ITM-{self._item_seq}"
        self._item_seq += 1
        item = StockItem(
            item_id=item_id,
            title=title.strip() or f"Товар {item_id}",
            category=category,
            seller_name=seller_name.strip() or "ИП Продавец",
            pvz_id=pvz_id,
            city=pvz.city,
            qty_total=qty,
            qty_reserved=0,
            stored_days=0,
            cells_used=cells_needed,
            seller_balance_rub=0.0,
            long_storage_alert=False,
        )
        self.stocks[item_id] = item
        self._log(
            f"Принят товар {item_id} («{item.title}», {category}, {qty} шт.) на {pvz.name}, ячеек +{cells_needed}."
        )
        return {"ok": True, "item": item}

    def create_order(
        self,
        item_id: str,
        dest_pvz_id: str,
        qty: int = 1,
        force_hub: bool = False,
    ) -> Dict[str, Any]:
        if item_id not in self.stocks:
            return {"ok": False, "error": f"Товар {item_id} не найден"}
        if dest_pvz_id not in self.pvz_nodes:
            return {"ok": False, "error": f"ПВЗ назначения {dest_pvz_id} не найден"}
        if qty <= 0:
            return {"ok": False, "error": "Количество должно быть больше 0"}

        item = self.stocks[item_id]
        origin_pvz = self.pvz_nodes[item.pvz_id]
        dest_pvz = self.pvz_nodes[dest_pvz_id]
        spec = self.categories[item.category]

        has_stock = item.qty_available >= qty
        eval_res = evaluate_order_route(
            spec=spec,
            cfg=self.cfg,
            origin_pvz=origin_pvz,
            dest_pvz=dest_pvz,
            has_stock=has_stock,
            force_hub=force_hub,
        )

        route_type = str(eval_res["route_type"])
        base_unit = float(eval_res["base_mp_cost"])
        mesh_unit = float(eval_res["mesh_mp_cost"])
        effect_unit = float(eval_res["mp_effect_rub"])
        pvz_unit = float(eval_res["pvz_earned_rub"])
        seller_unit = float(eval_res["seller_fee_rub"])
        eta_hours = int(eval_res["eta_hours"])
        reason = str(eval_res["reason"])

        mp_effect_total = round(effect_unit * qty, 2)
        pvz_earned_total = round(pvz_unit * qty, 2)
        seller_fee_total = round(seller_unit * qty, 2)

        if route_type == "MESH" and has_stock:
            item.qty_reserved += qty
            origin_pvz.balance_rub = round(origin_pvz.balance_rub + pvz_earned_total, 2)
            item.seller_balance_rub = round(item.seller_balance_rub - seller_fee_total, 2)

        order_id = f"ORD-{self._order_seq:03d}"
        self._order_seq += 1

        order = OrderRecord(
            order_id=order_id,
            item_id=item.item_id,
            title=item.title,
            category=item.category,
            qty=qty,
            origin_pvz_id=origin_pvz.pvz_id,
            dest_city=dest_pvz.city,
            dest_pvz_id=dest_pvz.pvz_id,
            route_type=route_type,
            status="CREATED",
            base_mp_cost=round(base_unit * qty, 2),
            mesh_mp_cost=round(mesh_unit * qty, 2),
            mp_effect_rub=mp_effect_total,
            pvz_earned_rub=pvz_earned_total,
            seller_fee_rub=seller_fee_total,
            eta_hours=eta_hours,
            route_reason=reason,
            events=[f"Создан заказ {order_id} ({qty} шт.): маршрут {route_type} ({reason})"],
        )
        self.orders.append(order)
        self._log(
            f"Заказ {order_id} ({item.title}, {qty} шт.): маршрут {route_type}, "
            f"ETA {eta_hours} ч, эффект МП {mp_effect_total:+.2f} ₽, ПВЗ {pvz_earned_total:+.2f} ₽."
        )
        return {"ok": True, "order": order}

    def assemble_and_deliver(self, order_id: str) -> Dict[str, Any]:
        order = self._find_order(order_id)
        if not order:
            return {"ok": False, "error": f"Заказ {order_id} не найден"}
        if order.status == "DELIVERED":
            return {"ok": False, "error": f"Заказ {order_id} уже выдан"}
        if order.status == "RETURNED":
            return {"ok": False, "error": f"Заказ {order_id} уже возвращён — выдача невозможна"}

        item = self.stocks.get(order.item_id)
        if item and order.route_type == "MESH":
            prev_total = item.qty_total
            item.qty_reserved = max(0, item.qty_reserved - order.qty)
            item.qty_total = max(0, item.qty_total - order.qty)
            if prev_total > 0 and item.qty_total == 0:
                pvz = self.pvz_nodes.get(order.origin_pvz_id)
                if pvz:
                    pvz.used_mesh_cells = max(0, pvz.used_mesh_cells - item.cells_used)

        order.status = "DELIVERED"
        order.events.append(f"Заказ собран и выдан покупателю ({order.qty} шт., остатки списаны один раз)")
        self._log(f"Заказ {order_id} ({order.qty} шт.) выдан покупателю.")
        return {"ok": True, "order": order}

    def return_order(self, order_id: str) -> Dict[str, Any]:
        order = self._find_order(order_id)
        if not order:
            return {"ok": False, "error": f"Заказ {order_id} не найден"}
        if order.status == "RETURNED":
            return {"ok": False, "error": f"По заказу {order_id} возврат уже оформлен"}

        item = self.stocks.get(order.item_id)
        if item and order.route_type == "MESH":
            pvz = self.pvz_nodes.get(order.origin_pvz_id)
            if order.status == "DELIVERED":
                was_empty = item.qty_total == 0
                item.qty_total += order.qty
                if was_empty and pvz:
                    pvz.used_mesh_cells += item.cells_used
            elif order.status in ("CREATED", "REROUTED"):
                item.qty_reserved = max(0, item.qty_reserved - order.qty)

            if pvz:
                pvz_adjustment = round((self.cfg.sla_bonus + self.cfg.return_mesh_cost) * order.qty, 2)
                mp_return_cost = round(self.cfg.return_mesh_cost * order.qty, 2)
                pvz.balance_rub = round(pvz.balance_rub - pvz_adjustment, 2)
                order.pvz_earned_rub = round(order.pvz_earned_rub - pvz_adjustment, 2)
                order.mp_effect_rub = round(order.mp_effect_rub - mp_return_cost, 2)

        order.status = "RETURNED"
        order.events.append(f"Оформлен возврат ({order.qty} шт.): остатки восстановлены, начисления пересчитаны")
        self._log(f"Возврат по заказу {order_id} ({order.qty} шт.): остатки и начисления пересчитаны.")
        return {"ok": True, "order": order}

    def _pick_alternative_pvz(self, order: OrderRecord) -> str:
        """Выбирает альтернативный ПВЗ, отличный от исходного и текущего назначения."""
        candidates = [
            p.pvz_id
            for p in self.pvz_nodes.values()
            if p.pvz_id not in (order.origin_pvz_id, order.dest_pvz_id)
            and p.city == order.dest_city
            and p.is_available
        ]
        if candidates:
            return candidates[0]
        fallback = [
            p.pvz_id
            for p in self.pvz_nodes.values()
            if p.pvz_id not in (order.origin_pvz_id, order.dest_pvz_id)
            and p.is_available
        ]
        return fallback[0] if fallback else order.dest_pvz_id

    def simulate_logistics_error(
        self,
        order_id: str,
        new_dest_pvz_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        order = self._find_order(order_id)
        if not order:
            return {"ok": False, "error": f"Заказ {order_id} не найден"}
        if order.status in ("DELIVERED", "RETURNED", "REROUTED"):
            return {
                "ok": False,
                "error": f"Для заказа {order_id} со статусом {order.status} сбой маршрута невозможен",
            }

        old_dest = order.dest_pvz_id
        if (
            not new_dest_pvz_id
            or new_dest_pvz_id in (old_dest, order.origin_pvz_id)
            or new_dest_pvz_id not in self.pvz_nodes
        ):
            new_dest_pvz_id = self._pick_alternative_pvz(order)

        order.dest_pvz_id = new_dest_pvz_id
        order.status = "REROUTED"
        order.eta_hours += 12

        err_cost = round(self.cfg.logistics_error_cost * order.qty, 2)
        if order.route_type == "MESH":
            order.mesh_mp_cost = round(order.mesh_mp_cost + err_cost, 2)
            order.mp_effect_rub = round(order.mp_effect_rub - err_cost, 2)
            pvz = self.pvz_nodes.get(order.origin_pvz_id)
            if pvz:
                fine = round(self.cfg.sla_fine * order.qty, 2)
                pvz.balance_rub = round(pvz.balance_rub - fine, 2)
                order.pvz_earned_rub = round(order.pvz_earned_rub - fine, 2)
        else:
            order.base_mp_cost = round(order.base_mp_cost + err_cost, 2)
            order.mp_effect_rub = round(order.mp_effect_rub - err_cost, 2)

        msg = (
            f"Сбой маршрута {old_dest} → перестроен на {new_dest_pvz_id} "
            f"(+{err_cost:.0f} ₽ к расходам МП, +12 ч"
            + (f", штраф ПВЗ {self.cfg.sla_fine * order.qty:.0f} ₽)" if order.route_type == "MESH" else ")")
        )
        order.events.append(msg)
        self._log(f"Ошибка логистики по {order_id}: {msg}")
        return {"ok": True, "order": order}

    def advance_days(self, days: int = 10) -> Dict[str, Any]:
        days = max(1, int(days))
        self.current_day += days
        alerts: List[str] = []
        total_pvz_storage_net = 0.0
        total_seller_storage = 0.0

        for item in self.stocks.values():
            old_days = item.stored_days
            item.stored_days += days
            spec = self.categories[item.category]
            delta = calc_storage_delta(spec, self.cfg, old_days=old_days, add_days=days)
            item.long_storage_alert = bool(delta["is_over_threshold"])

            if item.qty_total > 0:
                seller_charge = round(float(delta["seller_storage"]) * item.qty_total, 2)
                pvz_net = round(float(delta["pvz_net"]) * item.qty_total, 2)
                item.seller_balance_rub = round(item.seller_balance_rub - seller_charge, 2)
                pvz = self.pvz_nodes.get(item.pvz_id)
                if pvz:
                    pvz.balance_rub = round(pvz.balance_rub + pvz_net, 2)
                total_pvz_storage_net = round(total_pvz_storage_net + pvz_net, 2)
                total_seller_storage = round(total_seller_storage + seller_charge, 2)

            if item.long_storage_alert and item.qty_total > 0:
                alerts.append(f"{item.item_id} («{item.title}», {item.stored_days} дн.)")

        self._log(
            f"Промотано +{days} дн. (день {self.current_day}). "
            f"Хранение: ПВЗ {total_pvz_storage_net:+.2f} ₽, продавцы -{total_seller_storage:.2f} ₽. "
            f"За порогом {self.cfg.storage_threshold_days} дн.: {len(alerts)} поз."
        )
        return {
            "ok": True,
            "current_day": self.current_day,
            "pvz_storage_net_rub": total_pvz_storage_net,
            "seller_storage_rub": total_seller_storage,
            "over_threshold_items": alerts,
        }

    def run_scenario(self, scenario_num: int) -> Dict[str, Any]:
        if scenario_num == 1:
            res = self.create_order("ITM-1", "PVZ-2", qty=1, force_hub=False)
            return {"ok": res["ok"], "scenario": "1. Городской заказ (Mesh)", "detail": res}
        if scenario_num == 2:
            res = self.create_order("ITM-2", "PVZ-KZN", qty=1, force_hub=False)
            return {"ok": res["ok"], "scenario": "2. Хаб и магистраль (Межгород)", "detail": res}
        if scenario_num == 3:
            created = self.create_order("ITM-1", "PVZ-2", qty=1, force_hub=False)
            if not created["ok"]:
                return created
            ord_obj = cast(OrderRecord, created["order"])
            ret = self.return_order(ord_obj.order_id)
            return {"ok": ret["ok"], "scenario": "3. Возврат заказа", "detail": ret}
        if scenario_num == 4:
            created = self.create_order("ITM-1", "PVZ-2", qty=1, force_hub=False)
            if not created["ok"]:
                return created
            ord_obj = cast(OrderRecord, created["order"])
            err = self.simulate_logistics_error(ord_obj.order_id, new_dest_pvz_id="PVZ-3")
            return {"ok": err["ok"], "scenario": "4. Ошибка логистики и перемаршрут", "detail": err}
        if scenario_num == 5:
            adv = self.advance_days(days=10)
            return {"ok": adv["ok"], "scenario": "5. Долгое хранение (+10 дней)", "detail": adv}
        return {"ok": False, "error": "Номер сценария должен быть от 1 до 5"}

    def get_summary(self) -> Dict[str, Any]:
        total_base_cost = round(sum(o.base_mp_cost for o in self.orders), 2)
        total_mesh_cost = round(sum(o.mesh_mp_cost for o in self.orders), 2)
        total_actual_mp_cost = round(
            sum(o.mesh_mp_cost if o.route_type == "MESH" else o.base_mp_cost for o in self.orders),
            2,
        )
        total_avoided_loss = round(
            sum(max(0.0, o.mesh_mp_cost - o.base_mp_cost) for o in self.orders if o.route_type == "HUB"),
            2,
        )
        total_mp_effect = round(sum(o.mp_effect_rub for o in self.orders), 2)
        total_pvz_earned = round(sum(p.balance_rub for p in self.pvz_nodes.values()), 2)
        total_seller_fees = round(sum(abs(s.seller_balance_rub) for s in self.stocks.values()), 2)

        total_seller_saved_return = round(
            sum(
                self.categories[o.category].return_delivery_cost * o.qty
                for o in self.orders
                if o.route_type == "MESH" and o.status != "RETURNED" and o.category in self.categories
            ),
            2,
        )
        total_seller_net_effect = round(total_seller_saved_return - total_seller_fees, 2)

        mesh_count = sum(1 for o in self.orders if o.route_type == "MESH")
        hub_count = sum(1 for o in self.orders if o.route_type == "HUB")

        return {
            "current_day": self.current_day,
            "mesh_quota_cells": self.cfg.mesh_quota_cells,
            "local_leg_cost_per_order": self.cfg.local_leg_cost_per_order,
            "orders_total": len(self.orders),
            "mesh_orders": mesh_count,
            "hub_orders": hub_count,
            "total_base_mp_cost": total_base_cost,
            "total_mesh_mp_cost": total_mesh_cost,
            "total_actual_mp_cost": total_actual_mp_cost,
            "total_avoided_loss_rub": total_avoided_loss,
            "total_mp_effect_rub": total_mp_effect,
            "total_pvz_balance_rub": total_pvz_earned,
            "total_seller_fees_rub": total_seller_fees,
            "total_seller_saved_return_rub": total_seller_saved_return,
            "total_seller_net_effect_rub": total_seller_net_effect,
            "buyer_delivery_price_rub": self.cfg.buyer_delivery_price,
        }
    def _find_order(self, order_id: str) -> Optional[OrderRecord]:
        for o in self.orders:
            if o.order_id == order_id:
                return o
        return None
