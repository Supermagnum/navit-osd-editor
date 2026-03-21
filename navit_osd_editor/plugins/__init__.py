"""Plugin JSON descriptors: schema validation and loading."""

from navit_osd_editor.plugins.descriptor_loader import (
    DescriptorLoader,
    LoadResult,
    load_plugin_osd_metas,
    merge_menu_screens,
    merge_osd_types,
    merge_runtime_dialogs,
    plugin_types_from_load_result,
)
from navit_osd_editor.plugins.descriptor_schema import (
    SCHEMA_VERSION,
    DescriptorValidationError,
    PluginDescriptor,
    validate_descriptor,
)

__all__ = [
    "SCHEMA_VERSION",
    "DescriptorLoader",
    "DescriptorValidationError",
    "LoadResult",
    "PluginDescriptor",
    "load_plugin_osd_metas",
    "merge_menu_screens",
    "merge_runtime_dialogs",
    "merge_osd_types",
    "plugin_types_from_load_result",
    "validate_descriptor",
]
