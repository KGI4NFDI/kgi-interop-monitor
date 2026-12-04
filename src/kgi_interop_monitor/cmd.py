"""
Command line entry point

Created on 2026-09-29

@author: danielviladrich
"""

import sys
from argparse import ArgumentParser, Namespace
from pathlib import Path

from ngwidgets.cmd import WebserverCmd

from kgi_interop_monitor import status_log
from kgi_interop_monitor.nicekgi import Endpoints, KgiWebserver


class KgiCmd(WebserverCmd):
    """
    Command Line Interface
    """

    def add_arguments(self, parser: ArgumentParser):
        """
        ngwidgets' arguments, and those of the status log

        Args:
            parser: the parser to add the arguments to
        """
        super().add_arguments(parser)
        parser.add_argument(
            "--check",
            action="store_true",
            help="run the status check and save it as one dated file",
        )
        parser.add_argument(
            "--scheduled",
            action="store_true",
            help="with --check: save the run as scheduled, not manual, and send"
            " no query when the UTC day already has a scheduled run",
        )
        parser.add_argument(
            "--status-dir",
            type=Path,
            default=Path.home() / ".kgi-interop-monitor" / "status",
            help="the status folder (default: %(default)s)",
        )

    def handle_args(self, args: Namespace) -> bool:
        """
        ngwidgets' arguments, then --check, which does not start the server

        Args:
            args: the parsed command line arguments

        Returns:
            True if an argument was handled
        """
        handled = super().handle_args(args)
        if args.check:
            trigger = status_log.SCHEDULED if args.scheduled else status_log.MANUAL
            path = status_log.check(args.status_dir, Endpoints(), trigger)
            print(path or "the UTC day already has its scheduled run - no query sent")
            handled = True
        return handled


def main(argv: list = None) -> int:
    """
    command line entry point

    Args:
        argv: the command line arguments, sys.argv[1:] when None

    Returns:
        the process exit code
    """
    cmd = KgiCmd(
        config=KgiWebserver.get_config(),
        webserver_cls=KgiWebserver,
    )
    exit_code = cmd.cmd_main(argv)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
