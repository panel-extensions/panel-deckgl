"""Define the package version.

Called __version.py as setuptools_scm will create a _version.py
"""

import pathlib

PACKAGE = "panel_deckgl"

try:
    if (pathlib.Path(__file__).parent.parent.parent / ".git").is_dir():
        from setuptools_scm import get_version

        __version__ = get_version(root="../..", relative_to=__file__, version_scheme="post-release")
    else:
        raise FileNotFoundError
except (ImportError, LookupError, FileNotFoundError):
    try:
        from ._version import version as __version__  # type: ignore
    except (ModuleNotFoundError, ImportError):
        from importlib.metadata import PackageNotFoundError, version

        try:
            __version__ = version(PACKAGE)
        except PackageNotFoundError:
            __version__ = "0.0.0+unknown"

__all__ = ("__version__",)
