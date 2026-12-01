"""Compatibility entry point; use python -m tools.login."""
from tg_auto.proxy import parse_proxy
from tools.login import main

if __name__ == "__main__":
    main()
