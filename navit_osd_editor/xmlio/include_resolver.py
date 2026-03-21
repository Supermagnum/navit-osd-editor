"""
Manual XInclude expansion with per-element file provenance.

Does not use lxml.etree._ElementTree.xinclude(), so each element keeps a record
of which physical file it originated from for serializers.
"""

from __future__ import annotations

import glob
import os
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import TypeAlias

from lxml import etree

from navit_osd_editor.xmlio.namespaces import XI_INCLUDE_TAG

# Use nodes as dict keys, not id(node): with PyQt loaded, CPython may reuse small
# integer ids across distinct lxml proxy objects, corrupting id()-keyed maps.
ProvenanceNode: TypeAlias = etree._Element | etree._Comment | etree._ProcessingInstruction
ProvenanceMap: TypeAlias = dict[ProvenanceNode, Path]


class IncludeCycleError(RuntimeError):
    """Raised when an xi:include chain would load the same file twice."""


@dataclass(frozen=True)
class ExpandedInclude:
    """One expanded xi:include site in the merged tree."""

    parent: etree._Element
    href: str
    fragment_path: Path
    insert_index: int
    first_child: etree._Element | None
    child_count: int
    fragment_root_tag: str
    fragment_root_nsmap: dict[str, str]


@dataclass(frozen=True)
class ResolvedDocument:
    """Merged logical tree plus provenance and include bookkeeping."""

    root: etree._Element
    provenance: ProvenanceMap
    root_path: Path
    expanded_includes: tuple[ExpandedInclude, ...]

    @property
    def all_source_paths(self) -> frozenset[Path]:
        paths = {self.root_path.resolve()}
        for inc in self.expanded_includes:
            paths.add(inc.fragment_path.resolve())
        for p in self.provenance.values():
            paths.add(p.resolve())
        return frozenset(paths)


def _is_xinclude(elem: etree._Element) -> bool:
    return elem.tag == XI_INCLUDE_TAG


def _resolve_single_include_file(href: str, owner_path: Path) -> Path | None:
    """
    Return a concrete file to load, or None to keep the xi:include unexpanded.

    Navit's ``navit_shipped.xml`` uses ``$NAVIT_SHAREDIR/...`` and ``*.xml`` globs
    resolved only at runtime; those are not valid paths here. We also skip when
    a glob matches zero or multiple files so serialization stays unambiguous.
    """
    expanded = os.path.expandvars(href.strip())
    if "$" in expanded or "%" in expanded:
        return None
    if os.path.isabs(expanded):
        pattern = expanded
    else:
        pattern = str((owner_path.parent / expanded).resolve())
    if any(ch in pattern for ch in "*?["):
        matches = sorted(glob.glob(pattern))
        if len(matches) != 1:
            return None
        return Path(matches[0])
    candidate = Path(pattern)
    if candidate.is_file():
        return candidate
    return None


def _assign_node_provenance(elem: ProvenanceNode, path: Path, provenance: ProvenanceMap) -> None:
    provenance[elem] = path.resolve()


def _expand_xinclude_element(
    xi_elem: etree._Element,
    owner_path: Path,
    stack: list[Path],
    provenance: ProvenanceMap,
    expanded: list[ExpandedInclude],
    parser: etree.XMLParser,
) -> None:
    href = xi_elem.get("href")
    if not href:
        raise ValueError("xi:include missing href attribute")
    fragment_path_opt = _resolve_single_include_file(href, owner_path)
    if fragment_path_opt is None:
        _assign_node_provenance(xi_elem, owner_path, provenance)
        return

    fragment_path = fragment_path_opt
    if fragment_path in stack:
        raise IncludeCycleError(
            f"include cycle detected: {fragment_path} is already being loaded "
            f"(including file {owner_path.resolve()})"
        )

    frag_tree = etree.parse(str(fragment_path), parser)
    frag_root = frag_tree.getroot()
    if frag_root is None:
        raise ValueError(f"xi:include target has no root element: {fragment_path}")

    fq = etree.QName(frag_root)
    frag_tag = fq.localname
    nsmap = dict(frag_root.nsmap) if frag_root.nsmap else {}

    parent = xi_elem.getparent()
    if parent is None:
        raise RuntimeError("xi:include has no parent element")
    insert_index = parent.index(xi_elem)
    parent.remove(xi_elem)

    copies = [deepcopy(c) for c in list(frag_root)]
    for i, node in enumerate(copies):
        parent.insert(insert_index + i, node)

    first_child = copies[0] if copies else None
    expanded.append(
        ExpandedInclude(
            parent=parent,
            href=href,
            fragment_path=fragment_path,
            insert_index=insert_index,
            first_child=first_child,
            child_count=len(copies),
            fragment_root_tag=frag_tag,
            fragment_root_nsmap=nsmap,
        )
    )

    stack.append(fragment_path)
    try:
        for node in copies:
            _expand_walk(node, fragment_path, stack, provenance, expanded, parser)
    finally:
        stack.pop()


def _expand_walk(
    elem: etree._Element,
    owner_path: Path,
    stack: list[Path],
    provenance: ProvenanceMap,
    expanded: list[ExpandedInclude],
    parser: etree.XMLParser,
) -> None:
    if _is_xinclude(elem):
        _expand_xinclude_element(elem, owner_path, stack, provenance, expanded, parser)
        return

    _assign_node_provenance(elem, owner_path, provenance)
    for child in list(elem):
        if isinstance(child, etree._Comment):
            _assign_node_provenance(child, owner_path, provenance)
            continue
        if isinstance(child, etree._ProcessingInstruction):
            _assign_node_provenance(child, owner_path, provenance)
            continue
        if not isinstance(child, etree._Element):
            continue
        if _is_xinclude(child):
            _expand_xinclude_element(child, owner_path, stack, provenance, expanded, parser)
        else:
            _expand_walk(child, owner_path, stack, provenance, expanded, parser)


def default_parser() -> etree.XMLParser:
    return etree.XMLParser(
        remove_comments=False,
        remove_blank_text=False,
        strip_cdata=False,
        resolve_entities=False,
    )


def resolve_includes(root_path: Path | str, parser: etree.XMLParser | None = None) -> ResolvedDocument:
    """
    Load ``root_path``, expand all xi:include elements in-place, return merged tree.

    Paths in includes are resolved relative to the **directory of the file that
    contains** the ``xi:include`` element.
    """
    path = Path(root_path).resolve()
    parser = parser or default_parser()
    tree = etree.parse(str(path), parser)
    root = tree.getroot()
    if root is None:
        raise ValueError(f"document has no root: {path}")

    provenance: ProvenanceMap = {}
    expanded: list[ExpandedInclude] = []
    stack = [path]
    _expand_walk(root, path, stack, provenance, expanded, parser)
    if stack != [path]:
        raise RuntimeError("internal error: include stack not restored")

    return ResolvedDocument(
        root=root,
        provenance=provenance,
        root_path=path,
        expanded_includes=tuple(expanded),
    )
