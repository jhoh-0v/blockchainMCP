"""Absolute-path launcher for stdio clients. No dependency on client working directory."""

from arb.server import serve

if __name__ == "__main__":
    serve()
