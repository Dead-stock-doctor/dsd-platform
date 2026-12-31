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
