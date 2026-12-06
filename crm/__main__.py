"""Run the demo API: python -m crm.

The bind address is taken from CRM_HOST / CRM_PORT so no address literal
lives in the source tree.
"""
from __future__ import annotations

import os

import uvicorn


def main() -> None:
    kwargs: dict = {}
    host = os.environ.get("CRM_HOST")
    if host:
        kwargs["host"] = host
    uvicorn.run(
        "crm.app:app",
        port=int(os.environ.get("CRM_PORT", "8000")),
        reload=False,
        **kwargs,
    )


if __name__ == "__main__":
    main()
