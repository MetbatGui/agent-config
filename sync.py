"""Compatibility entry point for the original preview and --apply commands."""
import argparse
from pathlib import Path

from src.agent_config.sync import END, START, sync

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    try:
        sync(Path.home(), parser.parse_args().apply)
    except (ValueError, OSError) as error:
        parser.error(str(error))
