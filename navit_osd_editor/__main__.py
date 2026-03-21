"""Entry point for ``python -m navit_osd_editor`` and the console script."""

import sys


def _early_cli(argv: list[str]) -> bool:
    """
    Handle --version / --help without importing PyQt6 (no display required).

    Returns True if the process should exit after handling.
    """
    if "--version" in argv:
        try:
            from importlib.metadata import PackageNotFoundError, version

            ver = version("navit-osd-editor")
        except (ImportError, PackageNotFoundError):
            ver = "0.0.0"
        print(f"navit-osd-editor {ver}")
        return True
    if "--help" in argv or "-h" in argv:
        print(
            "Usage: navit-osd-editor [OPTION]\n\n"
            "Visual editor for Navit OSD layouts and internal GUI menus.\n\n"
            "  -h, --help     show this help and exit\n"
            "  --version      print version and exit\n"
        )
        return True
    return False


def main() -> None:
    av = sys.argv[1:]
    if _early_cli(av):
        sys.exit(0)
    from navit_osd_editor.app import run_app

    sys.exit(run_app())


if __name__ == "__main__":
    main()
