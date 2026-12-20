import json

import pytest

from business_logic.exceptions import InvalidInputError
from business_logic.formats import FORMAT_REGISTRY, get_format
from business_logic.formats.base import ITournamentFormat, MatchPlan
from business_logic.formats.implementations import (
    BattleRoyalePointsFormat, RoundRobinFormat, SingleEliminationFormat,
)
from business_logic.reports import (
    CsvExporter, IDataExporter, IReportGenerator, JsonExporter, TournamentSummaryReport,
)
from business_logic.scoring.base import ScoreEntry
from business_logic.scoring.strategies import (
    PlacementPointsScoring, RoundScoring, WinLossScoring,
)


# ---------- formats (OCP) ----------
def test_single_elimination_8_players():
    plans = SingleEliminationFormat().generate_matches(list(range(1, 9)))
    assert len(plans) == 7
    assert [p.round_number for p in plans].count(1) == 4


def test_single_elimination_with_byes():
    plans = SingleEliminationFormat().generate_matches(list(range(1, 6)))
    r1 = [p for p in plans if p.round_number == 1]
    assert len(r1) == 4
    assert sum(1 for p in r1 if p.player2_id is None) == 3


def test_single_elimination_links_next_match():
    plans = SingleEliminationFormat().generate_matches([1, 2, 3, 4])
    assert plans[0].next_match_number == 1
    assert plans[1].next_match_number == 1
    assert plans[2].next_match_number is None


def test_single_elimination_needs_two_players():
    with pytest.raises(InvalidInputError):
        SingleEliminationFormat().generate_matches([1])


def test_round_robin_every_pair_once():
    plans = RoundRobinFormat().generate_matches([1, 2, 3, 4, 5])
    pairs = {frozenset((p.player1_id, p.player2_id)) for p in plans}
    assert len(plans) == 10 and len(pairs) == 10


def test_battle_royale_rounds():
    plans = BattleRoyalePointsFormat().generate_matches([1, 2, 3])
    assert [p.round_number for p in plans] == [1, 2, 3]


def test_unknown_format_rejected():
    with pytest.raises(InvalidInputError):
        get_format("swiss")


def test_new_format_added_without_changing_existing_code():
    class DummyFormat(ITournamentFormat):
        name = "dummy"

        def generate_matches(self, participant_ids):
            return [MatchPlan(1, 1, participant_ids[0], participant_ids[1])]

    FORMAT_REGISTRY["dummy"] = DummyFormat
    try:
        assert len(get_format("dummy").generate_matches([1, 2])) == 1
    finally:
        FORMAT_REGISTRY.pop("dummy")


# ---------- scoring (LSP) ----------
def winner_of(strategy, entries):
    points = strategy.compute_points(entries)
    return max(points, key=points.get)


@pytest.mark.parametrize("strategy,entries", [
    (WinLossScoring(), [ScoreEntry(1, 3), ScoreEntry(2, 1)]),
    (RoundScoring(3), [ScoreEntry(1, 2), ScoreEntry(2, 0)]),
    (PlacementPointsScoring(), [ScoreEntry(1, placement=1, kills=2),
                                ScoreEntry(2, placement=2, kills=1)]),
])
def test_lsp_same_caller_works_for_every_strategy(strategy, entries):
    assert winner_of(strategy, entries) == 1


def test_win_loss_tie_rejected():
    with pytest.raises(InvalidInputError):
        WinLossScoring().compute_points([ScoreEntry(1, 2), ScoreEntry(2, 2)])


@pytest.mark.parametrize("s1,s2", [(2, 2), (3, 0), (1, 0), (-1, 2)])
def test_round_score_invalid_for_bo3(s1, s2):
    with pytest.raises(InvalidInputError):
        RoundScoring(3).compute_points([ScoreEntry(1, s1), ScoreEntry(2, s2)])


def test_round_score_even_best_of_rejected():
    with pytest.raises(InvalidInputError):
        RoundScoring(2)


def test_placement_points_with_custom_config():
    s = PlacementPointsScoring({"placement": [10, 5], "per_kill": 2})
    points = s.compute_points([ScoreEntry(1, placement=1, kills=3),
                               ScoreEntry(2, placement=3, kills=1)])
    assert points == {1: 16, 2: 2}


def test_placement_missing_rejected():
    with pytest.raises(InvalidInputError):
        PlacementPointsScoring().compute_points([ScoreEntry(1)])


# ---------- ISP ----------
def test_isp_classes_implement_only_needed_interface():
    assert isinstance(TournamentSummaryReport(), IReportGenerator)
    assert not isinstance(TournamentSummaryReport(), IDataExporter)
    assert isinstance(CsvExporter(), IDataExporter)
    assert not isinstance(CsvExporter(), IReportGenerator)


def test_csv_and_json_export():
    rows = [{"name": "a", "points": 3}]
    assert CsvExporter().export(rows).splitlines() == ["name,points", "a,3"]
    assert json.loads(JsonExporter().export(rows)) == rows


def test_summary_report_text():
    text = TournamentSummaryReport().generate(
        {"name": "Cup", "status": "ongoing", "participants": 4,
         "matches_verified": 1, "matches_total": 3})
    assert "Cup" in text and "1/3" in text