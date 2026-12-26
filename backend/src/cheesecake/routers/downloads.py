"""The ch command, straight from this server."""

from fastapi import APIRouter, Response
from fastapi.responses import PlainTextResponse

from ..dependencies import BaseUrl
from ..services import client

router = APIRouter(tags=["downloads"])


@router.get("/install", response_class=PlainTextResponse)
def install_script(base: BaseUrl) -> str:
    return client.INSTALL_SCRIPT % {"base": base}


@router.get("/cli")
def download_ch(base: BaseUrl) -> Response:
    return Response(client.build_zipapp(base), media_type="application/octet-stream")
