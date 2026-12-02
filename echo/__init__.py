"""Echo v0.1 modules, public edition: catalogue, lexical retrieval and context packs (no drift register)."""

from .catalogue import AUTHORITY, Catalogue, load_catalogue
from .packs import ROLES, build_pack, pack_json, pack_markdown
from .retrieval import search

ECHO_VERSION = "echo/0.1-public"

__all__ = ["AUTHORITY", "Catalogue", "load_catalogue", "search", "ROLES", "build_pack", "pack_json", "pack_markdown",
           "ECHO_VERSION"]
