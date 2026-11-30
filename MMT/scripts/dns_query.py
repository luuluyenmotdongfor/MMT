"""Send an actual UDP/TCP DNS packet to the lab proxy without changing OS DNS."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dns.message
from agent.dns_proxy import exchange


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("domain")
    parser.add_argument("--type", default="A", choices=("A", "AAAA", "CNAME", "HTTPS"))
    parser.add_argument("--port", type=int, default=5353)
    parser.add_argument("--tcp", action="store_true")
    args = parser.parse_args()
    try:
        response = exchange(dns.message.make_query(args.domain, args.type), ("127.0.0.1", args.port), tcp=args.tcp, timeout=5)
        print(response.to_text())
        return 0
    except Exception as error:
        print(f"DNS check failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
