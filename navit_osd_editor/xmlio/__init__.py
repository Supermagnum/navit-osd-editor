"""XML I/O: namespaces, xi:include, document model, UTF-8 serialization, backups."""

from navit_osd_editor.xmlio.backup import backup_file
from navit_osd_editor.xmlio.document import LoadedConfig
from navit_osd_editor.xmlio.include_resolver import (
    ExpandedInclude,
    IncludeCycleError,
    ResolvedDocument,
    resolve_includes,
)
from navit_osd_editor.xmlio.namespaces import XI_INCLUDE_TAG, XI_NS, xpath_evaluator, xpath_ns_map
from navit_osd_editor.xmlio.serializer import (
    build_fragment_xml_bytes,
    build_root_xml_bytes,
    save_loaded_config,
)

__all__ = [
    "ExpandedInclude",
    "IncludeCycleError",
    "LoadedConfig",
    "ResolvedDocument",
    "XI_INCLUDE_TAG",
    "XI_NS",
    "backup_file",
    "build_fragment_xml_bytes",
    "build_root_xml_bytes",
    "resolve_includes",
    "save_loaded_config",
    "xpath_evaluator",
    "xpath_ns_map",
]
