"""Launch the local CUHKSZTA workbench from any working directory."""
from pathlib import Path
import os
import sys


def main() -> None:
    root = Path(__file__).resolve().parent
    os.chdir(root)
    from streamlit.web import cli
    sys.argv = ["streamlit", "run", str(root / "canvas_ta" / "review_ui.py"),
                "--server.address", "127.0.0.1", "--server.port", "8501",
                "--browser.gatherUsageStats", "false", *sys.argv[1:]]
    raise SystemExit(cli.main())


if __name__ == "__main__":
    main()
