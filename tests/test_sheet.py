import agents
import sheet
from models import MerchantKnowledgeBase


def shop(pid, name, price=69900, score=60):
    return MerchantKnowledgeBase(slug=pid, name=name, zone="Z", address="A", place_id=pid, start_price=price,
                                 price_state="estimated", score={"total": score}, sim={})


SHOPS = [shop("p1", "Croma"), shop("p2", "Unicorn"), shop("p3", "Spice")]


def csv_of(*lines):
    return ("\n".join([",".join(sheet.COLUMNS)] + list(lines))).encode()


def test_template_lists_every_shop_and_reads_back_from_excel_and_csv():
    rows = sheet.template_rows(SHOPS, {}, "iPhone 16 128GB")
    assert [r[1] for r in rows] == ["Croma", "Spice", "Unicorn"] and all(r[3] == "iPhone 16 128GB" for r in rows)
    rows[0][4:7] = [68000, 66000, 3]
    for data, name in ((sheet.to_xlsx(rows), "s.xlsx"), (sheet.to_csv(rows), "s.csv")):
        res = sheet.parse(data, name, SHOPS)
        assert res["rows"] == {"p1": {"name": "Croma", "product": "iPhone 16 128GB", "price_inr": 68000,
                                      "lowest_price_inr": 66000, "units_in_stock": 3}}
        assert res["blank"] == 2 and res["skipped"] == []


def test_each_shop_is_optional_and_bad_rows_are_named_not_guessed():
    res = sheet.parse(csv_of(
        "p1,Croma,A,,\"₹67,500\",,2,yes,yes,yes,no",
        "p2,Unicorn,A,,abc,,,,,,",
        "p3,Spice,A,,60000,62000,,,,,",
        "zz,Ghost,A,,60000,,,,,,",
        "p1,Croma,A,,1,,,,,,"), "x.csv", SHOPS)
    assert res["rows"]["p1"]["price_inr"] == 67500 and res["rows"]["p1"]["terms"]["mandatory_addons"] is False
    reasons = {s["name"]: s["reason"] for s in res["skipped"]}
    assert "whole number" in reasons["Unicorn"] and "above the price" in reasons["Spice"]
    assert "not on the scanned street" in reasons["Ghost"] and "twice" in reasons["Croma"]


def test_a_foreign_sheet_is_refused_plainly():
    import pytest
    with pytest.raises(ValueError, match="shop_id"):
        sheet.parse(b"name,price\nx,1\n", "x.csv", SHOPS)


def test_a_row_for_another_product_does_not_apply():
    given = {"p1": {"product": "Galaxy S24", "price_inr": 70000}, "p2": {"product": "", "units_in_stock": 0}}
    assert sheet.row_for(given, SHOPS[0], "iPhone 16 128GB") is None
    assert sheet.row_for(given, SHOPS[1], "iPhone 16 128GB") == given["p2"]


def test_seller_uses_your_figures_over_the_simulated_ones():
    row = {"product": "iPhone 16 128GB", "price_inr": 68000, "lowest_price_inr": 66000, "units_in_stock": 2,
           "terms": {"mandatory_addons": True}}
    view = agents.run_view(SHOPS[0], "ctx-1", {"product": "iPhone 16 128GB", "list_price_inr": 69900}, given=row)
    assert view.start_price == 68000 and view.price_state == "provided"
    assert view.sim["floor_price"] == 66000 and view.sim["stock_units"] == 2
    assert view.sim["terms"]["mandatory_addons"] is True and "gst_invoice" in view.sim["terms"]   # unfilled terms stay simulated
    assert agents._private_brief(view)["price_basis"].startswith("our own price")
