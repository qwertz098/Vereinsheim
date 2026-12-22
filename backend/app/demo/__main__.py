"""Command line of the demo club (see the package's docstring):

    python -m app.demo seed  [--lang de|en] [--replace]   the club in an empty database: for the public demo
                                                          (VH_DEMO=1) its club, else a sample to try Vereinsheim out
    python -m app.demo reset [--lang de|en]               demo mode only: a fresh demo club in place of the old one

In a container of the demo: `docker compose --env-file .env.demo -f compose.demo.yaml exec app python -m app.demo
reset`.
"""

import argparse
import logging
import sys
from typing import cast

from .. import db, demoguard
from ..commands import CommandError
from ..config import ConfigError, settings
from ..migrations import SchemaError
from . import Kind, Lang, is_demo, is_empty, replace, reset


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.demo", description="Seed or reset the demo club.")
    parser.add_argument("action", choices=("seed", "reset"))
    parser.add_argument("--lang", choices=("de", "en"))
    parser.add_argument("--replace", action="store_true",
                        help="seed: replace what the database holds (everything in it is lost)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    try:
        cfg = settings()
        demoguard.install()
        if cfg.demo:
            demoguard.drop_outdated(cfg.db_path)
        db.open_db(cfg.db_path)
        from ..main import load_commands

        load_commands()
        lang = cast(Lang, args.lang or cfg.demo_lang)
        kind: Kind = "demo" if cfg.demo else "sample"
        if args.action == "seed":
            with db.session() as s:
                empty, demo = is_empty(s), is_demo(s)
            if not empty and not (cfg.demo and demo):
                if not args.replace:
                    print("The database is not empty. The demo club goes only into an empty database; "
                          "--replace throws away everything in it (make a backup first).", file=sys.stderr)
                    return 1
                print("WARNING: --replace: everything in the database is replaced by the demo club.", file=sys.stderr)
            replace(lang, kind)
        else:
            reset(lang)
    except (ConfigError, SchemaError) as exc:
        print(exc, file=sys.stderr)
        return 2
    except CommandError as exc:
        print(exc, file=sys.stderr)
        return 1
    if kind == "sample":
        print(f"The sample club ({lang}) is in place. Open the administration: its first page asks for the first "
              "administrator (from then on the data counts as the club's own).")
    else:
        print(f"The demo club ({lang}) is in place.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
