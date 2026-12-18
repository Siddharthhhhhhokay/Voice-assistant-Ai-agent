"""POST /twilio/voice (the call) and POST /twilio/status (the call ended). Every request must carry a valid X-Twilio-Signature."""
import logging
from urllib.parse import parse_qsl

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse, Response

from backend.phone import signature
from backend.phone.service import BadRequest, PhoneService

log = logging.getLogger("vaiu.phone")
MAX_BODY = 64 * 1024  # a Twilio webhook form is a few hundred bytes


def install(app: FastAPI, service: PhoneService):
    token, base = service.settings.auth_token, service.settings.public_url

    async def verified(request: Request, path: str):
        """The form pairs of a correctly signed request, or None. The signed URL is the configured public URL + path + the
        query string as received (the app sits behind a tunnel, so request.url is not the address Twilio called)."""
        body = await request.body()
        if len(body) > MAX_BODY:
            return None
        pairs = parse_qsl(body.decode("utf-8", "replace"), keep_blank_values=True)
        url = base + path + (("?" + request.url.query) if request.url.query else "")
        if not signature.is_valid(token, url, pairs, request.headers.get("x-twilio-signature", "")):
            log.warning("phone: request refused (bad or missing signature)")
            return None
        return dict(pairs)

    @app.post("/twilio/voice")
    async def voice(request: Request):
        params = await verified(request, "/twilio/voice")
        if params is None:
            return PlainTextResponse("Forbidden", status_code=403)
        try:
            xml = await run_in_threadpool(service.handle_voice, params, request.query_params.get("turn", ""),
                                          request.headers.get("i-twilio-idempotency-token", ""))
        except BadRequest:
            return PlainTextResponse("Bad request", status_code=400)
        return Response(xml, media_type="text/xml")

    @app.post("/twilio/status")
    async def status(request: Request):
        params = await verified(request, "/twilio/status")
        if params is None:
            return PlainTextResponse("Forbidden", status_code=403)
        try:
            await run_in_threadpool(service.handle_status, params)
        except BadRequest:
            return PlainTextResponse("Bad request", status_code=400)
        return Response(status_code=204)
