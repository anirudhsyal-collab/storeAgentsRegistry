from sources.places import Place
from sources.reviews import ReviewStats
from sources.visibility import Visibility
from sources.website import Catalogue
from scoring import score_agent, simulate_seller


def rich_place():
    return Place("pid1", "Rich", "A", 28.49, 77.08, 4.7, 650, 40, "https://x", None, True, True, "OPERATIONAL")


def rich_reviews():
    return ReviewStats(count_read=40, newest_days=2, last_90d=18, owner_reply_rate=0.9, avg_rating_read=4.6)


def test_score_full_profile_is_high():
    s = score_agent(rich_place(), rich_reviews(), Visibility(880, {"pid1": 2}),
                    Catalogue(found=True, items=["Pixel"], price_for_product=72000, offers=[{"label": "x"}]))
    assert s["total"] >= 85
    assert set(s["parts"]) == {"profile", "trust", "visibility", "catalogue"}
    assert s["parts"]["profile"]["state"] == "measured"
    assert s["parts"]["visibility"]["state"] == "estimated"
    assert "proxy" in s["parts"]["visibility"]
    assert s["total_basis"] == "all four parts"


def test_score_unknown_parts_not_zero():
    s = score_agent(rich_place(), None, Visibility(None, {}), Catalogue(found=False, reason="website refused the read"))
    assert s["parts"]["trust"]["state"] == "not_scanned" and s["parts"]["trust"]["value"] is None
    assert s["parts"]["visibility"]["state"] == "not_scanned"
    assert s["parts"]["catalogue"]["state"] == "not_scanned"
    assert s["parts"]["catalogue"]["detail"] == "website refused the read"
    assert s["total"] == s["parts"]["profile"]["value"]  # re-weighted over the one known part
    assert s["total_basis"] == "profile only (3 parts not read)"


def test_no_website_is_a_measured_zero():
    s = score_agent(rich_place(), rich_reviews(), Visibility(880, {}), Catalogue(found=False, reason="no website on the listing"))
    assert s["parts"]["catalogue"] == {**s["parts"]["catalogue"], "value": 0, "state": "measured"}
    # not in the top 100 map results is a real (estimated) zero, not unknown
    assert s["parts"]["visibility"]["value"] == 0


def test_simulate_is_deterministic():
    a = simulate_seller("pid1", 72000, 90)
    assert a == simulate_seller("pid1", 72000, 90)
    assert 1 <= a["room_pct"] <= 5
    assert a["floor_price"] == round(72000 * (1 - a["room_pct"] / 100))
    assert 0 <= a["stock_units"] <= 8
    assert a["state"] == "simulated"
    assert simulate_seller("pid1", 72000, 90)["room_pct"] >= simulate_seller("pid1", 72000, 10)["room_pct"]


def test_seller_terms_simulated_and_stable():
    from scoring import simulate_terms
    t = simulate_terms("pid1")
    assert t == simulate_terms("pid1") and t["sealed_box"] is True
    assert set(t) >= {"sealed_box", "gst_invoice", "official_warranty", "mandatory_addons"}


def test_strong_stores_always_give_invoice_and_warranty():
    from scoring import simulate_terms
    ids = [f"p{i}" for i in range(60)]
    assert all(simulate_terms(i, 85)["gst_invoice"] and simulate_terms(i, 85)["official_warranty"] for i in ids)
    assert not all(simulate_terms(i, 30)["gst_invoice"] for i in ids)  # weaker shops vary, so must-haves matter
