"""Quick checks for hardware list version 65, the budget pole: the bill-of-materials bijection and
cost, PoE port count and input window, the 4G uplink, the 48 V bus and its hardware cutoff, and the
unfitted categories (U27-U36, U56), and the coverage and detection solve on the C385 and the Pi 5
(U37-U41, U49). They load the budget profile whatever site.yaml selects. U42-U48, U50-U55 and U57
are added with the dashboard, candidate and contingency work."""
from _check import check, main, near

import catalog
from tools import coverage as cov

SITE = catalog.load_site(profile="budget")
BOM = catalog.load_bom(65)


# --------------------------------------------------------------------------- bill of materials (U27, U28)

@check("U27", "Version 65 maps one-to-one")
def u27():
    r = catalog.reconcile(SITE, BOM)
    n = len(catalog.bom_mapping(SITE))
    ok = not r["unmodelled"] and not r["unknown"] and n == len(BOM["items"])
    return ok, (f"{n} of {len(BOM['items'])} lines claimed once; unmodelled "
                f"{r['unmodelled'] or 'none'}, unknown {r['unknown'] or 'none'}"), \
        "every version 65 line item is claimed exactly once and no fitted product invents a line"


@check("U28", "Cost reconciles to S$3,941.94")
def u28():
    r = catalog.reconcile(SITE, BOM)
    ok = r["ok"] and near(r["fitted_total_sgd"], 3941.94, 0.005) and near(r["table_gap_sgd"], 242.51, 0.005)
    return ok, (f"catalogue S${r['fitted_total_sgd']:.2f} vs item rows S${r['listed_total_sgd']:.2f} "
                f"(diff {r['total_diff_sgd']:.2f}); printed table S${r['table_total_sgd']:.2f} "
                f"stale by S${r['table_gap_sgd']:.2f}"), \
        "reconciles to S$3,941.94 with every per-line difference zero; the stale S$242.51 table gap is reported"


# --------------------------------------------------------------------------- PoE (U29, U30, U56)

@check("U29", "Four devices on eight ports")
def u29():
    from devices.poe_model import port_count, check as poe_check
    pc = port_count(SITE)
    r = poe_check(SITE)
    ok = pc["ok"] and pc["devices"] == 4 and pc["spare"] == 4 and r["ok"]
    return ok, f"{pc['devices']} PoE devices on {pc['switch_ports']} ports, {pc['spare']} spare; power OK={r['ok']}", \
        "four fitted PoE devices on the eight-port switch, four ports spare, within the power budget"


@check("U30", "A ninth PoE device fails as expected")
def u30():
    from devices.poe_model import port_count
    pc = port_count(SITE, extra=[{"port": 9}])
    return not pc["ok"] and pc["over"] == [9], \
        f"a ninth device: over {pc['over']}, {'; '.join(pc['findings'])}", \
        "a device beyond the switch's eight ports is refused and named"


@check("U56", "Switch input window against the pack swing")
def u56():
    from devices.poe_model import input_window
    iw = input_window(SITE)
    ok = iw["ok"] and iw["cutoff_v_per_cell"] >= 3.0 - 1e-9 and iw["absorption_v_per_cell"] <= 3.5 + 1e-9
    return ok, (f"{iw['cells']} cells: cutoff {iw['cutoff_v']} V ({iw['cutoff_v_per_cell']} V/cell), "
                f"absorption {iw['absorption_v']} V ({iw['absorption_v_per_cell']} V/cell)"), \
        "cutoff >= 48 V and absorption <= 3.50 V/cell keep the bus inside the switch's 48-56 V input window"


# --------------------------------------------------------------------------- 4G uplink (U31, U36)

@check("U31", "4G data over the USB modem")
def u31():
    from tools.network import report
    r = report(SITE, events_per_day=50, clip_mb=1.3, view_hours_per_day=1.0, view_mbps=1.0)
    up = r["uplink"]
    ok = up["device"] == "modem" and near(r["data"]["total_gb"], 15.5, 1.0) and r["within_plan"]
    return ok, f"uplink {up['device']} ({up['id']}); {r['data']['total_gb']:.1f} GB of {r['plan_gb']:.0f} GB plan", \
        "the 4G uplink is the USB modem and the monthly data fits the SIM plan"


@check("U36", "VPN node on the AI box is a single point of failure")
def u36():
    from tools.network import uplink
    up = uplink(SITE)
    return up["spof"] and up["carries_vpn_node"], f"uplink {up['device']}: single point of failure ({up['why']})", \
        "the modem carries the VPN node on the AI box, flagged as a single point of failure"


# --------------------------------------------------------------------------- 48 V bus and cutoff (U32-U35)

@check("U32", "48 V bus continuous load")
def u32():
    from devices.power_model import BudgetPowerConfig
    cfg = BudgetPowerConfig.from_site(SITE)
    ok = 25 <= cfg.base_w <= 40 and cfg.battery_wh == 2560 and cfg.panel_w == 400
    return ok, f"continuous load {cfg.base_w:.1f} W on a {cfg.battery_wh:.0f} Wh pack, {cfg.panel_w:.0f} W of panels", \
        "a continuous bus load between 25 and 40 W on the 2.56 kWh pack and the 400 W array"


@check("U33", "Solar-only overcast days")
def u33():
    from devices.power_model import BudgetPowerConfig, simulate_budget, describe
    r = simulate_budget(BudgetPowerConfig.from_site(SITE), [0.3] * 3)
    ok = r["lowest_pct"] > 10 and r["cutoff_events"] == 0
    return ok, f"lowest charge {describe(r['lowest_pct'])}, cutoff {'fired' if r['cutoff_events'] else 'never'}", \
        "three overcast days stay above 10% on solar alone and the hardware cutoff never fires"


@check("U34", "Hardware cutoff is one event")
def u34():
    from devices.power_model import BudgetPowerConfig, simulate_budget
    r = simulate_budget(BudgetPowerConfig.from_site(SITE), [0.05] * 5)
    cutoffs = [e for _, e in r["events"] if "cutoff" in e]
    return len(cutoffs) == 1, f"deep depletion: {len(cutoffs)} cutoff event(s)", \
        "the hardware cutoff opens the bus in a single step, not the two-stage v11 shutdown"


@check("U35", "No battery monitor fitted")
def u35():
    mon = catalog.fitted(SITE, "monitor")
    return mon == [], f"battery monitor fitted: {[p['id'] for p in mon] or 'none'}", \
        "the budget pole fits no battery-monitor module, reported not assumed"


# --------------------------------------------------------------------------- coverage and detection (U37-U41, U49)

@check("U37", "Ring density on the C385")
def u37():
    r = cov.ring_check(SITE)
    plan = cov.tile_plan(SITE)
    ok = r["ok"] and r["min_ppm"] >= 100.0 - 1e-9 and plan["tiles"]
    return ok, (f"lowest {r['min_ppm']:.1f} px/m on the warning ring, full-resolution tiles "
                f"({plan['count']} of {plan['input_px']} px -> {plan['sustained_fps']:.1f} fps sustained)"), \
        "the C385 holds 100 px/m round the warning ring, with full-resolution tiles to reach it"


@check("U38", "Standoff solved at d = 12.42 m")
def u38():
    cam = SITE["fitted"]["camera"]
    s, d = cov.largest_zone(cam, 100)["fov"]
    placed = float((sum(c ** 2 for c in SITE["camera"]["xy"])) ** 0.5)
    ok = near(s, 12.58, 0.05) and near(d, 12.42, 0.05) and near(placed, d, 0.05) and (s - 8.4) >= 0
    return ok, (f"field-of-view method S {s:.2f} m at d {d:.2f} m; profile places the camera {placed:.2f} m "
                f"out; 8.4 m ring square fits with {s - 8.4:.2f} m margin"), \
        "the standoff is solved to S = 12.58 m at d = 12.42 m and the profile places the camera there"


@check("U39", "Latency from the fitted AI box")
def u39():
    lt = cov.detector_latency(SITE)
    ok = lt["ai_box"] == "raspberry_pi_5_8gb_poe" and lt["raw_fps"] == 12 and near(lt["sustained_fps"], 4.0, 0.1)
    return ok, (f"{lt['ai_box']} at {lt['raw_fps']} fps -> {lt['sustained_fps']:.1f} fps sustained "
                f"across {lt['tiles']} tiles, {lt['frame_ms']:.0f} ms/frame"), \
        "alarm latency is computed from the fitted AI box's detector rate and the profile's tiling"


@check("U40", "Latency against the guide's thresholds")
def u40():
    lt = cov.detector_latency(SITE)
    tr = cov.tracker_margin(SITE)
    ok = lt["meets"] and lt["dwell_s"] == 1.0 and lt["escalate_s"] == 3.0
    return ok, (f"{lt['sustained_fps']:.1f} fps sustained ({lt['raw_fps']} fps raw): {lt['frame_ms']:.0f} ms/frame "
                f"vs {lt['dwell_s']:g} s dwell / {lt['escalate_s']:g} s escalate; worker moves "
                f"{tr['step_px']:.0f} px/frame against a {tr['box_px']:.0f} px box"), \
        "the sustained rate meets the guide's 1 s dwell and 3 s escalate, unchanged for the board"


@check("U41", "Detector rate traced to the Pi 5 specification")
def u41():
    box = SITE["fitted"]["ai_box"]
    name = box["name"]
    ok = box["detector_fps"] == 12 and "no NPU" in name and "no CUDA" in name
    return ok, f"{box['id']}: detector_fps {box['detector_fps']} ({name}); source {box['source']}", \
        "the 12 fps is the Pi 5's own figure with no accelerator fitted, not scaled from another board"


@check("U49", "Height window and default")
def u49():
    h_min, h_max, d_far, d_near = cov.height_window(SITE, 100)
    h = SITE["camera"]["height_m"]
    ok = near(h_min, 3.31, 0.05) and near(h_max, 8.62, 0.05) and h_min <= h <= h_max
    return ok, (f"window {h_min:.2f}-{h_max:.2f} m (D_far {d_far:.2f} m, D_near {d_near:.2f} m), "
                f"default {h:.2f} m inside"), \
        "the height window is 3.31-8.62 m and the profile's 4.00 m default sits inside it"


if __name__ == "__main__":
    main("smoke_budget.py")
