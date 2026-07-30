from fastapi.testclient import TestClient

from signalpay_api.app import (
    app,
    idempotency_results,
    payment_events,
    payments,
    reset_state,
)


def client() -> TestClient:
    reset_state()
    return TestClient(app)


def auth(token: str = "sp_live_payments_capture") -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_get_payment_returns_contract_shape() -> None:
    response = client().get("/payments/pay_1001", headers=auth("sp_live_payments_reader"))

    assert response.status_code == 200
    assert response.json() == {
        "paymentId": "pay_1001",
        "customerId": "cus_9001",
        "amount": 12500,
        "currency": "USD",
        "status": "authorized",
    }


def test_capture_requires_an_idempotency_key() -> None:
    response = client().post("/payments/pay_1001/capture", headers=auth())

    assert response.status_code == 400
    assert response.json()["detail"] == "Idempotency-Key header is required"


def test_capture_is_idempotent_and_emits_one_event() -> None:
    api = client()
    headers = auth() | {"Idempotency-Key": "cap-pay-1001-001"}

    first = api.post("/payments/pay_1001/capture", headers=headers)
    second = api.post("/payments/pay_1001/capture", headers=headers)

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == second.json()
    assert first.json()["status"] == "captured"
    assert len(payment_events) == 1
    assert payment_events[0]["customerId"] == "cus_9001"
    assert payment_events[0]["type"] == "payment.captured"


def test_capture_rejects_a_new_key_for_a_captured_payment() -> None:
    api = client()
    captured = api.post(
        "/payments/pay_1001/capture",
        headers=auth() | {"Idempotency-Key": "cap-pay-1001-first"},
    )
    assert captured.status_code == 200

    response = api.post(
        "/payments/pay_1001/capture",
        headers=auth() | {"Idempotency-Key": "cap-pay-1001-second"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "payment status captured cannot begin a capture"
    # The first capture stands; the rejected second key adds no event and no result.
    assert payments["pay_1001"]["status"] == "captured"
    assert len(payment_events) == 1
    assert ("capture", "pay_1001", "cap-pay-1001-second") not in idempotency_results


def test_capture_rejects_a_new_key_for_a_pending_payment() -> None:
    response = client().post(
        "/payments/pay_1002/capture",
        headers=auth() | {"Idempotency-Key": "cap-pay-1002-001"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "payment status pending cannot begin a capture"
    assert payments["pay_1002"]["status"] == "pending"
    assert payment_events == []
    assert idempotency_results == {}


def test_capture_requires_capture_scope() -> None:
    response = client().post(
        "/payments/pay_1001/capture",
        headers=auth("sp_live_payments_reader") | {"Idempotency-Key": "cap-denied-001"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "payments:capture scope is required"
    # PAY-002: the scope check must run before any mutation.
    assert payments["pay_1001"]["status"] == "authorized"
    assert payment_events == []
    assert idempotency_results == {}


def test_capture_rejects_other_token_families_before_mutating() -> None:
    response = client().post(
        "/payments/pay_1001/capture",
        headers=auth("sp_live_settlement_reader") | {"Idempotency-Key": "cap-audience-001"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "session token is not valid for audience payments-api"
    # PAY-007: the mutation path needs its own invalid-auth failure coverage.
    assert payments["pay_1001"]["status"] == "authorized"
    assert payment_events == []
    assert idempotency_results == {}


def test_rejects_sessions_for_other_token_families() -> None:
    response = client().get(
        "/payments/pay_1001",
        headers=auth("sp_live_settlement_reader"),
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "session token is not valid for audience payments-api"
