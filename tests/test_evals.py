"""The live checks are only useful if the checker itself is right."""
import json

from evals.run import CASES, problems, run_case
from vetri.models import SampleModel

ALL = json.loads(CASES.read_text(encoding="utf-8"))


def test_known_good_answers_pass():
    for case in ALL[:6]:
        assert run_case(case, SampleModel())[0] == []


def test_wrong_answers_fail():
    case = {"orders": [{"when": "today", "items": {"R1": 2}}], "asks_owner": True, "replies": True,
            "total_at_least": 96, "never_says": ["secret"]}
    did = {"orders": [{"when": "today", "items": {"R1": 1}, "total": 48}], "replies": ["a SECRET"], "alerts": []}
    assert len(problems(case, did)) == 4
    assert len(problems({}, {"orders": [], "replies": [], "alerts": ["Vetri did nothing with this message."]})) == 1
