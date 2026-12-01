"""The page keeps every piece the journeys stand on: a careless edit that drops one fails here, not on a person's screen."""
import pathlib
import re

PAGE = pathlib.Path(__file__).resolve().parent.parent.joinpath("static", "proto", "index.html").read_text()
DEFINED = set(re.findall(r"(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(", PAGE)) | set(re.findall(r"(?:const|let)\s+([A-Za-z_$][\w$]*)\s*=", PAGE))


def test_every_function_the_journeys_call_is_defined():
    need = ["go", "play", "suggest", "lookup", "pickPlace", "findPlace", "setPlace", "moveBox", "setBox", "liveRun", "flyRun", "flySuggest", "shopRun", "renderShop",
            "shopIntro", "renderFlight", "idCard", "mandate", "cameBack", "hearAll", "agentMarkets", "setMine", "keep", "needYes"]
    assert [n for n in need if n not in DEFINED] == []


def test_typing_and_picking_a_place_are_wired():
    assert 'e.target.id !== "placeQ"' in PAGE and "suggest(q)" in PAGE                    # typing asks for suggestions
    assert "[data-sugg]" in PAGE and "pickPlace(SUGG[" in PAGE                             # a tap on a suggestion picks it
    assert "/api/places/search" in PAGE and "/api/places/name" in PAGE and "nominatim.openstreetmap.org" not in PAGE   # only our server asks the map service
