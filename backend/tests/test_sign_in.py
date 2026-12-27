"""The second step, sessions and API tokens, mostly from the side of someone who wants in."""

import base64
import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, tzinfo

import jwt
import pytest
from conftest import PASSWORD, App, Client, SignUp, signed_in, terminal
from fastapi.testclient import TestClient

from cheesecake import keys, security
from cheesecake.config import settings
from cheesecake.database import database, value
from cheesecake.services import sessions, two_step

LOGIN = {"user": "olga", "password": PASSWORD}


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> "Clock":
    return Clock(monkeypatch)


class Clock:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.moved, real = 0.0, time.time
        monkeypatch.setattr(time, "time", lambda: real() + self.moved)

        class Datetime(datetime):  # PyJWT looks at this clock
            @classmethod
            def now(cls, tz: tzinfo | None = None) -> datetime:
                return datetime.fromtimestamp(time.time(), tz)

        monkeypatch.setattr(jwt.api_jwt, "datetime", Datetime)

    def forward(self, seconds: float) -> None:
        self.moved += seconds


def setup(client: Client) -> tuple[Client, App, dict]:
    """Olga signs in with a password and sets up her app. Also returns her keys."""
    first = client.post("/login", LOGIN).json()
    assert first["step"] == "setup"
    app = App(first["secret"])
    done = client.post("/login/code", {"ticket": first["ticket"], "code": app.code()}).json()
    return Client(client.http, done["keys"]["access"], "olga"), app, done


def renew(client: Client, key: str, **headers: str) -> dict:
    answer = client.post("/session/renew", {"renewal": key}, headers=headers)
    return {"status": answer.status_code, **answer.json()}


# ---- the second step


@pytest.mark.parametrize(
    ("at", "code"),
    [(59, "287082"), (1111111109, "081804"), (1111111111, "050471"), (1234567890, "005924"),
     (2000000000, "279037"), (20000000000, "353130")],
)  # fmt: skip
def test_codes_match_the_standard(at: int, code: str) -> None:
    """The examples of RFC 6238, appendix B."""
    assert two_step.code_at(b"12345678901234567890", at // 30) == code


def test_a_password_alone_is_not_enough(anyone: Client, owner: Client) -> None:
    first = anyone.post("/login", LOGIN).json()
    assert "keys" not in first and "token" not in first
    assert Client(anyone.http, first["ticket"]).get("/me").status_code == 401
    wrong = anyone.post("/login/code", {"ticket": first["ticket"], "code": "000000"})
    assert wrong.status_code == 403
    assert anyone.post("/login", LOGIN).json()["step"] == "setup", "nothing was saved"


def test_a_code_works_once(anyone: Client, owner: Client) -> None:
    _, app, _ = setup(anyone)
    first = anyone.post("/login", LOGIN).json()
    assert first["step"] == "code" and first["secret"] == ""
    code = {"ticket": first["ticket"], "code": app.code()}
    assert anyone.post("/login/code", code).status_code == 200
    assert anyone.post("/login/code", code).status_code == 403


def test_an_older_code_does_not_work_after_a_newer_one(anyone: Client, owner: Client) -> None:
    _, app, _ = setup(anyone)
    older, newer = app.code(), app.code()
    ticket = anyone.post("/login", LOGIN).json()["ticket"]
    assert anyone.post("/login/code", {"ticket": ticket, "code": newer}).status_code == 200
    assert anyone.post("/login/code", {"ticket": ticket, "code": older}).status_code == 403


def test_guessing_codes_is_slowed_down(anyone: Client, owner: Client) -> None:
    _, app, _ = setup(anyone)
    ticket = anyone.post("/login", LOGIN).json()["ticket"]
    guesses = [
        anyone.post("/login/code", {"ticket": ticket, "code": "12345x"}).status_code
        for _ in range(11)
    ]
    assert guesses == [403] * 10 + [429]
    right = anyone.post("/login/code", {"ticket": ticket, "code": app.code()})
    assert right.status_code == 429, "not even the right one now"


def test_tickets_cannot_be_bent(anyone: Client, owner: Client, clock: Clock) -> None:
    _, app, done = setup(anyone)
    ticket = anyone.post("/login", LOGIN).json()["ticket"]

    def status(changed: str) -> int:
        body = {"ticket": changed, "code": app.code()}
        return anyone.post("/login/code", body).status_code

    claims = jwt.decode(ticket, options={"verify_signature": False})
    assert status(jwt.encode({**claims, "sub": "chef"}, "guess" * 8, "HS256")) == 401
    assert status(jwt.encode(claims, None, "none")) == 401
    assert status(done["keys"]["access"]) == 401, "an access key is not a ticket"
    clock.forward(601)
    assert status(ticket) == 401


def test_a_new_password_makes_open_tickets_useless(anyone: Client, owner: Client) -> None:
    olga, app, _ = setup(anyone)
    ticket = anyone.post("/login", LOGIN).json()["ticket"]
    olga.post("/passwd", {"old": PASSWORD, "new": "another-password"})
    late = anyone.post("/login/code", {"ticket": ticket, "code": app.code()})
    assert late.status_code == 401


def test_the_setup_cannot_be_done_twice(anyone: Client, owner: Client) -> None:
    """A thief with the password must not replace the app that is already there."""
    thief = anyone.post("/login", LOGIN).json()
    setup(anyone)
    code = App(thief["secret"]).code()
    answer = anyone.post("/login/code", {"ticket": thief["ticket"], "code": code})
    assert answer.status_code == 401


def test_recovery_codes(anyone: Client, owner: Client) -> None:
    olga, _, done = setup(anyone)
    codes = done["recovery_codes"]
    assert len(set(codes)) == 10
    ticket = anyone.post("/login", LOGIN).json()["ticket"]
    typed = {"ticket": ticket, "code": f" {codes[0].lower()} "}
    assert anyone.post("/login/code", typed).status_code == 200
    assert anyone.post("/login/code", typed).status_code == 403
    assert olga.get("/security").json()["recovery_left"] == 9
    new = olga.post("/recovery-codes").json()["codes"]
    old = anyone.post("/login/code", {"ticket": ticket, "code": codes[1]})
    assert old.status_code == 403, "new codes replace the old ones"
    assert anyone.post("/login/code", {"ticket": ticket, "code": new[0]}).status_code == 200


def test_replacing_the_app(anyone: Client, owner: Client, sign_up: SignUp) -> None:
    olga, old, _ = setup(anyone)
    start = olga.post("/two-step/start").json()
    other = sign_up("stan").post("/two-step", {"ticket": start["ticket"], "code": "000000"})
    assert other.status_code == 403
    assert olga.post("/two-step", {"ticket": start["ticket"], "code": "000000"}).status_code == 403
    ticket = anyone.post("/login", LOGIN).json()["ticket"]
    still = anyone.post("/login/code", {"ticket": ticket, "code": old.code()})
    assert still.status_code == 200, "the old app works until the new one does"
    new = App(start["secret"])
    replaced = olga.post("/two-step", {"ticket": start["ticket"], "code": new.code()})
    assert len(replaced.json()["codes"]) == 10
    assert anyone.post("/login/code", {"ticket": ticket, "code": old.code()}).status_code == 403
    assert anyone.post("/login/code", {"ticket": ticket, "code": new.code()}).status_code == 200


# ---- sessions


def test_access_keys_run_out_and_are_renewed(anyone: Client, owner: Client, clock: Clock) -> None:
    olga, _, done = setup(anyone)
    clock.forward(601)
    assert olga.get("/me").status_code == 401
    fresh = renew(anyone, done["keys"]["renewal"])
    assert Client(anyone.http, fresh["access"]).get("/me").status_code == 200
    assert fresh["renewal"] != done["keys"]["renewal"]


def test_a_stolen_renewal_key_ends_the_session(anyone: Client, owner: Client, clock: Clock) -> None:
    _, _, done = setup(anyone)
    old = done["keys"]["renewal"]
    thief = renew(anyone, old)
    assert renew(anyone, old)["renewal"] == thief["renewal"], "a second tab gets the same answer"
    clock.forward(61)
    assert renew(anyone, old)["status"] == 401
    assert renew(anyone, thief["renewal"])["status"] == 401
    assert Client(anyone.http, thief["access"]).get("/me").status_code == 401, "at once"
    texts = [e["text"] for e in owner.get("/security").json()["events"]]
    assert any("old key was used again" in text for text in texts)


def test_renewal_keys_cannot_be_made_up(anyone: Client, owner: Client) -> None:
    _, _, done = setup(anyone)
    session, turn, proof = done["keys"]["renewal"].split(".")
    for guess in (
        f"{session}.2.{proof}", f"{session}.0.{proof}", f"{session}.{turn}.", f"{session}.²." ,
        f"{session}.-1.{proof}", "x", "..", f"{session}.{turn}.{'0' * 64}",
    ):  # fmt: skip
        assert renew(anyone, guess)["status"] == 401
    assert renew(anyone, done["keys"]["renewal"])["status"] == 200, "guesses do no harm"
    assert renew(anyone, "") == {"status": 200, "access": "", "renewal": "", "seconds": 0}


def test_idle_and_old_sessions_end(anyone: Client, owner: Client, clock: Clock) -> None:
    _, _, done = setup(anyone)
    key = done["keys"]["renewal"]
    for _ in range(5):
        clock.forward(6 * 86400 - 10)
        answer = renew(anyone, key)
        key = answer.get("renewal", "")
    assert answer["status"] == 200
    clock.forward(100)
    assert renew(anyone, key)["status"] == 401, "30 days, however busy"

    other = Client(anyone.http)
    ticket = other.post("/login", LOGIN).json()["ticket"]
    with database() as db:
        code = two_step.new_recovery_codes(db, "olga")[0]
    key = other.post("/login/code", {"ticket": ticket, "code": code}).json()["keys"]["renewal"]
    clock.forward(7 * 86400 + 10)
    assert renew(anyone, key)["status"] == 401
    sessions.forget_old()
    with database() as db:
        assert value(db, "SELECT count(*) FROM sessions") == 0


def test_bent_access_keys(anyone: Client, owner: Client, admin_client: Client) -> None:
    _, _, done = setup(anyone)
    access = done["keys"]["access"]
    claims = jwt.decode(access, options={"verify_signature": False})
    assert set(claims) == {"sub", "sid", "iss", "aud", "iat", "exp"}, "no roles in there"
    forged = [
        jwt.encode({**claims, "sub": "chef"}, "x" * 32, "HS256"),
        jwt.encode(claims, None, "none"),
        access[:-4] + "AAAA",
        jwt.encode({**claims, "aud": "ticket"}, keys.derive("jwt", "access"), "HS256"),
        jwt.encode({k: v for k, v in claims.items() if k != "exp"},
                   keys.derive("jwt", "access"), "HS256"),
    ]  # fmt: skip
    assert [Client(anyone.http, t).get("/me").status_code for t in forged] == [401] * 5


def test_ending_sessions(anyone: Client, owner: Client, sign_up: SignUp) -> None:
    olga, _, _ = setup(anyone)
    listed = olga.get("/security").json()["sessions"]
    assert [(s["kind"], s["current"]) for s in listed] == [("browser", True), ("terminal", False)]
    laptop = listed[1]["id"]
    assert sign_up("stan").delete(f"/sessions/{laptop}").status_code == 404
    assert owner.get("/me").status_code == 200
    assert olga.delete(f"/sessions/{laptop}").status_code == 200
    assert owner.get("/me").status_code == 401
    again = Client(anyone.http, terminal("olga"))
    assert olga.post("/sessions/end-others").status_code == 200
    assert again.get("/me").status_code == 401 and olga.get("/me").status_code == 200


def test_risky_changes_need_a_fresh_code(
    anyone: Client, owner: Client, clock: Clock, admin_client: Client
) -> None:
    olga, app, done = setup(anyone)
    device = anyone.post("/device", {"host": "x"}).json()["code"]
    clock.forward(599)
    renewed = renew(anyone, done["keys"]["renewal"])
    clock.forward(2)
    olga = Client(anyone.http, renewed["access"], "olga")
    changes = [
        ("POST", "/token", {"name": "ci", "tenant": "olga"}),
        ("POST", "/passwd", {"old": PASSWORD, "new": "y" * 12}),
        ("POST", "/two-step/start", None), ("POST", "/recovery-codes", None),
        ("POST", "/two-step", {"ticket": "", "code": ""}), ("DELETE", "/connected/github", None),
        ("POST", f"/device/{device}/approve", None),
    ]  # fmt: skip
    for method, path, body in changes:
        answer = olga.request(method, path, json=body)
        assert (answer.status_code, answer.json().get("needs_code")) == (403, True), path
    assert olga.post("/session/confirm", {"code": "000000"}).status_code == 403
    assert olga.post("/session/confirm", {"code": app.code()}).status_code == 200
    assert olga.post("/token", {"name": "ci", "tenant": "olga"}).status_code == 200

    admin = [
        ("POST", "/users", {"name": "newbie"}), ("DELETE", "/users/olga", None),
        ("POST", "/admin/users/olga/password", None),
        ("DELETE", "/admin/users/olga/two-step", None),
    ]  # fmt: skip
    for method, path, body in admin:
        assert olga.request(method, path, json=body).status_code == 403
        answer = admin_client.request(method, path, json=body)
        assert answer.json().get("needs_code") is True, path


def test_an_admin_can_remove_a_lost_app(
    anyone: Client, owner: Client, admin_client: Client
) -> None:
    olga, _, _ = setup(anyone)
    assert admin_client.delete("/admin/users/chef/two-step").status_code == 400
    assert admin_client.delete("/admin/users/olga/two-step").status_code == 200
    assert olga.get("/me").status_code == 401
    assert anyone.post("/login", LOGIN).json()["step"] == "setup"
    log = admin_client.get("/admin/security").json()
    assert log[0]["text"] == "chef removed the second step of olga" and log[0]["serious"]


def test_the_log_of_a_removed_user_is_not_shown_to_the_next(
    anyone: Client, owner: Client, admin_client: Client, sign_up: SignUp
) -> None:
    setup(anyone)
    admin_client.delete("/users/olga")
    admin_client.post("/tenants", {"name": "x1"})
    with database() as db:
        db.execute("DELETE FROM tenants WHERE slug='olga'")
    assert sign_up("olga").get("/security").json()["events"] == []


# ---- API tokens


def make_token(owner: Client, rights: str, **more: object) -> Client:
    answer = owner.post("/token", {"name": "ci", "tenant": "olga", "rights": rights, **more})
    assert answer.status_code == 200, answer.text
    return Client(owner.http, answer.json()["token"])


def test_what_api_tokens_may_do(owner: Client, shop: str) -> None:
    read, deploy, manage = (make_token(owner, r) for r in ("read", "deploy", "manage"))
    owner.post("/apps/shop/env", {"set": {"KEY": "secret"}, "unset": []})
    assert [t.get("/apps/shop").status_code for t in (read, deploy, manage)] == [200] * 3
    assert [t.get("/apps").json()[0]["name"] for t in (read, deploy, manage)] == ["shop"] * 3
    assert [t.get("/apps/shop/env").json()["KEY"] for t in (read, deploy, manage)] == [
        None, None, "secret",
    ]  # fmt: skip
    results = [t.deploy("shop").get("status", 200) for t in (read, deploy, manage)]
    assert results == [403, 200, 200]
    restarts = [t.post("/apps/shop/restart").status_code for t in (read, deploy, manage)]
    assert restarts == [403, 200, 200]
    port = {"port": 8080}
    assert [t.post("/apps/shop/port", port).status_code for t in (read, deploy)] == [403, 403]
    assert [t.delete("/apps/shop").status_code for t in (read, deploy, manage)] == [403, 403, 200]


def test_api_tokens_stay_in_their_place(owner: Client, admin_client: Client) -> None:
    admin_client.post("/tenants", {"name": "Second"})
    with database() as db:
        db.execute("INSERT INTO members VALUES('chef','olga','owner')")
        db.execute("INSERT INTO members VALUES('olga','chef','owner')")
    token = make_token(owner, "manage")
    assert [t["slug"] for t in token.get("/me").json()["tenants"]] == ["olga"]
    assert token.get("/tenants/chef").status_code == 404
    assert token.get("/apps", headers={"X-Tenant": "chef"}).status_code == 404
    for method, path, body in [
        ("POST", "/token", {"name": "more", "tenant": "olga"}),
        ("GET", "/security", None), ("POST", "/logout", None),
        ("POST", "/tenants", {"name": "Third"}), ("DELETE", "/tenants/olga", None),
        ("POST", "/tenants/olga/invites", {"role": "owner"}), ("GET", "/admin", None),
        ("POST", "/tenants/olga/members/chef", {"role": "reader"}),
        ("POST", "/session/confirm", {"code": "1"}), ("POST", "/device/x/approve", None),
    ]:  # fmt: skip
        assert token.request(method, path, json=body).status_code == 403, path

    admins = admin_client.post("/token", {"name": "a", "tenant": "olga", "rights": "manage"})
    script = Client(owner.http, admins.json()["token"])
    assert script.get("/me").json()["admin"] is False
    assert script.get("/admin").status_code == 403


def test_a_token_is_not_worth_more_than_its_owner(owner: Client, sign_up: SignUp) -> None:
    rita = sign_up("rita", tenant="olga", role="reader")
    assert (
        rita.post("/token", {"name": "x", "rights": "deploy", "tenant": "olga"}).status_code == 403
    )
    assert (
        rita.post("/token", {"name": "x", "rights": "read", "tenant": "other"}).status_code == 404
    )
    cora = sign_up("cora", tenant="olga", role="contributor")
    token = make_token(cora, "manage")
    owner.post("/tenants/olga/members/cora", {"role": "reader"})
    assert token.deploy("shop")["status"] == 403
    owner.delete("/tenants/olga/members/cora")
    assert token.get("/apps", headers={"X-Tenant": "olga"}).status_code == 404


def test_tokens_end(owner: Client, clock: Clock) -> None:
    short, long, gone = (make_token(owner, "read", days=d) for d in (1, 30, 30))
    listed = owner.get("/security").json()["tokens"]
    assert "hash" not in listed[0] and len(listed) == 3
    assert owner.delete(f"/tokens/{listed[0]['id']}").status_code == 200
    assert gone.get("/me").status_code == 401
    for days in (0, 366, "9"):
        body = {"name": "x", "tenant": "olga", "days": days}
        assert owner.post("/token", body).status_code == 400
    clock.forward(86401)
    assert [t.get("/me").status_code for t in (short, long)] == [401, 200]


# ---- what is stored


def test_a_stolen_database_does_not_help(anyone: Client, owner: Client) -> None:
    _, app, done = setup(anyone)
    token = make_token(owner, "read").headers["Authorization"][7:]
    content = (settings.data / "cheesecake.db").read_bytes()
    secrets = [
        PASSWORD, done["keys"]["renewal"].split(".")[2], done["keys"]["access"], token,
        owner.headers["Authorization"][7:], base64.b32encode(app.secret).decode(), app.secret.hex(),
        done["recovery_codes"][0], done["recovery_codes"][0].replace("-", ""),
        (settings.data / "server.key").read_text(),
        hashlib.sha256(done["recovery_codes"][0].replace("-", "").encode()).hexdigest(),
    ]  # fmt: skip
    assert not [s for s in secrets if s.encode() in content]
    assert oct((settings.data / "server.key").stat().st_mode)[-3:] == "600"


def test_old_password_hashes_are_renewed(anyone: Client, owner: Client) -> None:
    salt = bytes(16)
    old = hashlib.scrypt(PASSWORD.encode(), salt=salt, n=2**14, r=8, p=1).hex()
    with database() as db:
        db.execute("UPDATE users SET pw=? WHERE name='olga'", (f"{salt.hex()}:{old}",))
    assert anyone.post("/login", {**LOGIN, "password": "wrong-password"}).status_code == 401
    assert anyone.post("/login", LOGIN).status_code == 200
    with database() as db:
        assert not security.is_outdated(value(db, "SELECT pw FROM users WHERE name='olga'"))
    assert anyone.post("/login", LOGIN).status_code == 200


def test_logins_from_before_do_not_skip_the_second_step(anyone: Client, owner: Client) -> None:
    with database() as db:
        row = (security.token_hash("lab_old"), int(time.time()) + 9999, "olga")
        db.execute("INSERT INTO tokens VALUES(?,?,?)", row)
    assert Client(anyone.http, "lab_old").get("/me").status_code == 401


@pytest.mark.parametrize("password", ["password123", "aaaaaaaaaaaa", "olga-secret", "short"])
def test_easy_passwords(anyone: Client, password: str) -> None:
    body = {"user": "olga", "password": password, "tenant": "olga"}
    assert anyone.post("/signup", body).status_code == 400


# ---- ch


def test_signing_in_a_terminal_with_a_password(anyone: Client, owner: Client) -> None:
    old = anyone.post("/login", LOGIN, headers={"User-Agent": "cheesecake-ch/2.1.0"})
    assert old.status_code == 400 and "too old" in old.json()["error"]
    login = {**LOGIN, "terminal": "mac<b>"}
    assert anyone.post("/login", login).status_code == 403, "the setup needs a browser"
    _, app, _ = setup(anyone)
    ticket = anyone.post("/login", login).json()["ticket"]
    done = anyone.post("/login/code", {"ticket": ticket, "code": app.code()}).json()
    assert done["keys"] is None
    ch = Client(anyone.http, done["token"])
    assert ch.get("/security").json()["sessions"][0]["device"] == "macb"


def test_signed_in_helper(anyone: Client, http: TestClient) -> None:
    first = anyone.post("/signup", {"user": "nina", "password": PASSWORD, "tenant": "nina"}).json()
    nina, _ = signed_in(http, first)
    assert json.loads(nina.get("/me").text)["user"] == "nina"


# ---- every route


OPEN = {
    "GET /config", "POST /login", "POST /login/code", "POST /signup", "POST /session/renew",
    "POST /device", "POST /device/poll", "GET /invites/{code}",
    "POST /oauth/{provider}/start", "GET /oauth/{provider}/callback", "POST /oauth/finish",
}  # fmt: skip
FOR_SCRIPTS = {"GET /me", "GET /tenants/{slug}", "GET /tenants/{slug}/activity"}


def test_no_route_is_open_by_accident(http: TestClient, owner: Client) -> None:
    """A new route needs a login, and refuses API tokens unless it is about apps."""
    token = make_token(owner, "manage")
    checked = 0
    for path, methods in http.app.openapi()["paths"].items():
        for method in methods:
            route = f"{method.upper()} {path.removeprefix('/api')}"
            if not path.startswith("/api") or route in OPEN:
                continue
            url = re.sub(r"\{(version|invite_id|token_id)\}", "1", path)
            url = re.sub(r"\{action\}", "stop", url).replace("{provider}", "github")
            url = re.sub(r"\{\w+\}", "x", url).removeprefix("/api")
            answer = Client(http).request(method, url, json={})
            assert answer.status_code == 401, route
            is_about_apps = path.startswith(("/api/apps", "/api/deployments", "/api/repos"))
            if not is_about_apps and route not in FOR_SCRIPTS:
                assert token.request(method, url, json={}).status_code == 403, route
            checked += 1
    assert checked > 45


def test_one_code_at_the_same_time(anyone: Client, owner: Client) -> None:
    _, app, done = setup(anyone)
    ticket = anyone.post("/login", LOGIN).json()["ticket"]
    body = {"ticket": ticket, "code": app.code()}
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: anyone.post("/login/code", body).status_code, range(8)))
        assert sorted(codes) == [200] + [403] * 7
        key = done["keys"]["renewal"]
        renewed = list(pool.map(lambda _: renew(anyone, key), range(8)))
    assert len({r["renewal"] for r in renewed}) == 1, "tabs that ask together get the same key"
