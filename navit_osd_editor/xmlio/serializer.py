"""
Write ``LoadedConfig`` back to the correct physical files.

Root ``navit.xml`` is rebuilt with ``xi:include`` placeholders; fragment files
receive the expanded subtrees. UTF-8, no BOM, no pretty-print, comments/CDATA/PI preserved
on cloned subtrees via ``deepcopy``.
"""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from lxml import etree

from navit_osd_editor.xmlio.backup import backup_file
from navit_osd_editor.xmlio.document import LoadedConfig
from navit_osd_editor.xmlio.include_resolver import ExpandedInclude, ProvenanceMap
from navit_osd_editor.xmlio.namespaces import XI_INCLUDE_TAG, XI_NS


def _anchors_for_parent(
    parent: etree._Element,
    expanded: tuple[ExpandedInclude, ...],
) -> list[ExpandedInclude]:
    found = [a for a in expanded if a.parent is parent]
    found.sort(key=lambda a: a.insert_index)
    return found


def _clone_subtree_for_root_file(
    elem: etree._Element,
    *,
    root_path: Path,
    provenance: ProvenanceMap,
    expanded_includes: tuple[ExpandedInclude, ...],
) -> etree._Element:
    rp = root_path.resolve()
    if provenance.get(elem, rp) != rp:
        raise RuntimeError("clone_subtree_for_root_file called on non-root element")
    nsmap = dict(elem.nsmap) if elem.nsmap else None
    out = etree.Element(elem.tag, elem.attrib, nsmap=nsmap)
    out.text = elem.text
    out.tail = elem.tail
    _fill_root_children(out, elem, root_path=root_path, provenance=provenance, expanded_includes=expanded_includes)
    return out


def _fill_root_children(
    out_parent: etree._Element,
    src_parent: etree._Element,
    *,
    root_path: Path,
    provenance: ProvenanceMap,
    expanded_includes: tuple[ExpandedInclude, ...],
) -> None:
    rp = root_path.resolve()
    raw = list(src_parent)
    anchors = _anchors_for_parent(src_parent, expanded_includes)
    ai = 0
    i = 0
    while i < len(raw):
        if ai < len(anchors) and i == anchors[ai].insert_index:
            a = anchors[ai]
            inc = etree.Element(XI_INCLUDE_TAG, href=a.href)
            out_parent.append(inc)
            i += a.child_count
            ai += 1
            continue
        child = raw[i]
        if isinstance(child, etree._Comment):
            out_parent.append(deepcopy(child))
        elif isinstance(child, etree._ProcessingInstruction):
            out_parent.append(deepcopy(child))
        elif isinstance(child, etree._Element):
            owner = provenance.get(child, rp)
            if owner != rp:
                raise RuntimeError(
                    f"unexpected fragment element under root serialization at {child.tag!r} "
                    f"(owner {owner}); include bookkeeping may be inconsistent"
                )
            out_parent.append(
                _clone_subtree_for_root_file(
                    child,
                    root_path=root_path,
                    provenance=provenance,
                    expanded_includes=expanded_includes,
                )
            )
        i += 1


def _root_has_xinclude(root: etree._Element) -> bool:
    return any(e.tag == XI_INCLUDE_TAG for e in root.iter())


def _with_xi_ns_prefix(root: etree._Element) -> etree._Element:
    if not _root_has_xinclude(root):
        return root
    if root.nsmap and XI_NS in root.nsmap.values():
        return root
    ns = dict(root.nsmap) if root.nsmap else {}
    ns["xi"] = XI_NS
    new_root = etree.Element(root.tag, root.attrib, nsmap=ns)
    new_root.text = root.text
    new_root.tail = root.tail
    for c in list(root):
        new_root.append(c)
    return new_root


def build_root_xml_bytes(resolved) -> bytes:
    """Serialize merged tree to root-file XML (xi:include restored)."""
    cloned = _clone_subtree_for_root_file(
        resolved.root,
        root_path=resolved.root_path,
        provenance=resolved.provenance,
        expanded_includes=resolved.expanded_includes,
    )
    assert isinstance(cloned, etree._Element)
    out_root = _with_xi_ns_prefix(cloned)
    return etree.tostring(
        out_root,
        encoding="utf-8",
        xml_declaration=True,
        pretty_print=False,
        with_comments=True,
    )


def build_fragment_xml_bytes(anchor: ExpandedInclude) -> bytes:
    """Rebuild one included fragment file from the merged tree."""
    nsmap = dict(anchor.fragment_root_nsmap) if anchor.fragment_root_nsmap else None
    wrapper = etree.Element(anchor.fragment_root_tag, nsmap=nsmap)
    children = list(anchor.parent)[anchor.insert_index : anchor.insert_index + anchor.child_count]
    for c in children:
        wrapper.append(deepcopy(c))
    return etree.tostring(
        wrapper,
        encoding="utf-8",
        xml_declaration=True,
        pretty_print=False,
        with_comments=True,
    )


def _unique_fragment_anchors(expanded: tuple[ExpandedInclude, ...]) -> dict[Path, ExpandedInclude]:
    by_path: dict[Path, ExpandedInclude] = {}
    for a in expanded:
        key = a.fragment_path.resolve()
        if key in by_path:
            raise ValueError(
                f"multiple xi:include expansions for the same fragment file are not supported: {key}"
            )
        by_path[key] = a
    return by_path


def save_loaded_config(config: LoadedConfig) -> None:
    """
    Write root ``navit.xml`` and every distinct fragment file touched by includes.

    Backs up each existing target file before replacing it. Writes UTF-8 without BOM.
    """
    resolved = config.resolved
    root_path = resolved.root_path.resolve()
    frag_map = _unique_fragment_anchors(resolved.expanded_includes)

    root_bytes = build_root_xml_bytes(resolved)
    frag_payloads = {path: build_fragment_xml_bytes(anchor) for path, anchor in frag_map.items()}

    targets: list[tuple[Path, bytes]] = [(root_path, root_bytes)]
    targets.extend(sorted(frag_payloads.items(), key=lambda x: str(x[0])))

    for path, _ in targets:
        if path.is_file():
            backup_file(path)

    for path, data in targets:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(data)
        if data.startswith(b"\xef\xbb\xbf"):
            raise RuntimeError("internal error: BOM would be written")
