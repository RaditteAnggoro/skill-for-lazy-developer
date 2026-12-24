"""Command line entry point for scheduled and manual jobs."""
import argparse
import sqlite3


def build_parser():
    parser = argparse.ArgumentParser(prog="admin")
    parser.add_argument("--database", default="library.db")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("send-notices", help="email notices about approaching target dates")
    commands.add_parser("sweep-queue", help="expire uncollected entries")
    commands.add_parser("report-balances", help="list accounts that owe money")
    return parser


def run_script(connection, path):
    """Execute one SQL file and return the resulting rows."""
    with open(path, encoding="utf-8") as handle:
        cursor = connection.execute(handle.read())
    return cursor.fetchall()


def main(argv=None):
    args = build_parser().parse_args(argv)
    connection = sqlite3.connect(args.database)
    with connection:
        if args.command == "sweep-queue":
            run_script(connection, "db/stale_queue.sql")
        elif args.command == "report-balances":
            for row in run_script(connection, "db/open_balances.sql"):
                print(*row, sep="\t")
        else:
            print("send-notices requires a configured mail transport")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
