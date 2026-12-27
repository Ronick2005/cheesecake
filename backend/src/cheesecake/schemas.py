"""Requests and responses. The dashboard's TypeScript types are generated from these."""

import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, StrictBool, StrictInt

Role = Literal["reader", "contributor", "owner"]
Provider = Literal["github", "google"]
Rights = Literal["read", "deploy", "manage"]
Port = Annotated[StrictInt, Field(ge=1, le=65535)]

ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _check_env(env: dict[str, str]) -> dict[str, str]:
    if len(env) > 300:
        raise ValueError("That is too many variables.")
    for name, text in env.items():
        if not ENV_NAME.fullmatch(name) or any(c in text for c in "\n\r\0"):
            raise ValueError(f"Bad variable '{name}': use KEY=value on a single line.")
    return env


def _check_dockerfile(text: str) -> str:
    text = text.replace("\r\n", "\n").strip()
    if len(text) > 50_000 or "\0" in text:
        raise ValueError("The Dockerfile is too long.")
    if text and not re.search(r"^\s*FROM\s+\S", text, re.M | re.I):
        raise ValueError("A Dockerfile needs a FROM line.")
    return text + "\n" if text else ""


def _check_folder(path: str) -> str:
    path = path.strip().strip("/")
    if len(path) > 200 or ".." in path.split("/") or "\0" in path:
        raise ValueError("The folder must be inside the repository.")
    return path


Env = Annotated[dict[str, str], AfterValidator(_check_env)]
Dockerfile = Annotated[str, AfterValidator(_check_dockerfile)]
Folder = Annotated[str, AfterValidator(_check_folder)]


class Ok(BaseModel):
    ok: Literal[True] = True


# ---- accounts


class ServerConfig(BaseModel):
    version: str
    signup: Literal["approval", "open", "closed"]
    domain: str
    portal: str
    max_apps: int
    package: str = Field(description="What to install to get the ch command")
    package_server: str = Field(description="The server that package signs in to by default")
    providers: list[Provider] = Field(description="What people can sign in with at this address")


class LoginRequest(BaseModel):
    user: str
    password: str
    terminal: str = Field(default="", description="The computer's name, when ch signs in")


class Keys(BaseModel):
    """What a signed-in browser holds."""

    access: str = Field(description="A JWT for the Authorization header. Empty if signed out")
    renewal: str = Field(default="", description="Empty when it is in a cookie instead")
    seconds: int = Field(default=0, description="How long the access key lasts")


class SignInStep(BaseModel):
    """What comes next. code and setup need the ticket and a code, signup a username."""

    step: Literal["code", "setup", "signup", "connected"]
    ticket: str = ""
    secret: str = ""
    address: str = Field(default="", description="For the QR code")
    suggestion: str = Field(default="", description="A free username")
    account: str = Field(default="", description="The account at GitHub or Google")


class SecondStep(BaseModel):
    ticket: str
    code: str


class SignedIn(BaseModel):
    user: str
    keys: Keys | None = None
    token: str | None = Field(default=None, description="For ch")
    recovery_codes: list[str] = Field(default=[], description="Only right after the setup")


class Renewal(BaseModel):
    renewal: str = ""


class Code(BaseModel):
    code: str


class RecoveryCodes(BaseModel):
    codes: list[str]


class OAuthStart(BaseModel):
    connect: bool = Field(default=False, description="Add it to the account that is signed in")


class WebAddress(BaseModel):
    url: str


class SessionInfo(BaseModel):
    id: str
    kind: Literal["browser", "terminal"]
    device: str
    address: str
    created: int
    used: int
    current: bool


class ConnectedAccount(BaseModel):
    provider: Provider
    name: str
    created: int


class ApiToken(BaseModel):
    id: int
    name: str
    tenant: str
    rights: Rights
    created: int
    expires: int
    used: int | None


class NewApiToken(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    tenant: str
    rights: Rights = "deploy"
    days: StrictInt = Field(default=90, ge=1, le=365)


class SecurityEvent(BaseModel):
    user: str
    at: int
    serious: bool
    text: str
    address: str
    device: str


class Security(BaseModel):
    """Everything on the security part of the Account page."""

    has_password: bool
    two_step_since: int
    recovery_left: int
    connected: list[ConnectedAccount]
    sessions: list[SessionInfo]
    tokens: list[ApiToken]
    events: list[SecurityEvent]


class SignupRequest(BaseModel):
    user: str
    password: str = ""
    tenant: str = ""
    invite: str = ""
    ticket: str = Field(default="", description="From GitHub or Google, instead of a password")


class PasswordChange(BaseModel):
    old: str = ""
    new: str


class Token(BaseModel):
    token: str


class Membership(BaseModel):
    slug: str
    name: str
    status: str
    role: Role


class Me(BaseModel):
    user: str
    admin: bool
    max_upload: int
    tenants: list[Membership]


class DeviceStart(BaseModel):
    host: str = ""


class DeviceCode(BaseModel):
    code: str
    secret: str


class DevicePoll(BaseModel):
    secret: str


class DevicePollResult(BaseModel):
    pending: bool = False
    token: str | None = None
    user: str | None = None


class DeviceInfo(BaseModel):
    host: str
    ip: str


# ---- tenants


class NewTenant(BaseModel):
    name: str


class TenantSlug(BaseModel):
    slug: str


class RoleRequest(BaseModel):
    role: Role


class Member(BaseModel):
    user: str
    role: Role


class Invite(BaseModel):
    id: int
    role: Role
    created_by: str
    expires: int


class NewInvite(BaseModel):
    code: str
    role: Role


class InviteInfo(BaseModel):
    tenant: str
    role: Role
    by: str


class Tenant(BaseModel):
    slug: str
    name: str
    status: str
    created: int
    role: Role
    members: list[Member]
    invites: list[Invite]
    apps: int
    max_apps: int


class Event(BaseModel):
    app: str | None
    user: str
    at: int
    text: str


# ---- apps


class Source(BaseModel):
    repo: str
    branch: str
    root: str
    port: int | None
    auto: bool
    private: bool
    error: str


class Preview(BaseModel):
    id: int
    port: int
    url: str | None
    expires: int
    by: str


class Baking(BaseModel):
    id: int
    stage: str
    progress: float


class RecentVersion(BaseModel):
    id: int
    status: str


class App(BaseModel):
    name: str
    tenant: str
    owner: str
    port: int
    url: str | None
    public: bool
    status: str
    deployment: int | None
    inner_port: int | None
    note: str
    by: str | None
    at: int | None
    uptime: float | None
    recent: list[RecentVersion]
    preview: Preview | None
    source: Source | None
    baking: Baking | None


class AppDetail(App):
    role: Role


class Version(BaseModel):
    id: int
    app: str
    user: str
    created: int
    status: str
    note: str
    source: str
    kind: str
    seconds: int | None
    size: int | None
    commit_sha: str


class DeploymentLog(BaseModel):
    log: str
    status: str
    stage: str | None = None
    progress: float | None = None


class ChangeCounts(BaseModel):
    added: int
    changed: int
    removed: int


class Changes(BaseModel):
    known: bool
    since: int | None = None
    files: int = 0
    counts: ChangeCounts | None = None
    added: list[str] = []
    changed: list[str] = []
    removed: list[str] = []


class Stats(BaseModel):
    cpu: str | None = None
    memory: str | None = None


class HealthSlot(BaseModel):
    at: int
    up: float | None
    cpu: float | None
    mem: float | None


class Health(BaseModel):
    uptime: float | None
    slots: list[HealthSlot]
    width: int
    memory_limit: int


class EnvChange(BaseModel):
    set: Env = {}
    unset: list[str] = []


class PortChange(BaseModel):
    port: Port


class PublicChange(BaseModel):
    public: StrictBool


class PublicUrl(BaseModel):
    url: str | None


class Changed(BaseModel):
    ok: Literal[True] = True
    notes: list[str] = []


class RollbackRequest(BaseModel):
    id: int | None = None


class RolledBack(BaseModel):
    deployment: int
    notes: list[str]


class PreviewRequest(BaseModel):
    id: int


class PreviewOpened(Preview):
    notes: list[str]


class DockerfileView(BaseModel):
    custom: str
    used: str


class DockerfileChange(BaseModel):
    text: Dockerfile = ""


# ---- GitHub


class RepoCheck(BaseModel):
    repo: str


class Repo(BaseModel):
    repo: str
    needs_key: bool = False
    private: bool = False
    default: str | None = None
    branches: list[str] = []
    public_key: str | None = None
    add_url: str | None = None


class BranchApp(BaseModel):
    branch: str
    name: str


class RepoDeploy(BaseModel):
    repo: str
    branches: Annotated[list[BranchApp], Field(min_length=1, max_length=20)]
    root: Folder = ""
    port: Port | None = None
    env: Env = {}
    dockerfile: Dockerfile = ""
    auto: bool = True


class RepoDeployed(BaseModel):
    apps: list[str]


class SourceChange(BaseModel):
    """Fields that are left out keep their value."""

    repo: str | None = None
    branch: str | None = None
    root: Folder | None = None
    port: Port | None = None
    auto: StrictBool | None = None


# ---- server admin


class TenantSummary(BaseModel):
    slug: str
    name: str
    status: str
    created: int
    apps: int
    members: int
    owners: str | None


class UserSummary(BaseModel):
    name: str
    admin: bool
    two_step: bool
    tenants: str | None


class Host(BaseModel):
    mem_used: int | None = None
    mem_total: int | None = None
    disk_used: int
    disk_total: int
    load: float
    cpus: int


class Overview(BaseModel):
    tenants: list[TenantSummary]
    users: list[UserSummary]
    apps: list[App]
    host: Host


class TenantStatusChange(BaseModel):
    status: Literal["active", "suspended"]


class User(BaseModel):
    name: str
    admin: bool


class NewUser(BaseModel):
    name: str
    admin: bool = False


class NewPassword(BaseModel):
    password: str


class CreatedUser(BaseModel):
    name: str
    password: str
