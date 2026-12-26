"""Use the version shipped with this copy, even when another copy is installed."""

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

try:
    from ._version import version as __version__  # type: ignore[import-not-found]
except ModuleNotFoundError:
    try:
        if not (Path(__file__).parents[2] / ".git").exists():
            raise LookupError
        from setuptools_scm import get_version

        __version__ = get_version(root="../..", relative_to=__file__, version_scheme="no-guess-dev")
    except (ImportError, LookupError):
        try:
            __version__ = version("panel-deckgl")
        except PackageNotFoundError:
            __version__ = "0.0.0+unknown"

__all__ = ("__version__",)
