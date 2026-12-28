"""``python -m metadata_service [--host 127.0.0.1] [--port 9400]``."""

from __future__ import annotations

import argparse

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(description="The experiment-metadata rules of rlm-bmdx, served over HTTP.")
    # Loopback by default: the service has no logins; an application on the
    # same machine calls it.
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9400)
    args = parser.parse_args()
    uvicorn.run("metadata_service.app:app", host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
