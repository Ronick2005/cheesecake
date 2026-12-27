import pytest
from conftest import PASSWORD, Client, SignUp, signed_in, terminal

from cheesecake.config import settings


def signup(client: Client, user: str = "olga", **more: str) -> dict:
    return client.post("/signup", {"user": user, "password": PASSWORD, "tenant": user, **more})


def test_a_new_tenant_waits_for_approval(anyone: Client, admin_client: Client) -> None:
    olga, _ = signed_in(anyone.http, signup(anyone).json())
    assert olga.get("/me").json()["tenants"][0]["status"] == "pending"
    assert olga.deploy("shop")["status"] == 403
    assert admin_client.post("/admin/tenants/olga", {"status": "active"}).status_code == 200
    assert "result" in olga.deploy("shop")


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"user": "ab"}, 400),
        ({"user": "Olga"}, 400),
        ({"password": "short"}, 400),
        ({"tenant": ""}, 400),
        ({"invite": "unknown"}, 404),
    ],
)
def test_bad_signups(anyone: Client, body: dict, status: int) -> None:
    answer = signup(anyone, **body)
    assert answer.status_code == status, answer.text
    login = anyone.post("/login", {"user": "olga", "password": PASSWORD})
    assert login.status_code == 401, "no half-made account may stay behind"


def test_signup_can_be_closed(
    anyone: Client, owner: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "signup", "closed")
    assert signup(anyone, "rita").status_code == 403
    code = owner.post("/tenants/olga/invites", {"role": "reader"}).json()["code"]
    assert signup(anyone, "rita", invite=code).status_code == 200
    assert signup(anyone, "rex", invite=code).status_code == 404, "an invite works once"


def test_guessing_passwords_is_slowed_down(anyone: Client, owner: Client) -> None:
    wrong = {"user": "olga", "password": "wrong"}
    assert [anyone.post("/login", wrong).status_code for _ in range(6)] == [401] * 5 + [429]
    assert anyone.post("/login", {"user": "olga", "password": PASSWORD}).status_code == 429
    assert owner.get("/me").status_code == 200


def test_signups_per_address_are_limited(anyone: Client) -> None:
    codes = [signup(anyone, f"user{n}").status_code for n in range(21)]
    assert codes == [200] * 20 + [429]


def test_logout_and_password_change_end_sessions(anyone: Client, owner: Client) -> None:
    second, third = Client(owner.http, terminal("olga")), Client(owner.http, terminal("olga"))
    assert owner.post("/logout").status_code == 200
    assert owner.get("/me").status_code == 401
    change = {"old": "nope", "new": "another-password"}
    assert second.post("/passwd", change).status_code == 403
    assert second.post("/passwd", {**change, "old": PASSWORD}).status_code == 200
    assert second.get("/me").status_code == 200, "the session that made the change stays"
    assert third.get("/me").status_code == 401
    login = anyone.post("/login", {"user": "olga", "password": "another-password"})
    assert login.status_code == 200


def test_device_login(anyone: Client, owner: Client, sign_up: SignUp) -> None:
    request = anyone.post("/device", {"host": "mac<b>"}).json()
    code, secret = request["code"], {"secret": request["secret"]}
    assert anyone.post("/device/poll", secret).json()["pending"] is True
    assert anyone.post(f"/device/{code}/approve").status_code == 401
    assert owner.get(f"/device/{code}").json()["host"] == "macb"
    assert owner.post(f"/device/{code}/approve").status_code == 200
    assert sign_up("stan").post(f"/device/{code}/approve").status_code == 404
    answer = anyone.post("/device/poll", secret).json()
    assert answer["user"] == "olga"
    assert Client(anyone.http, answer["token"]).get("/me").json()["user"] == "olga"
    assert anyone.post("/device/poll", secret).status_code == 404


def test_removing_a_user_hands_their_tenant_to_the_admin(
    admin_client: Client, owner: Client
) -> None:
    assert admin_client.delete("/users/chef").status_code == 400
    assert admin_client.delete("/users/olga").status_code == 200
    assert owner.get("/me").status_code == 401
    members = admin_client.get("/tenants/olga").json()["members"]
    assert members == [{"user": "chef", "role": "owner"}]
