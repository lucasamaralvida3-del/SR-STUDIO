from __future__ import annotations

import sys
from pathlib import Path



BRAND_DIR = Path("srstudio") / "assets" / "brand"
LOGO_NAME = "SR_logo.png"
ICON_NAME = "SR_Studio.ico"


def brand_dir() -> Path:
    frozen = getattr(sys, "_MEIPASS", None)
    if frozen:
        return Path(frozen) / BRAND_DIR
    return Path(__file__).resolve().parents[1] / "assets" / "brand"


def logo_path() -> Path:
    return brand_dir() / LOGO_NAME


def icon_path() -> Path:
    return brand_dir() / ICON_NAME


def brand_assets_available() -> bool:
    return logo_path().is_file() and icon_path().is_file()
