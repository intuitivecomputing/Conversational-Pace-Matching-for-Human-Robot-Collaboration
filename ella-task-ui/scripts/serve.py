#!/usr/bin/env python3
import argparse
import functools
import os
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

LANDING = "start.html"
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("port", type=int, nargs="?", default=8000)
    ap.add_argument("-b", "--bind", default="0.0.0.0", help="address to bind to")
    ap.add_argument("-d", "--directory", default=REPO_ROOT, help="directory to serve")
    args = ap.parse_args()

    handler = functools.partial(SimpleHTTPRequestHandler, directory=args.directory)
    ThreadingHTTPServer.allow_reuse_address = True

    try:
        httpd = ThreadingHTTPServer((args.bind, args.port), handler)
    except OSError as exc:
        sys.exit(f"cannot serve on {args.bind}:{args.port}: {exc}")

    host, port = httpd.socket.getsockname()[:2]
    url_host = f"[{host}]" if ":" in host else host
    print(f"Serving HTTP on {host} port {port} "
          f"(http://{url_host}:{port}/{LANDING}) ...", flush=True)

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nKeyboard interrupt received, exiting.")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
