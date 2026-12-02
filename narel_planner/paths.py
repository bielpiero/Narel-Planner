import os
from pathlib import Path


def config_dir():
    return Path(os.environ.get("NAREL_CONFIG_DIR", Path(__file__).resolve().parents[1] / "config")).expanduser().resolve()


def results_dir():
    return Path(os.environ.get("NAREL_RESULTS_DIR", Path(__file__).resolve().parents[1] / "results")).expanduser().resolve()
