"""Test-only: writes a fake 12-store market around DLF Phase 2 so the page can be driven at no cost.
Run: DEMO_FAKE_LLM=1 python scripts/seed_fake_market.py <db path>. Never used for the demo."""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scan import build_merchant, merchant_view  # noqa: E402
from scoring import score_agent  # noqa: E402
from sources.places import Place  # noqa: E402
from sources.reviews import ReviewStats  # noqa: E402
from sources.visibility import Visibility  # noqa: E402
from sources.website import Catalogue  # noqa: E402
from store import RegistryStore  # noqa: E402

store = RegistryStore(sys.argv[1] if len(sys.argv) > 1 else "data/registry.db")
store.clear_merchants()
vis = Visibility(1900, {f"fake{i}": i + 1 for i in range(8)}, keyword="smartphone store near me")
lp = {"list_price_inr": 74999, "source_url": "https://example.test", "as_of": "2026-11-28"}
names = ["Mobile Hub CyberHub", "Galaxy Phones", "Sangeeta Mobiles", "Pixel Point", "PhoneWale DLF", "Gadget Zone",
         "Croma Mini", "Smart World", "Unicorn Mobiles", "Metro Phones", "Tech Corner", "Ali Mobile Repair"]
for i, n in enumerate(names):
    p = Place(f"fake{i}", n, f"Shop {i + 4}, DLF Phase 2, Gurugram 122002", 28.4950 + (i % 4 - 1.5) * 0.006,
              77.0895 + (i // 4 - 1) * 0.008, [4.6, 4.2, 3.9, 4.4][i % 4], [820, 140, 35, 410][i % 4],
              [24, 8, 2, 12][i % 4], "https://x.test" if i % 3 else None, f"https://maps.google.com/?cid={i}",
              True, i % 5 != 0, "OPERATIONAL")
    rv = None if i == 7 else ReviewStats(40, 3 + i, 12 - i % 6, 0.2 * (i % 5), 4.1, themes=["fast service"] if i % 2 else [])
    cat = Catalogue(found=bool(i % 3), reason=None if i % 3 else "no website on the listing",
                    items=["Pixel 9 Pro 256GB"] if i % 3 else [], price_for_product=73499 if i == 4 else None)
    if i == 11:
        cat = Catalogue(found=True, items=["Screen repair"])
    m = build_merchant(p, "DLF Phase 2, Gurgaon", "smartphone store", "Pixel 9 Pro 256GB",
                       score_agent(p, rv, vis, cat), rv, cat, lp)
    if i == 11:
        m.catalog_items = ["Screen repair", "Back covers"]
    store.save_merchant(m)
now = datetime.now(timezone.utc).isoformat()
store.save_scan("scan-fake", now, {"id": "scan-fake", "created_at": now, "category": "smartphone store",
                "area": "DLF Phase 2, Gurgaon", "box": [28.4770, 77.0690, 28.5130, 77.1100],
                "product": "Pixel 9 Pro 256GB", "found": 13, "live": 12, "failed": 1,
                "visibility": {"keyword": vis.keyword, "monthly_searches": vis.monthly_searches}, "list_price": lp})
print("seeded", len(store.list_merchants()))
