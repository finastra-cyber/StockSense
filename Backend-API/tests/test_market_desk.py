from app.db.models.stock import Stock
from app.db.session import get_db
from tests.test_auth import client
from tests.test_historical import bars


def test_authenticated_paper_trade_round_trip(client, monkeypatch):
    from app.routers import ai
    from app.services import trading_engine
    session = client.app.dependency_overrides[get_db]()
    db = next(session)
    db.add(Stock(symbol="RELIANCE.NS", display_symbol="RELIANCE", company_name="Reliance",
                 exchange="NSE", active=True, is_index=False))
    db.commit()
    session.close()
    monkeypatch.setattr(trading_engine, "fetch_quote", lambda symbol: {"price": 100.0})
    monkeypatch.setattr(ai, "fetch_history", lambda *args: bars(150))
    account = {"username":"Demo", "email":"demo@example.com", "password":"example-password"}
    assert client.post("/api/auth/signUp", json=account).status_code == 200
    start = client.get("/api/portfolio").json()["cash"]
    for side, qty in [("BUY", 3), ("SELL", 1)]:
        response = client.post("/api/trade/order", json={"side":side,"symbol":"RELIANCE","quantity":qty})
        assert response.status_code == 200, response.text
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/portfolio").status_code == 401
    assert client.post("/api/auth/login", json=account).status_code == 200
    portfolio = client.get("/api/portfolio").json()
    assert portfolio["holdings"][0]["qty"] == 2
    assert portfolio["cash"] < start
    assert len(client.get("/api/transactions").json()) == 2
    assert client.get("/api/ai/historical/RELIANCE").json()["evaluated"] > 0


def test_reset_link_is_single_use(client, monkeypatch):
    from app.routers import auth
    sent = {}
    monkeypatch.setattr(auth.settings, "smtp_from", "sender@example.com")
    monkeypatch.setattr(auth.settings, "smtp_host", "fixture")
    monkeypatch.setattr(auth, "_send_reset", lambda email, token: sent.update(token=token))
    account = {"username":"Demo","email":"reset@example.com","password":"first-password"}
    assert client.post("/api/auth/signUp", json=account).status_code == 200
    assert client.post("/api/auth/forgot-password", json=account).status_code == 200
    body = {"token":sent["token"],"new_password":"second-password"}
    assert client.post("/api/auth/reset-password", json=body).status_code == 200
    assert client.post("/api/auth/reset-password", json=body).status_code == 400
    assert client.post("/api/auth/login", json=account).status_code == 400
    account["password"] = body["new_password"]
    assert client.post("/api/auth/login", json=account).status_code == 200
