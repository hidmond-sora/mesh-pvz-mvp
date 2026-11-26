import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine import MeshLogisticsEngine
from models_and_math import (
    DEFAULT_CATEGORIES,
    NetworkConfig,
    calc_storage_delta,
    evaluate_category_placement,
)


def test_storage_delta_threshold():
    cfg = NetworkConfig()
    spec = DEFAULT_CATEGORIES["Маленький"]
    d = calc_storage_delta(spec, cfg, old_days=6, add_days=10)
    assert d["seller_storage"] == 64.0
    assert d["pvz_net"] == 25.0
    assert d["is_over_threshold"] is True


def test_category_placement_matches_sheet3():
    cfg = NetworkConfig()
    small = evaluate_category_placement(DEFAULT_CATEGORIES["Маленький"], cfg)
    medium = evaluate_category_placement(DEFAULT_CATEGORIES["Средний"], cfg)
    large = evaluate_category_placement(DEFAULT_CATEGORIES["Крупный"], cfg)

    assert small["recommended"] is True and small["seller_net_benefit_rub"] == 62.0
    assert medium["recommended"] is True and medium["seller_net_benefit_rub"] == 70.7
    assert large["recommended"] is False and large["seller_net_benefit_rub"] == -696.0


def test_five_scenarios_match_excel_kpi():
    expected = {
        1: dict(current_day=1, total_actual_mp_cost=78.0, total_mp_effect_rub=67.0, total_avoided_loss_rub=0.0, total_pvz_balance_rub=17.0, total_seller_fees_rub=20.0, orders_total=1, mesh_orders=1, hub_orders=0),
        2: dict(current_day=1, total_actual_mp_cost=260.0, total_mp_effect_rub=0.0, total_avoided_loss_rub=120.0, total_pvz_balance_rub=0.0, total_seller_fees_rub=0.0, orders_total=1, mesh_orders=0, hub_orders=1),
        3: dict(current_day=1, total_actual_mp_cost=78.0, total_mp_effect_rub=22.0, total_avoided_loss_rub=0.0, total_pvz_balance_rub=-38.0, total_seller_fees_rub=20.0, orders_total=1, mesh_orders=1, hub_orders=0),
        4: dict(current_day=1, total_actual_mp_cost=163.0, total_mp_effect_rub=-18.0, total_avoided_loss_rub=0.0, total_pvz_balance_rub=-33.0, total_seller_fees_rub=20.0, orders_total=1, mesh_orders=1, hub_orders=0),
        5: dict(current_day=11, total_actual_mp_cost=0.0, total_mp_effect_rub=0.0, total_avoided_loss_rub=0.0, total_pvz_balance_rub=1375.0, total_seller_fees_rub=3376.0, orders_total=0, mesh_orders=0, hub_orders=0),
    }
    for sc_num, exp in expected.items():
        eng = MeshLogisticsEngine()
        res = eng.run_scenario(sc_num)
        assert res["ok"] is True
        s = eng.get_summary()
        for k, v in exp.items():
            assert s[k] == v, f"Scenario {sc_num} mismatch on {k}: {s[k]} != {v}"


def test_reroute_guards():
    eng = MeshLogisticsEngine()
    res = eng.run_scenario(4)
    order = res["detail"]["order"]
    assert order.status == "REROUTED"
    assert order.dest_pvz_id == "PVZ-3"
    assert order.dest_pvz_id != order.origin_pvz_id
    # Повторный сбой на REROUTED должен быть запрещён
    again = eng.simulate_logistics_error(order.order_id)
    assert again["ok"] is False
