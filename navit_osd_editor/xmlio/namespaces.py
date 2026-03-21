"""XML namespace URIs and helpers for XPath with lxml."""

from __future__ import annotations

from typing import Any

from lxml import etree

# XInclude (W3C)
XI_NS = "http://www.w3.org/2001/XInclude"

# Navit configuration documents are typically unprefixed; reserved for XPath on namespaced configs.
NAVIT_CONFIG_NS = "https://navit.sourceforge.net/ns/config"

# QName for xi:include elements as stored by lxml after parsing
XI_INCLUDE_TAG = f"{{{XI_NS}}}include"


def xpath_ns_map(extra: dict[str, str] | None = None) -> dict[str, str]:
    """
    Namespace map suitable for Element.xpath(), e.g.::

        root.xpath(".//xi:include", namespaces=xpath_ns_map())
    """
    base = {"xi": XI_NS, "navit": NAVIT_CONFIG_NS}
    if extra:
        return {**base, **extra}
    return base


def xpath_evaluator(context: Any, extra: dict[str, str] | None = None) -> Any:
    """
    Build an XPath evaluator with xi/navit prefixes pre-registered for expressions
    such as ``.//xi:include``.
    """
    return etree.XPathElementEvaluator(context, namespaces=xpath_ns_map(extra))
