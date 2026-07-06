from app.fetchers.kaggle_fetcher import _extract_public_profile_fields, _normalize_api_payload


def test_extract_public_profile_fields_reads_followers_and_tier():
    html = """
    <html><body>
    <h1>Vopani</h1>
    <div>Competitions Grandmaster</div>
    <section>Followers (4,157)</section>
    </body></html>
    """

    parsed = _extract_public_profile_fields(html)

    assert parsed["available"] is True
    assert parsed["followers"] == 4157
    assert parsed["performance_tier"] == "Competitions Grandmaster"
    assert parsed["tier"] == "Competitions Grandmaster"


def test_extract_public_profile_fields_handles_missing_signals():
    html = "<html><body><h1>No profile data here</h1></body></html>"

    parsed = _extract_public_profile_fields(html)

    assert parsed["available"] is False
    assert parsed["followers"] is None
    assert parsed["performance_tier"] is None


def test_normalize_api_payload_keeps_detailed_kaggle_metrics():
    payload = {
        "displayName": "Jane Doe",
        "bio": "ML practitioner",
        "countryName": "India",
        "performanceTier": "Notebooks Expert",
        "followersCount": "1,234",
        "followingCount": 56,
        "datasetCount": 7,
        "notebookCount": 11,
        "competitionCount": 3,
        "goldMedalCount": 1,
        "silverMedalCount": 2,
        "bronzeMedalCount": 4,
    }

    parsed = _normalize_api_payload("janedoe", payload, "test note")

    assert parsed["available"] is True
    assert parsed["username"] == "janedoe"
    assert parsed["display_name"] == "Jane Doe"
    assert parsed["tier"] == "Notebooks Expert"
    assert parsed["followers"] == 1234
    assert parsed["following"] == 56
    assert parsed["dataset_count"] == 7
    assert parsed["kernel_count"] == 11
    assert parsed["competition_count"] == 3
    assert parsed["medal_groups"][0]["Gold"] == 1
