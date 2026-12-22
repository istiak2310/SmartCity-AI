import pytest

from app.triage import MODEL_VERSION, classify_text


@pytest.mark.parametrize(("title", "description", "expected"), [
    ("Deep pothole", "Cars have to avoid the cracked asphalt.", "Road damage"),
    ("Rubbish accumulation", "Trash bags and litter have filled the bin.", "Garbage or waste"),
    ("Leaking water main", "Clean water is escaping through a broken valve.", "Water leak"),
    ("Rainwater blockage", "The clogged stormwater drain is overflowing.", "Blocked drain"),
    ("Dark residential street", "The streetlight bulb has failed and the lamp is out.", "Broken streetlight"),
])
def test_classifier_on_held_out_examples(title, description, expected):
    result = classify_text(title, description)
    assert result["category"] == expected
    assert 0.60 <= result["score"] <= 1
    assert result["model_version"] == MODEL_VERSION


def test_unrecognized_text_abstains():
    assert classify_text("Lost wallet", "Someone misplaced their keys.")["category"] is None


def test_ambiguous_report_abstains():
    assert classify_text("Help needed", "Please look into this.")["category"] is None


def test_volume_forecast_uses_temporal_holdout():
    from app.insights import forecast_volume
    assert forecast_volume([10] * 27) is None
    assert forecast_volume([0] * 28) is None
    result = forecast_volume([3] * 28)
    assert result["next_week"] == 21
    assert result["holdout_mae"] == 0
    assert result["naive_mae"] == 0
