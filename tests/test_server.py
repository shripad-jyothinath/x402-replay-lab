import json
import urllib.request

from x402_replay_lab.client import LabClient
from x402_replay_lab.gate import Mode, PaymentGate
from x402_replay_lab.server import LabServer

SECRET = b"test-secret"


def test_http_handshake_and_replay():
    gate = PaymentGate(SECRET, "0xmerchant", mode=Mode.BOUND)
    client = LabClient(SECRET, mode=Mode.BOUND)

    with LabServer(gate) as server:
        challenge = client.challenge_for(server.url + "/api/cheap")
        paid = client.pay(server.url + "/api/cheap", challenge=challenge)
        assert paid.status == 200

        replay = client.fetch(server.url + "/api/cheap", paid.header or "")
        assert replay.status == 409
        assert replay.body["code"] == "payment.replayed"


def test_health_endpoint():
    gate = PaymentGate(SECRET, "0xmerchant")
    with LabServer(gate) as server:
        with urllib.request.urlopen(server.url + "/health") as response:
            assert response.status == 200
            assert json.loads(response.read()) == {"ok": True}
