"""D73: dsd-web shows a copy of results/b2b_10.json; numbers are never typed in by hand. The web repo cannot see this
repo on its own, so the check that the copy matches the recorded run lives here (dsd-web clone next to this one)."""
import json
import os
from pathlib import Path

from siblings import ROOT


def test_the_web_copy_matches_the_recorded_b2b_run():
    recorded = json.loads((ROOT / "results" / "b2b_10.json").read_text(encoding="utf-8"))
    web = Path(os.getenv("DSD_WEB_DIR") or ROOT.parent / "dsd-web")
    copy = json.loads((web / "src" / "pages" / "b2bExperiment.json").read_text(encoding="utf-8"))
    assert copy["source"] == "results/b2b_10.json"
    assert (copy["seed"], copy["days"]) == (recorded["seed"], recorded["days"])
    assert copy["without"] == recorded["without"]["totals"]
    assert copy["with"] == recorded["with"]["totals"]
    assert copy["offers"] == recorded["with"]["agent_deals"]["summary"]


def test_the_web_copy_matches_every_recorded_day():
    """The per-day rows too (waste and waste value with and without businesses, and each night's offers), which the
    web repo can only check when dsd-platform is cloned next to it."""
    recorded = json.loads((ROOT / "results" / "b2b_10.json").read_text(encoding="utf-8"))
    web = Path(os.getenv("DSD_WEB_DIR") or ROOT.parent / "dsd-web")
    copy = json.loads((web / "src" / "pages" / "b2bExperiment.json").read_text(encoding="utf-8"))
    without = {d["sim_day"]: d for d in recorded["without"]["daily"]}
    with_ = {d["sim_day"]: d for d in recorded["with"]["daily"]}
    assert [d["sim_day"] for d in copy["daily"]] == sorted(with_)
    for day in copy["daily"]:
        n, night = day["sim_day"], recorded["with"]["nights"][str(day["sim_day"])]
        assert (day["wasted_without"], day["wasted_with"]) == (without[n]["units_wasted"], with_[n]["units_wasted"])
        assert (day["waste_value_without"], day["waste_value_with"]) == (without[n]["waste_value"], with_[n]["waste_value"])
        assert (day["offers"], day["bought"], day["ordered"]) == (
            night["offers"], night["taken"] + night["bargained"], night["ordered_value"])
