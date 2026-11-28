import argparse

from . import build, update


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m recaps")
    sub = parser.add_subparsers(dest="command", required=True)

    for name in ("update", "all"):
        p = sub.add_parser(name, help="fetch fixtures and new videos, then match" + (" and build" if name == "all" else ""))
        p.add_argument("--only", help="limit to one sport or competition id")
        p.add_argument("--skip-fixtures", action="store_true", help="reuse stored fixtures")
        p.add_argument("--skip-youtube", action="store_true", help="only re-match already listed videos")
        p.add_argument("--full-rescan", action="store_true", help="re-list channel uploads deeply")
    sub.add_parser("build", help="render the static site into docs/")

    args = parser.parse_args()
    if args.command in ("update", "all"):
        update.run(only=args.only, skip_fixtures=args.skip_fixtures, skip_youtube=args.skip_youtube, full_rescan=args.full_rescan)
    if args.command in ("build", "all"):
        build.run()


if __name__ == "__main__":
    main()
