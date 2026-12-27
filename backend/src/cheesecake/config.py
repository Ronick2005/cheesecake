"""Settings, read from environment variables that start with CHEESECAKE_."""

from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MEGABYTE = 1024 * 1024
DEFAULT_PACKAGE = (
    "https://github.com/Ronick2005/cheesecake/archive/refs/heads/main.zip#subdirectory=cli"
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CHEESECAKE_")

    data: Path = Path("/var/lib/cheesecake")
    web: Path = Path("/opt/cheesecake/web")
    bind: str = "0.0.0.0"  # noqa: S104 - the dashboard is meant for the home network
    port: int = 7070

    app_port_min: int = 9000
    app_port_max: int = 9199
    app_memory: str = "512m"
    app_cpus: str = "1"
    max_upload_mb: int = Field(default=300, gt=0)

    # approval: anyone can sign up, and a server admin approves each new tenant
    # open: no approval      closed: only people with an invite can sign up
    signup: Literal["approval", "open", "closed"] = "approval"
    tenant_max_apps: int = 10

    # With a domain, every public app gets https://APP.DOMAIN. A Cloudflare tunnel sends *.DOMAIN
    # to proxy_port on this machine, where nginx passes each name to its app.
    domain: str = ""
    proxy_port: int = 7080
    # With a portal name, the dashboard is also at https://PORTAL.DOMAIN.
    portal: str = ""

    # Signing in with GitHub or Google. Needs a portal address. See docs/sign-in.md.
    github_client_id: str = ""
    github_client_secret: str = Field(default="", repr=False)
    google_client_id: str = ""
    google_client_secret: str = Field(default="", repr=False)

    package: str = DEFAULT_PACKAGE
    github_poll_seconds: int = 30

    @field_validator("domain", "portal")
    @classmethod
    def _tidy(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator(
        "github_client_id", "github_client_secret", "google_client_id", "google_client_secret"
    )
    @classmethod
    def _trim(cls, value: str) -> str:
        return value.strip()

    @property
    def max_upload(self) -> int:
        return self.max_upload_mb * MEGABYTE

    @property
    def local_address(self) -> str:
        """Where this machine reaches the dashboard."""
        return "127.0.0.1" if self.bind == "0.0.0.0" else self.bind  # noqa: S104

    @property
    def portal_host(self) -> str:
        return f"{self.portal}.{self.domain}" if self.portal and self.domain else ""

    @property
    def portal_url(self) -> str:
        return f"https://{self.portal_host}" if self.portal_host else ""


settings = Settings()
