"""GitHub and Google, with pretend answers from them."""

import json
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from conftest import PASSWORD, App, Client, signed_in
from fastapi.testclient import TestClient

from cheesecake.config import settings
from cheesecake.services import oauth

PORTAL = "https://portal.example.org"


class Browser:
    """A browser at the portal, with its cookies."""

    def __init__(self, http: TestClient) -> None:
        self.http = TestClient(
            http.app, base_url=PORTAL, client=("127.0.0.1", 5000), follow_redirects=False,
            headers={"X-Forwarded-Proto": "https", "Origin": PORTAL, "X-Real-IP": "203.0.113.9"},
        )  # fmt: skip
        self.client = Client(self.http)

    def start(self, provider: str = "github", client: Client | None = None) -> dict[str, str]:
        body = {"connect": client is not None}
        answer = (client or self.client).post(f"/oauth/{provider}/start", body)
        assert answer.status_code == 200, answer.text
        return {k: v[0] for k, v in parse_qs(urlsplit(answer.json()["url"]).query).items()}

    def come_back(self, provider: str, state: str, code: str = "code") -> None:
        query = {"state": state, "code": code}
        answer = self.client.get(f"/oauth/{provider}/callback", params=query)
        assert answer.headers["location"] == f"{PORTAL}/#/connected"

    def finish(self) -> Any:
        return self.client.post("/oauth/finish")

    def sign_in(self, provider: str = "github") -> Any:
        self.come_back(provider, self.start(provider)["state"])
        return self.finish()


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """What GitHub and Google answer, and what they were asked."""
    monkeypatch.setattr(settings, "domain", "example.org")
    monkeypatch.setattr(settings, "portal", "portal")
    for name in ("github", "google"):
        monkeypatch.setattr(settings, f"{name}_client_id", f"{name}-id")
        monkeypatch.setattr(settings, f"{name}_client_secret", f"{name}-secret")
    asked: dict[str, Any] = {
        "api.github.com": {"id": 42, "login": "Olga-Codes"},
        "openidconnect.googleapis.com": {"sub": "g-7", "email": "olga@example.com"},
        "calls": [],
    }

    def ask(address: str, headers: dict, form: dict | None = None) -> Any:
        asked["calls"].append((address, headers, form))
        answer = {"access_token": "from-them"} if form else asked[urlsplit(address).hostname]
        if isinstance(answer, Exception):
            raise answer
        return json.loads(json.dumps(answer))

    monkeypatch.setattr(oauth, "_ask", ask)
    return asked


@pytest.fixture
def browser(world: dict, http: TestClient) -> Browser:
    return Browser(http)


def test_only_offered_where_it_works(browser: Browser, anyone: Client) -> None:
    assert browser.client.get("/config").json()["providers"] == ["github", "google"]
    assert anyone.get("/config").json()["providers"] == []
    assert anyone.post("/oauth/github/start", {}).status_code == 400
    assert browser.client.post("/oauth/facebook/start", {}).status_code == 400


def test_a_new_account(browser: Browser, world: dict) -> None:
    query = browser.start()
    assert query["redirect_uri"] == f"{PORTAL}/api/oauth/github/callback"
    assert query["code_challenge_method"] == "S256"
    browser.come_back("github", query["state"])
    first = browser.finish().json()
    assert (first["step"], first["suggestion"]) == ("signup", "olga-codes")
    assert world["calls"][0][2]["code_verifier"] not in str(query)

    body = {"user": "olga", "tenant": "Olga", "ticket": first["ticket"]}
    created = browser.client.post("/signup", body).json()
    olga, app = signed_in(browser.http, created)
    shown = olga.get("/security").json()
    assert shown["has_password"] is False and shown["connected"][0]["name"] == "Olga-Codes"

    again = browser.sign_in().json()
    assert again["step"] == "code", "GitHub does not replace the second step"
    code = {"ticket": again["ticket"], "code": app.code()}
    assert browser.client.post("/login/code", code).status_code == 200
    assert browser.client.post("/login", {"user": "olga", "password": "!"}).status_code == 401
    assert olga.delete("/connected/github").status_code == 409, "the only way in stays"
    assert olga.post("/passwd", {"new": PASSWORD}).status_code == 200
    assert olga.delete("/connected/github").status_code == 200
    assert browser.sign_in().json()["step"] == "signup"


def test_signing_up_needs_more_than_a_made_up_ticket(browser: Browser) -> None:
    body = {"user": "olga", "tenant": "Olga", "ticket": "x"}
    assert browser.client.post("/signup", body).status_code == 401
    first = browser.client.post("/signup", {"user": "olga", "tenant": "Olga"})
    assert first.status_code == 400, "no ticket and no password"


def test_connecting_an_account(browser: Browser, owner: Client) -> None:
    olga = Client(browser.http, owner.headers["Authorization"][7:])
    browser.come_back("google", browser.start("google", olga)["state"])
    assert browser.finish().json()["step"] == "connected"
    assert browser.sign_in("google").json()["step"] == "setup"


def test_an_equal_name_or_email_connects_nothing(browser: Browser, owner: Client) -> None:
    assert browser.sign_in("google").json()["step"] == "signup"


def test_one_account_belongs_to_one_user(browser: Browser, owner: Client, sign_up: Any) -> None:
    olga = Client(browser.http, owner.headers["Authorization"][7:])
    browser.come_back("github", browser.start("github", olga)["state"])
    assert browser.finish().status_code == 200
    stan = Client(browser.http, sign_up("stan").headers["Authorization"][7:])
    browser.come_back("github", browser.start("github", stan)["state"])
    assert browser.finish().status_code == 409


def test_a_link_from_someone_else_does_nothing(browser: Browser, http: TestClient) -> None:
    """The attacker starts a sign-in and sends the victim the way back."""
    state = browser.start()["state"]
    victim = Browser(http)
    victim.come_back("github", state)
    assert victim.finish().status_code == 400
    victim.start()
    victim.come_back("github", state)
    assert victim.finish().status_code == 400


def test_the_way_back_works_once(browser: Browser, world: dict) -> None:
    state = browser.start()["state"]
    browser.come_back("google", state)
    assert world["calls"] == [], "the wrong provider"
    browser.come_back("github", state)
    calls = len(world["calls"])
    browser.come_back("github", state)
    assert len(world["calls"]) == calls
    assert browser.finish().status_code == 200
    assert browser.finish().status_code == 400


def test_when_they_refuse_or_fail(browser: Browser, world: dict) -> None:
    browser.come_back("github", browser.start()["state"], code="")
    assert "did not sign you in" in browser.finish().json()["error"]
    for failure in (OSError("token=secret"), {"message": "Bad credentials"}):
        world["api.github.com"] = failure
        answer = browser.sign_in()
        assert answer.status_code == 400 and "secret" not in answer.text


# ---- cookies at the portal


def test_the_renewal_key_is_out_of_reach_for_scripts(browser: Browser, owner: Client) -> None:
    first = browser.client.post("/login", {"user": "olga", "password": PASSWORD}).json()
    app = App(first["secret"])
    answer = browser.client.post("/login/code", {"ticket": first["ticket"], "code": app.code()})
    assert answer.json()["keys"]["renewal"] == ""
    cookie = answer.headers["set-cookie"]
    for part in ("__Host-ch=", "HttpOnly", "Secure", "SameSite=strict", "Path=/"):
        assert part in cookie
    assert "Domain" not in cookie

    renewed = browser.client.post("/session/renew", {}).json()
    assert renewed["access"] and renewed["renewal"] == ""
    olga = Client(browser.http, renewed["access"])
    assert olga.get("/me").json()["user"] == "olga"
    assert browser.client.get("/me").status_code == 401, "the cookie alone opens nothing"
    assert olga.post("/logout").status_code == 200
    assert browser.client.post("/session/renew", {}).json()["access"] == ""


@pytest.mark.parametrize(
    "headers",
    [{"Origin": "https://evil.example.org"}, {"Origin": "null"},
     {"Sec-Fetch-Site": "same-site"}, {"Sec-Fetch-Site": "cross-site"}],
)  # fmt: skip
def test_apps_on_sister_addresses_cannot_use_the_cookie(browser: Browser, headers: dict) -> None:
    for path in ("/session/renew", "/oauth/finish", "/oauth/github/start"):
        assert browser.client.post(path, {}, headers=headers).status_code == 403, path
