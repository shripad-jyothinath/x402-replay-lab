"""CLI: `x402-lab demo` and `x402-lab serve`."""

from __future__ import annotations

import argparse
import sys
import time

from .gate import Mode, PaymentGate
from .server import LabServer

SECRET = b"x402-replay-lab-secret"
PAY_TO = "0xmerchant"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="x402-lab", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("demo", help="run the replay and free-ride comparison")

    serve = sub.add_parser("serve", help="run the 402 server")
    serve.add_argument("--mode", choices=[m.value for m in Mode], default="bound")
    serve.add_argument("--port", type=int, default=8402)

    args = parser.parse_args(argv)

    if args.command == "demo":
        from .demo import run_demo

        run_demo()
        return 0

    if args.command == "serve":
        gate = PaymentGate(SECRET, PAY_TO, mode=Mode(args.mode))
        server = LabServer(gate, port=args.port).start()
        print(f"{args.mode} gate listening on {server.url}")
        print("  GET /api/cheap      costs 0.01 USDC")
        print("  GET /api/expensive  costs 5 USDC")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            server.stop()
            print("\nstopped")
        return 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
