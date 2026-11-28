"""The official a2a-sdk client completes a payment turn against a hosted business agent (no model call)."""
import httpx
from google.protobuf import json_format, struct_pb2

import mandates
import main
from models import MerchantKnowledgeBase
from store import RegistryStore


async def test_official_sdk_payment_turn(monkeypatch, tmp_path):
    from a2a.client import ClientConfig, create_client
    from a2a.types import a2a_pb2 as p

    monkeypatch.setattr(mandates, "KEY_PATH", tmp_path / "k.key")
    monkeypatch.setattr(main, "store", RegistryStore(str(tmp_path / "t.db")))
    main.store.save_merchant(MerchantKnowledgeBase(
        slug="s1", name="Store 1", zone="Z", address="A", start_price=72000, price_state="estimated",
        sim={"stock_units": 3, "room_pct": 4, "floor_price": 69120, "state": "simulated"}, stock_units=3))
    http = httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://test")
    client = await create_client("http://test/agents/s1", client_config=ClientConfig(streaming=False, httpx_client=http))
    m = mandates.sign("PaymentMandate", {"merchant_slug": "s1", "amount_inr": 70000, "method": "Demo card"})
    data = struct_pb2.Value()
    json_format.ParseDict({"ap2MandateType": "PaymentMandate", "mandate": m}, data)
    msg = p.Message(message_id="m1", role=p.ROLE_USER, parts=[p.Part(text="pay"), p.Part(data=data)])
    tasks = [ev.task async for ev in client.send_message(p.SendMessageRequest(message=msg)) if ev.HasField("task")]
    assert p.TaskState.Name(tasks[0].status.state) == "TASK_STATE_COMPLETED"
    art = json_format.MessageToDict(tasks[0].artifacts[0].parts[0].data)
    assert art["order_confirmed"] is True and art["remaining_stock_units"] == 2
    assert main.store.get_merchant("s1").stock_units == 2
