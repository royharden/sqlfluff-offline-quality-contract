"""Invoke the installed SQLFluff CLI with Python networking denied."""
import sys


def deny_network(event: str, args: tuple) -> None:
    if event.startswith("socket."):
        raise RuntimeError("Network access is forbidden by the offline contract")


sys.addaudithook(deny_network)

if __name__ == "__main__":
    from sqlfluff.cli.commands import cli

    cli()
