"""device_sim.py builds readings in the shape the firmware sends (backend/functions/src/lib/payload.ts)."""
import random

import device_sim


def test_pms5003t_reading_has_four_bins_and_temperature_humidity_in_range():
    rng = random.Random(3)
    temps = []
    for k in range(48):  # a simulated day, every 30 min
        r = device_sim.reading(1_795_000_000 + k * 1800, 9, rng, model="pms5003t")
        assert len(r["counts"]) == 4
        assert -40 <= r["temp_c"] <= 85
        assert 0 <= r["rh"] <= 100
        assert round(r["temp_c"], 1) == r["temp_c"] and round(r["rh"], 1) == r["rh"]
        temps.append(r["temp_c"])
    assert min(temps) < 0 < max(temps)  # cold nights exercise negative temp_c


def test_plain_pms5003_reading_has_six_bins_and_null_climate():
    r = device_sim.reading(1_795_000_000, 9, random.Random(1), model="pms5003")
    assert len(r["counts"]) == 6
    assert r["temp_c"] is None and r["rh"] is None


def test_default_model_is_what_v1_kits_ship():
    assert device_sim.PMS_MODELS[0] == "pms5003t"
    r = device_sim.reading(1_795_000_000, 9, random.Random(1))
    assert len(r["counts"]) == 4 and r["temp_c"] is not None
