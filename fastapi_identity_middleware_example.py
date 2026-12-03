"""Illustrative FastAPI middleware for correlating simulator requests.

Integrate into the Chezaport application only after confirming that the origin
accepts traffic exclusively through trusted Cloudflare proxy infrastructure.
Do not trust client-IP headers on a directly reachable origin.
"""
import logging
from fastapi import FastAPI, Request

logger = logging.getLogger("chezaport.identity")
app = FastAPI()


@app.middleware("http")
async def identity_observation(request: Request, call_next):
    response = await call_next(request)

    # Trust CF-Connecting-IP only when ingress is restricted to Cloudflare.
    # Otherwise it is an untrusted request header and must not be treated as
    # the client's verified public address.
    client_ip = request.headers.get("cf-connecting-ip")
    forwarded_for = request.headers.get("x-forwarded-for")
    user_agent = request.headers.get("user-agent")
    test_run_id = request.headers.get("x-test-run-id")
    test_profile = request.headers.get("x-test-profile")
    cf_ray = request.headers.get("cf-ray")

    logger.info(
        "identity_observation",
        extra={
            "client_ip": client_ip,
            "forwarded_for": forwarded_for,
            "user_agent": user_agent,
            "test_run_id": test_run_id,
            "test_profile": test_profile,
            "cf_ray": cf_ray,
            "path": request.url.path,
            "method": request.method,
            "status_code": response.status_code,
        },
    )
    return response
