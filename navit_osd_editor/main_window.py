"""Main application window: docks, menus, canvas, and config wiring."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QAction, QFont, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QDockWidget,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTextEdit,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from navit_osd_editor.canvas.editor_view import EditorGraphicsView
from navit_osd_editor.canvas.osd_item import OsdGraphicsItem
from navit_osd_editor.canvas.osd_scene import OsdScene
from navit_osd_editor.canvas.palette_widget import PaletteWidget
from navit_osd_editor.canvas.menu_screen_panel import MenuScreenPanel
from navit_osd_editor.canvas.properties_panel import PropertiesPanel
from navit_osd_editor.core.osd_types import builtin_type_names, install_plugin_types
from navit_osd_editor.core.screen_model import ScreenModel
from navit_osd_editor.export.navitosd_export import NavitOsdExporter
from navit_osd_editor.export.scale_layout import LayoutScaler
from navit_osd_editor.menu.command_coverage import (
    CommandCoverageReport,
    build_command_coverage_report,
    command_coverage_report_to_csv,
    format_command_coverage_report,
)
from navit_osd_editor.menu.html_menu_parser import find_gui_element, parse_gui_element
from navit_osd_editor.menu.html_menu_writer import MenuHtmlWriter
from navit_osd_editor.menu.breadcrumb_bar import MenuBreadcrumbBar
from navit_osd_editor.menu.menu_tree_widget import MenuTreeWidget, add_screen_interactive
from navit_osd_editor.menu.screen_preview import ScreenPreview
from navit_osd_editor.menu.source_scanner import (
    CommandInventory,
    OnclickWarning,
    diff_models,
    navit_path_looks_like_cmake_build_output,
    scan_navit_shipped_xml,
    scan_registered_commands,
    scan_source_tree,
    validate_onclick_commands,
)
from navit_osd_editor.model.menu_model import MenuModel
from navit_osd_editor.model.osd_collection import OsdCollection
from navit_osd_editor.model.osd_element import OsdElement
from navit_osd_editor.model.undo_stack import (
    AddElementCommand,
    RemoveOsdElementCommand,
    ReplaceCollectionCommand,
    UndoStack,
)
from navit_osd_editor.plugins.descriptor_editor import open_descriptor_editor_dialog
from navit_osd_editor.plugins.descriptor_loader import (
    DescriptorLoader,
    LoadResult,
    merge_menu_screens,
    merge_runtime_dialogs,
    plugin_types_from_load_result,
)
from navit_osd_editor.preferences_dialog import PreferencesDialog
from navit_osd_editor.settings import AppSettings
from navit_osd_editor.xmlio.document import LoadedConfig

_PKG = Path(__file__).resolve().parent
_REPO_ROOT = Path(__file__).resolve().parents[2]


def _suggest_navit_shipped_xml(scan_root: Path) -> Path:
    """Default file for onclick coverage: shipped internal-GUI menu, not ~/.navit/navit.xml."""
    for candidate in (
        scan_root / "navit_shipped.xml",
        scan_root / "navit" / "navit_shipped.xml",
        _REPO_ROOT / "navit_shipped.xml",
    ):
        if candidate.is_file():
            return candidate
    return scan_root


def _coverage_dialog_plain_text(scan_root: Path, report: CommandCoverageReport) -> str:
    """Prefix report when C scan is empty (common mistake: CMake ``build/navit``)."""
    parts: list[str] = []
    if not report.rows:
        parts.extend(
            [
                "*** C scan found 0 registered commands ***",
                f"Scan root: {scan_root.resolve()}",
                "",
                "CMake output directories (e.g. …/build/navit) ship navit.xml and",
                "binaries but normally do NOT contain plugin .c sources, so this report",
                "cannot match descriptors or XML to C.",
                "",
                "Choose the SOURCE tree instead, for example:",
                "  <checkout>/navit",
                "where paths like navit/plugin/driver_break/driver_break_osd.c exist.",
                "",
                "---",
                "",
            ]
        )
    parts.append(format_command_coverage_report(report))
    return "\n".join(parts)


class MainWindow(QMainWindow):
    def __init__(self, settings: AppSettings) -> None:
        super().__init__()
        self._settings = settings
        self._config: LoadedConfig | None = None
        self._screen = ScreenModel(800, 480, True)
        self._undo = UndoStack()
        self._collection = OsdCollection(self)
        self._hook_collection_signals(self._collection)
        self._scene: OsdScene | None = None
        self._menu_model = MenuModel()
        self._gui_elem = None
        self._descriptor_load_result = LoadResult(descriptors=[], errors=[])
        self._command_inventory: CommandInventory | None = None
        self._onclick_warnings: list[OnclickWarning] = []
        self._last_descriptor: dict[str, Any] | None = None

        self._load_plugin_types()

        self._palette = PaletteWidget(self)
        self._properties = PropertiesPanel(
            self._undo,
            self._settings,
            on_modified=self._on_document_modified,
            parent=self,
        )
        self._menu_screen_panel = MenuScreenPanel(
            self._menu_model, self._undo, on_changed=self._on_menu_changed, parent=self
        )
        self._menu_screen_panel.set_command_inventory(self._command_inventory)

        dock_pal = QDockWidget("OSD types (drag to canvas)", self)
        dock_pal.setToolTip(
            "Drag an entry onto the central canvas to place OSD widgets. "
            "This is not the internal Settings/Plugins menu: use the Internal menu dock "
            "below after opening a navit.xml that contains a GUI block."
        )
        dock_pal.setWidget(self._palette)
        self._palette.setToolTip(dock_pal.toolTip())
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock_pal)

        dock_prop = QDockWidget("Properties", self)
        prop_host = QWidget()
        prop_vl = QVBoxLayout(prop_host)
        prop_vl.addWidget(self._properties, 3)
        prop_vl.addWidget(self._menu_screen_panel, 1)
        dock_prop.setWidget(prop_host)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock_prop)

        self._menu_tree = MenuTreeWidget(
            self._menu_model,
            self._undo,
            on_changed=self._on_menu_changed,
            command_inventory=self._command_inventory,
        )
        self._menu_breadcrumb = MenuBreadcrumbBar(self._menu_model, self)
        self._menu_preview = ScreenPreview(self._screen, self)
        self._menu_tree.screen_selected.connect(self._on_menu_screen_selected)
        self._menu_tree.screen_selected.connect(self._menu_breadcrumb.set_screen)
        self._menu_tree.screen_selected.connect(self._menu_screen_panel.set_screen)
        self._menu_breadcrumb.segment_clicked.connect(self._menu_tree.scroll_to_screen)
        self._menu_tree.command_warning_clicked.connect(self._on_command_warning_clicked)

        self._menu_hint_page = QWidget()
        hint_lay = QVBoxLayout(self._menu_hint_page)
        hint_lay.setContentsMargins(8, 8, 8, 8)
        self._menu_hint_body = QLabel()
        self._menu_hint_body.setWordWrap(True)
        self._menu_hint_body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._btn_open_navit = QPushButton("Open navit.xml…")
        self._btn_open_navit.clicked.connect(self._open_file)
        hint_lay.addWidget(self._menu_hint_body)
        hint_lay.addWidget(self._btn_open_navit, 0, Qt.AlignmentFlag.AlignLeft)
        hint_lay.addStretch(1)

        self._menu_work_page = QWidget()
        mcol = QVBoxLayout(self._menu_work_page)
        mcol.setContentsMargins(0, 0, 0, 0)
        mcol.addWidget(self._menu_tree, 3)
        mcol.addWidget(self._menu_breadcrumb, 0)

        self._menu_stack = QStackedWidget()
        self._menu_stack.addWidget(self._menu_hint_page)
        self._menu_stack.addWidget(self._menu_work_page)

        menu_wrap = QWidget()
        mvl = QVBoxLayout(menu_wrap)
        mvl.setContentsMargins(2, 2, 2, 2)
        menu_split = QSplitter(Qt.Orientation.Horizontal)
        menu_split.addWidget(self._menu_stack)
        menu_split.addWidget(self._menu_preview)
        mvl.addWidget(menu_split)
        dock_menu = QDockWidget("Internal menu", self)
        dock_menu.setToolTip(
            "Menu hierarchy for Navit's internal GUI (after opening navit.xml). "
            "Not related to the OSD type list on the left."
        )
        dock_menu.setWidget(menu_wrap)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock_menu)

        self._sb_left = QLabel("Ready")
        self._sb_cursor = QLabel("")
        self.statusBar().addWidget(self._sb_left, 1)
        self.statusBar().addPermanentWidget(self._sb_cursor)
        self._sb_onclick = QPushButton("")
        self._sb_onclick.setFlat(True)
        self._sb_onclick.setVisible(False)
        self._sb_onclick.clicked.connect(self._on_onclick_status_clicked)
        self.statusBar().addPermanentWidget(self._sb_onclick)

        self._build_toolbar()

        self._view = EditorGraphicsView(self._on_palette_drop, self)
        self._view.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._view.setScene(self._build_scene())
        self._view.cursor_scene_pos.connect(self._on_cursor_scene_pos)
        self._on_osd_cfg_preview(self._spin_osd_cfg.value())
        self.setCentralWidget(self._view)
        del_sc = QShortcut(QKeySequence.StandardKey.Delete, self._view)
        del_sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        del_sc.activated.connect(self._delete_selected_osd_elements)
        bs_sc = QShortcut(QKeySequence(Qt.Key.Key_Backspace), self._view)
        bs_sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        bs_sc.activated.connect(self._delete_selected_osd_elements)

        self._build_menu()

        self._load_menu_from_config()

        self._undo.qt_stack().cleanChanged.connect(self._update_title)
        self._undo.qt_stack().canUndoChanged.connect(self._update_undo_actions)
        self._undo.qt_stack().canRedoChanged.connect(self._update_undo_actions)

        self._act_save.setEnabled(False)
        self._act_save_osd.setEnabled(False)
        self._act_revert.setEnabled(False)
        self._update_undo_actions()
        self._update_title()
        self._update_status_bar()
        self._sync_onclick_warnings_ui()
        self._sync_delete_osd_action()

    def _hook_collection_signals(self, col: OsdCollection) -> None:
        col.element_added.connect(self._update_status_bar)
        col.element_removed.connect(self._update_status_bar)

    def _unhook_collection_signals(self, col: OsdCollection) -> None:
        try:
            col.element_added.disconnect(self._update_status_bar)
            col.element_removed.disconnect(self._update_status_bar)
        except TypeError:
            pass

    def _replace_collection(self, col: OsdCollection) -> None:
        self._unhook_collection_signals(self._collection)
        self._collection = col
        self._hook_collection_signals(self._collection)

    def _update_status_bar(self) -> None:
        if self._config is None:
            self._sb_left.setText("Ready")
        else:
            self._sb_left.setText(f"{len(self._collection)} elements")

    def _on_cursor_scene_pos(self, p: QPointF) -> None:
        if math.isnan(p.x()):
            self._sb_cursor.setText("")
            return
        self._sb_cursor.setText(f"{p.x():.0f}, {p.y():.0f}")

    def _load_plugin_types(self) -> None:
        paths = [_PKG / "plugins"]
        paths.extend(Path(p) for p in self._settings.descriptor_dirs() if str(p).strip())
        loader = DescriptorLoader(paths)
        self._descriptor_load_result = loader.load_all()
        plugin_part = plugin_types_from_load_result(self._descriptor_load_result, builtin_type_names())
        install_plugin_types(plugin_part)

    def _build_scene(self) -> OsdScene:
        if self._scene is not None:
            self._view.setScene(None)
            try:
                self._scene.selection_changed.disconnect(self._properties.set_selected)
            except TypeError:
                pass
            try:
                self._scene.selectionChanged.disconnect(self._sync_delete_osd_action)
            except TypeError:
                pass
            self._scene.deleteLater()
        self._scene = OsdScene(self._screen, self._collection, self._undo, self)
        self._scene.set_grid_enabled(self._settings.grid_enabled())
        self._scene.set_grid_size(self._settings.grid_size())
        self._scene.selection_changed.connect(self._properties.set_selected)
        self._scene.selectionChanged.connect(self._sync_delete_osd_action)
        return self._scene

    def _build_toolbar(self) -> None:
        tb = QToolBar("Main")
        tb.setMovable(True)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, tb)
        self._main_toolbar = tb

        tb.addWidget(QLabel("Width"))
        self._spin_w = QSpinBox()
        self._spin_w.setRange(16, 16000)
        self._spin_w.setValue(self._screen.width_px)
        self._spin_w.valueChanged.connect(self._on_screen_dims)
        tb.addWidget(self._spin_w)

        tb.addWidget(QLabel("Height"))
        self._spin_h = QSpinBox()
        self._spin_h.setRange(16, 16000)
        self._spin_h.setValue(self._screen.height_px)
        self._spin_h.valueChanged.connect(self._on_screen_dims)
        tb.addWidget(self._spin_h)

        self._chk_land = QCheckBox("Landscape")
        self._chk_land.setChecked(self._screen.landscape)
        self._chk_land.toggled.connect(self._on_landscape)
        tb.addWidget(self._chk_land)

        self._chk_grid = QCheckBox("Grid")
        self._chk_grid.setChecked(self._settings.grid_enabled())
        self._chk_grid.toggled.connect(self._on_grid_toggle)
        tb.addWidget(self._chk_grid)

        tb.addWidget(QLabel("Grid px"))
        self._spin_grid = QSpinBox()
        self._spin_grid.setRange(2, 500)
        self._spin_grid.setValue(self._settings.grid_size())
        self._spin_grid.valueChanged.connect(self._on_grid_size)
        tb.addWidget(self._spin_grid)

        tb.addWidget(QLabel("OSD cfg preview"))
        self._spin_osd_cfg = QSpinBox()
        self._spin_osd_cfg.setRange(0, 0x7FFFFFFF)
        self._spin_osd_cfg.setValue(0x7FFFFFFF)
        self._spin_osd_cfg.valueChanged.connect(self._on_osd_cfg_preview)
        tb.addWidget(self._spin_osd_cfg)

    def _rebuild_recent_menu(self) -> None:
        self._m_recent.clear()
        for p in self._settings.recent_files():
            act = QAction(p, self)

            def _open(path: str = p) -> None:
                self._open_path(Path(path))

            act.triggered.connect(_open)
            if not Path(p).is_file():
                act.setEnabled(False)
            self._m_recent.addAction(act)

    def _build_menu(self) -> None:
        m_file = self.menuBar().addMenu("&File")
        self._act_open = QAction("&Open…", self)
        self._act_open.setShortcut(QKeySequence.StandardKey.Open)
        self._act_open.triggered.connect(self._open_file)
        m_file.addAction(self._act_open)

        self._m_recent = m_file.addMenu("Recent Files")
        self._rebuild_recent_menu()

        self._act_save = QAction("&Save", self)
        self._act_save.setShortcut(QKeySequence.StandardKey.Save)
        self._act_save.triggered.connect(self._save_file)
        m_file.addAction(self._act_save)

        self._act_save_osd = QAction("Save &OSD only…", self)
        self._act_save_osd.triggered.connect(self._save_osd_only)
        m_file.addAction(self._act_save_osd)

        self._act_export_xi = QAction("E&xport OSD with xi:include…", self)
        self._act_export_xi.triggered.connect(self._export_osd_with_xinclude)
        m_file.addAction(self._act_export_xi)

        self._act_revert = QAction("&Revert", self)
        self._act_revert.triggered.connect(self._revert)
        m_file.addAction(self._act_revert)

        m_edit = self.menuBar().addMenu("&Edit")
        self._act_undo = QAction("&Undo", self)
        self._act_undo.setShortcut(QKeySequence.StandardKey.Undo)
        self._act_undo.triggered.connect(self._undo.undo)
        m_edit.addAction(self._act_undo)

        self._act_redo = QAction("&Redo", self)
        self._act_redo.setShortcut(QKeySequence.StandardKey.Redo)
        self._act_redo.triggered.connect(self._undo.redo)
        m_edit.addAction(self._act_redo)

        self._act_delete_osd = QAction("Delete selected &OSD", self)
        self._act_delete_osd.setStatusTip(
            "Remove selected on-canvas OSD widget(s) from the layout "
            "(Delete or Backspace when the canvas has focus)."
        )
        self._act_delete_osd.triggered.connect(self._delete_selected_osd_elements)
        m_edit.addAction(self._act_delete_osd)

        self._act_add_screen = QAction("Add &Screen…", self)
        self._act_add_screen.triggered.connect(self._add_menu_screen)
        m_edit.addAction(self._act_add_screen)

        self._act_prefs = QAction("&Preferences…", self)
        self._act_prefs.triggered.connect(self._preferences)
        m_edit.addAction(self._act_prefs)

        m_tools = self.menuBar().addMenu("&Tools")
        self._act_src_diff = QAction("&Source diff…", self)
        self._act_src_diff.triggered.connect(self._source_diff)
        m_tools.addAction(self._act_src_diff)

        self._act_scan_commands = QAction("Scan plugin &source folder…", self)
        self._act_scan_commands.setStatusTip(
            "Choose a Navit or plugin checkout directory; scans all .c files for registered navit.* commands."
        )
        self._act_scan_commands.triggered.connect(self._scan_plugin_commands)
        m_tools.addAction(self._act_scan_commands)

        self._act_command_coverage = QAction("Command co&verage report…", self)
        self._act_command_coverage.setStatusTip(
            "Compare C-registered commands to descriptor dialogs and optional "
            "shipped default (navit_shipped.xml) for static menu onclick coverage."
        )
        self._act_command_coverage.triggered.connect(self._command_coverage_report)
        m_tools.addAction(self._act_command_coverage)

        self._act_scale = QAction("&Scale layout…", self)
        self._act_scale.triggered.connect(self._scale_layout)
        m_tools.addAction(self._act_scale)

        self._act_descriptor_editor = QAction("&Descriptor editor…", self)
        self._act_descriptor_editor.triggered.connect(self._descriptor_editor)
        m_tools.addAction(self._act_descriptor_editor)

        m_view = self.menuBar().addMenu("&View")
        self._act_zoom_in = QAction("Zoom &In", self)
        self._act_zoom_in.setShortcuts(
            [
                QKeySequence.StandardKey.ZoomIn,
                QKeySequence("Ctrl+="),
            ]
        )
        self._act_zoom_in.setStatusTip(
            "Zoom in on the canvas (Ctrl++ or Ctrl+=, or Ctrl+scroll wheel)."
        )
        self._act_zoom_in.triggered.connect(self._view.zoom_in)
        m_view.addAction(self._act_zoom_in)

        self._act_zoom_out = QAction("Zoom &Out", self)
        self._act_zoom_out.setShortcuts(
            [
                QKeySequence.StandardKey.ZoomOut,
                QKeySequence("Ctrl+-"),
            ]
        )
        self._act_zoom_out.setStatusTip(
            "Zoom out on the canvas (Ctrl+- or Ctrl+scroll wheel)."
        )
        self._act_zoom_out.triggered.connect(self._view.zoom_out)
        m_view.addAction(self._act_zoom_out)

        self._act_zoom_reset = QAction("&Actual size (100%)", self)
        self._act_zoom_reset.setShortcut(QKeySequence("Ctrl+0"))
        self._act_zoom_reset.setStatusTip("Reset canvas zoom to 1:1 (no scaling).")
        self._act_zoom_reset.triggered.connect(self._view.reset_zoom)
        m_view.addAction(self._act_zoom_reset)

        self._act_fit_view = QAction("&Fit to window", self)
        self._act_fit_view.setStatusTip("Scale the view so the scene fits the window.")
        self._act_fit_view.triggered.connect(self._fit_view)
        m_view.addAction(self._act_fit_view)

        self._main_toolbar.addSeparator()
        self._main_toolbar.addAction(self._act_zoom_out)
        self._main_toolbar.addAction(self._act_zoom_in)
        self._main_toolbar.addAction(self._act_zoom_reset)
        self._main_toolbar.addAction(self._act_fit_view)

    def _update_undo_actions(self) -> None:
        self._act_undo.setEnabled(self._undo.qt_stack().canUndo())
        self._act_redo.setEnabled(self._undo.qt_stack().canRedo())

    def _update_title(self) -> None:
        title = "navit-osd-editor"
        if self._config is not None:
            title += f" — {self._config.root_path.name}"
        if not self._undo.is_clean():
            title += " *"
        self.setWindowTitle(title)

    def _on_screen_dims(self) -> None:
        self._screen.set_base_size(self._spin_w.value(), self._spin_h.value())
        if self._scene:
            self._scene.set_screen_model(self._screen)
        self._menu_preview.set_screen_model(self._screen)

    def _on_landscape(self, on: bool) -> None:
        self._screen.set_landscape(on)
        if self._scene:
            self._scene.set_screen_model(self._screen)
        self._menu_preview.set_screen_model(self._screen)

    def _on_grid_toggle(self, on: bool) -> None:
        self._settings.set_grid_enabled(on)
        if self._scene:
            self._scene.set_grid_enabled(on)

    def _on_grid_size(self, n: int) -> None:
        self._settings.set_grid_size(n)
        if self._scene:
            self._scene.set_grid_size(n)

    def _on_osd_cfg_preview(self, v: int) -> None:
        if self._scene:
            self._scene.set_osd_configuration(v)

    def _on_document_modified(self) -> None:
        if self._scene:
            self._scene.refresh_all_items()
        self._update_title()

    def _on_menu_changed(self) -> None:
        self._menu_tree.rebuild()
        self._update_title()

    def _on_menu_screen_selected(self, screen_name: str) -> None:
        sc = self._menu_model.get(screen_name)
        self._menu_preview.set_menu_screen(sc)

    def _load_menu_from_config(self) -> None:
        if self._config is None:
            self._menu_model = MenuModel()
            self._gui_elem = None
        else:
            self._gui_elem = find_gui_element(self._config.root)
            if self._gui_elem is None:
                self._menu_model = MenuModel()
            else:
                base = parse_gui_element(self._gui_elem)
                merged = merge_menu_screens(base, self._descriptor_load_result)
                self._menu_model = merge_runtime_dialogs(merged, self._descriptor_load_result)
        self._menu_tree.set_model(self._menu_model)
        self._menu_breadcrumb.set_model(self._menu_model)
        self._menu_screen_panel.set_model(self._menu_model)
        self._menu_preview.set_menu_screen(None)
        self._sync_onclick_warnings_ui()
        self._sync_internal_menu_dock()

    def _sync_internal_menu_dock(self) -> None:
        """Show either the menu tree or an explanation when no internal GUI is available."""
        tip_palette = (
            "The categories on the left (for example driver_break) list OSD types: drag one onto the "
            "canvas to place a widget. They do not create menu screens.\n\n"
            "To build or edit the internal menu (Settings, Plugins, and similar), use this dock after "
            "opening a navit.xml that contains a GUI block."
        )
        if self._config is None:
            self._menu_hint_body.setText(
                "No configuration open.\n\n"
                + tip_palette
                + "\n\n"
                "Use File -> Open (or the button below) and choose your navit.xml. "
                "Then use Edit -> Add Screen or right-click a screen in the tree for "
                "Add Child Screen, move, and rename."
            )
            self._btn_open_navit.setVisible(True)
            self._menu_stack.setCurrentWidget(self._menu_hint_page)
            self._act_add_screen.setEnabled(False)
            self._act_add_screen.setStatusTip(
                "Open a navit.xml with an internal GUI first. The left palette is for OSD widgets on the canvas only."
            )
            return
        if self._gui_elem is None:
            self._menu_hint_body.setText(
                "This file has no internal GUI block.\n\n"
                + tip_palette
                + "\n\n"
                "This navit.xml has no <gui type=\"internal\"> element, so there is nothing to show in the "
                "menu tree. Add that element (with menu CDATA) to the configuration, or open a different file."
            )
            self._btn_open_navit.setVisible(False)
            self._menu_stack.setCurrentWidget(self._menu_hint_page)
            self._act_add_screen.setEnabled(False)
            self._act_add_screen.setStatusTip(
                "Add a gui type=\"internal\" block to the configuration to edit the menu here."
            )
            return
        self._menu_stack.setCurrentWidget(self._menu_work_page)
        self._act_add_screen.setEnabled(True)
        self._act_add_screen.setStatusTip("Add a menu screen under a chosen parent (requires internal GUI).")

    def _add_menu_screen(self) -> None:
        if self._gui_elem is None:
            QMessageBox.information(
                self,
                "Internal menu",
                "Open a navit.xml that contains a <gui type=\"internal\"> block before adding menu screens. "
                "The OSD types on the left are only for placing widgets on the canvas.",
            )
            return
        add_screen_interactive(
            self,
            self._menu_model,
            self._undo,
            self._on_menu_changed,
            self._command_inventory,
            after_add=lambda n: self._menu_tree.scroll_to_screen(n),
        )

    def _descriptor_editor(self) -> None:
        def _on_export(d: dict[str, Any]) -> None:
            self._last_descriptor = d

        open_descriptor_editor_dialog(
            self,
            self._menu_model,
            self._collection,
            existing_descriptor=self._last_descriptor,
            on_export=_on_export,
        )

    def _preferences(self) -> None:
        dlg = PreferencesDialog(self._settings, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._load_plugin_types()
            self._palette.refresh_types()
            if self._config is not None:
                self._load_menu_from_config()
                self._menu_tree.rebuild()

    def _scale_layout(self) -> None:
        if len(self._collection) == 0:
            QMessageBox.information(self, "Scale layout", "No OSD elements to scale.")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Scale layout")
        vl = QVBoxLayout(dlg)
        form = QFormLayout()
        sw = QSpinBox()
        sw.setRange(16, 16000)
        sw.setValue(self._screen.width_px)
        sh = QSpinBox()
        sh.setRange(16, 16000)
        sh.setValue(self._screen.height_px)
        tw = QSpinBox()
        tw.setRange(16, 16000)
        tw.setValue(self._screen.width_px)
        th = QSpinBox()
        th.setRange(16, 16000)
        th.setValue(self._screen.height_px)
        form.addRow("Source width", sw)
        form.addRow("Source height", sh)
        form.addRow("Target width", tw)
        form.addRow("Target height", th)
        vl.addLayout(form)
        bb = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        vl.addWidget(bb)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        fsm = ScreenModel(sw.value(), sh.value(), self._screen.landscape)
        tsm = ScreenModel(tw.value(), th.value(), self._screen.landscape)
        old_snap = self._collection.snapshot_elements()
        scaled = LayoutScaler.scale(self._collection, fsm, tsm, self)
        new_snap = scaled.snapshot_elements()
        self._undo.push(
            ReplaceCollectionCommand(
                self._collection,
                old_snap,
                new_snap,
                on_changed=self._on_collection_replaced,
            )
        )

    def _on_collection_replaced(self) -> None:
        self._on_document_modified()

    def _export_osd_with_xinclude(self) -> None:
        if self._config is None:
            return
        r = QMessageBox.question(
            self,
            "Export OSD",
            "This writes the OSD file and adds or updates an xi:include in navit.xml "
            "(relative href from the directory of navit.xml). Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if r != QMessageBox.StandardButton.Yes:
            return
        start = str(self._config.root_path.parent / "navitOSD.xml")
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export navitOSD.xml",
            start,
            "XML (*.xml);;All files (*)",
        )
        if not path:
            return
        try:
            NavitOsdExporter.export(self._collection, Path(path), self._config)
        except Exception as e:
            QMessageBox.critical(self, "Export failed", str(e))
            return
        self.statusBar().showMessage(f"Exported and updated xi:include: {path}", 5000)

    def _sync_onclick_warnings_ui(self) -> None:
        if self._command_inventory is None:
            self._onclick_warnings = []
        else:
            self._onclick_warnings = validate_onclick_commands(self._menu_model, self._command_inventory)
        self._menu_tree.set_onclick_warnings(self._onclick_warnings)
        unk = sum(1 for w in self._onclick_warnings if w.warning_type == "unknown_command")
        lik = sum(1 for w in self._onclick_warnings if w.warning_type == "likely_dialog")
        kn = sum(1 for w in self._onclick_warnings if w.warning_type == "known_command")
        if unk:
            self._sb_onclick.setText(f" (!) {unk} unknown onclick ")
            self._sb_onclick.setVisible(True)
            self._sb_onclick.setToolTip(
                f"Onclick validation: {unk} unknown, {lik} likely dialog, {kn} known (click for details)"
                if (lik or kn)
                else f"{unk} unknown navit.*() onclick reference(s)"
            )
        else:
            self._sb_onclick.setVisible(False)
            self._sb_onclick.setToolTip("")

    def _show_onclick_warnings_dialog(self, warnings: list[OnclickWarning]) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("Onclick command validation")
        vl = QVBoxLayout(dlg)
        unk = sum(1 for w in warnings if w.warning_type == "unknown_command")
        lik = sum(1 for w in warnings if w.warning_type == "likely_dialog")
        kn = sum(1 for w in warnings if w.warning_type == "known_command")
        vl.addWidget(
            QLabel(f"Unknown: {unk} | Likely dialog: {lik} | Known: {kn}"),
        )
        lw = QListWidget()
        for w in warnings:
            line = f"[{w.warning_type}] {w.screen_name} / {w.item_src}: {w.onclick_value}"
            if w.command_name:
                line += f" (command {w.command_name})"
            lw.addItem(line)
            it = lw.item(lw.count() - 1)
            it.setToolTip(w.raw_context or w.onclick_value)
        vl.addWidget(lw)
        bb = QPushButton("Close")
        bb.clicked.connect(dlg.close)
        vl.addWidget(bb)
        dlg.resize(640, 400)
        dlg.exec()

    def _show_command_scan_results_dialog(
        self,
        root: Path,
        inv: CommandInventory,
        warnings: list[OnclickWarning],
    ) -> None:
        """Show C scan inventory plus onclick cross-check (menu may be empty)."""
        dlg = QDialog(self)
        dlg.setWindowTitle("Plugin source command scan")
        vl = QVBoxLayout(dlg)
        root_r = root.resolve()
        n = len(inv.commands)
        head = QLabel(
            f"Scanned directory:\n{root_r}\n\n"
            f"Registered command names found in .c files: {n}\n"
            '(plugin_register_navit_object_func, navit_add_func, and '
            '{ "name", command_cast } table entries.)'
        )
        head.setWordWrap(True)
        vl.addWidget(head)
        if n == 0:
            vl.addWidget(
                QLabel(
                    "No command registrations matched. CMake build directories "
                    "(…/build/navit) usually have no plugin .c files — use the source "
                    "tree, e.g. <checkout>/navit. For a full Navit checkout, the repo "
                    "root or the inner navit/ folder both work if they contain "
                    "navit/plugin/…/*.c."
                )
            )
        else:
            lw_cmds = QListWidget()
            for name in sorted(inv.commands.keys()):
                rc = inv.commands[name]
                try:
                    rel = str(rc.source_file.relative_to(root_r))
                except ValueError:
                    rel = str(rc.source_file)
                lw_cmds.addItem(f"{name}  —  {rel}:{rc.line_number}")
                it = lw_cmds.item(lw_cmds.count() - 1)
                it.setToolTip(rc.raw_context)
            cap = QLabel("Registered commands:")
            vl.addWidget(cap)
            lw_cmds.setMinimumHeight(220)
            vl.addWidget(lw_cmds)

        sep = QLabel(
            "Onclick cross-check (loaded menu only — open navit.xml to populate; "
            "empty here does not mean the C scan failed):"
        )
        sep.setWordWrap(True)
        vl.addWidget(sep)
        unk = sum(1 for w in warnings if w.warning_type == "unknown_command")
        lik = sum(1 for w in warnings if w.warning_type == "likely_dialog")
        kn = sum(1 for w in warnings if w.warning_type == "known_command")
        vl.addWidget(
            QLabel(f"Unknown: {unk} | Likely dialog: {lik} | Known: {kn}"),
        )
        lw_warn = QListWidget()
        for w in warnings:
            line = f"[{w.warning_type}] {w.screen_name} / {w.item_src}: {w.onclick_value}"
            if w.command_name:
                line += f" (command {w.command_name})"
            lw_warn.addItem(line)
            it = lw_warn.item(lw_warn.count() - 1)
            it.setToolTip(w.raw_context or w.onclick_value)
        lw_warn.setMinimumHeight(140)
        vl.addWidget(lw_warn)
        bb = QPushButton("Close")
        bb.clicked.connect(dlg.close)
        vl.addWidget(bb)
        dlg.resize(720, 560)
        dlg.exec()

    def _on_onclick_status_clicked(self) -> None:
        self._show_onclick_warnings_dialog(self._onclick_warnings)

    def _on_command_warning_clicked(self, w: object) -> None:
        if isinstance(w, OnclickWarning):
            self._show_onclick_warnings_dialog([w])

    def _scan_plugin_commands(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self,
            "Navit or plugin SOURCE folder (scan .c — use checkout root or navit/, not build/navit)",
        )
        if not path:
            return
        root = Path(path)
        if navit_path_looks_like_cmake_build_output(root):
            r = QMessageBox.warning(
                self,
                "Looks like a build directory",
                "This folder looks like CMake build output, not source — the command "
                "scan will usually find nothing. Prefer e.g. <repo>/navit.\n\n"
                "Continue anyway, or Cancel to pick another folder.",
                QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Ok,
                QMessageBox.StandardButton.Cancel,
            )
            if r == QMessageBox.StandardButton.Cancel:
                return
        self._command_inventory = scan_registered_commands(root)
        self._menu_tree.set_command_inventory(self._command_inventory)
        self._menu_screen_panel.set_command_inventory(self._command_inventory)
        self._sync_onclick_warnings_ui()
        self._show_command_scan_results_dialog(root, self._command_inventory, self._onclick_warnings)

    def _command_coverage_report(self) -> None:
        cdir = QFileDialog.getExistingDirectory(
            self,
            "Navit SOURCE tree (folder with .c files, e.g. …/navit — not build/navit)",
        )
        if not cdir:
            return
        base = Path(cdir)
        if navit_path_looks_like_cmake_build_output(base):
            r = QMessageBox.warning(
                self,
                "Looks like a build directory",
                "This folder matches Navit's CMake build/runtime layout (e.g. "
                "…/build/navit). It has navit.xml but usually no plugin .c sources, "
                "so the C scan will show 0 commands.\n\n"
                "For coverage, pick the source checkout directory that contains "
                "navit/plugin/…/*.c — typically:\n"
                "  <repo>/navit\n\n"
                "Continue anyway, or Cancel to choose a different folder.",
                QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Ok,
                QMessageBox.StandardButton.Cancel,
            )
            if r == QMessageBox.StandardButton.Cancel:
                return
        start_xml = str(_suggest_navit_shipped_xml(base))
        xml_path_str, _ = QFileDialog.getOpenFileName(
            self,
            "Navit shipped config (navit_shipped.xml) — optional; Cancel skips onclick column",
            start_xml,
            "Navit shipped XML (navit_shipped.xml) (*.xml);;All files (*)",
        )
        xml_path: Path | None = Path(xml_path_str) if xml_path_str else None
        xml_cmds: list[str] = []
        if xml_path is not None:
            try:
                xml_cmds = scan_navit_shipped_xml(xml_path)
            except Exception as e:
                QMessageBox.warning(self, "Could not parse XML", str(e))
                return
        inv = scan_registered_commands(base)
        self._command_inventory = inv
        self._menu_tree.set_command_inventory(self._command_inventory)
        self._menu_screen_panel.set_command_inventory(self._command_inventory)
        self._sync_onclick_warnings_ui()
        dialogs = self._descriptor_load_result.dialogs
        report = build_command_coverage_report(inv, dialogs, xml_cmds)
        dlg = QDialog(self)
        dlg.setWindowTitle("Command coverage (C vs descriptors vs XML)")
        vl = QVBoxLayout(dlg)
        te = QTextEdit()
        te.setReadOnly(True)
        f = QFont("Monospace")
        f.setStyleHint(QFont.StyleHint.Monospace)
        te.setFont(f)
        current: list[CommandCoverageReport] = [report]

        def rebuild_report() -> None:
            self._load_plugin_types()
            self._palette.refresh_types()
            if self._config is not None:
                self._load_menu_from_config()
            inv2 = scan_registered_commands(base)
            self._command_inventory = inv2
            self._menu_tree.set_command_inventory(self._command_inventory)
            self._menu_screen_panel.set_command_inventory(self._command_inventory)
            self._sync_onclick_warnings_ui()
            xml_cmds2: list[str] = []
            if xml_path is not None:
                try:
                    xml_cmds2 = scan_navit_shipped_xml(xml_path)
                except Exception as e:
                    QMessageBox.warning(dlg, "Could not parse XML", str(e))
                    return
            r = build_command_coverage_report(
                inv2, self._descriptor_load_result.dialogs, xml_cmds2
            )
            current[0] = r
            te.setPlainText(_coverage_dialog_plain_text(base, r))

        te.setPlainText(_coverage_dialog_plain_text(base, report))
        vl.addWidget(te)
        btn_row = QHBoxLayout()
        export_btn = QPushButton("Export as CSV…")
        refresh_btn = QPushButton("Refresh")
        close_btn = QPushButton("Close")

        def export_csv() -> None:
            start = str(base / "command_coverage.csv")
            path, _ = QFileDialog.getSaveFileName(
                dlg,
                "Export command coverage",
                start,
                "CSV (*.csv);;All files (*)",
            )
            if not path:
                return
            try:
                Path(path).write_text(
                    command_coverage_report_to_csv(current[0]), encoding="utf-8"
                )
            except OSError as e:
                QMessageBox.warning(dlg, "Export failed", str(e))

        export_btn.clicked.connect(export_csv)
        refresh_btn.clicked.connect(rebuild_report)
        close_btn.clicked.connect(dlg.close)
        btn_row.addWidget(export_btn)
        btn_row.addWidget(refresh_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(close_btn)
        vl.addLayout(btn_row)
        dlg.resize(720, 520)
        dlg.exec()

    def _source_diff(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Navit source directory")
        if not path:
            return
        src_model = scan_source_tree(Path(path))
        d = diff_models(src_model, self._menu_model)
        inv = scan_registered_commands(Path(path))
        d.onclick_warnings = validate_onclick_commands(self._menu_model, inv)
        dlg = QDialog(self)
        dlg.setWindowTitle("Menu: source scan vs XML")
        vl = QVBoxLayout(dlg)
        vl.addWidget(QLabel(d.summary()))
        detail = QLabel()
        lines: list[str] = []
        for x in sorted(d.only_in_source):
            lines.append(f"source only: {x}")
        for x in sorted(d.only_in_xml):
            lines.append(f"xml only: {x}")
        for n, (a, b) in sorted(d.screen_item_diffs.items()):
            lines.append(f"{n}: items {a} (source) vs {b} (xml)")
        detail.setText("\n".join(lines) if lines else "(no line items)")
        detail.setWordWrap(True)
        vl.addWidget(detail)
        bb = QPushButton("Close")
        bb.clicked.connect(dlg.close)
        vl.addWidget(bb)
        dlg.resize(520, 320)
        dlg.exec()

    def _fit_view(self) -> None:
        self._view.fit_scene_content()

    def _open_path(self, p: Path) -> None:
        self._settings.set_last_open_dir(str(p.parent))
        try:
            cfg = LoadedConfig(p)
        except Exception as e:
            QMessageBox.critical(self, "Open failed", str(e))
            return
        self._config = cfg
        self._replace_collection(OsdCollection.from_loaded_config(cfg, self))
        self._load_menu_from_config()
        self._view.setScene(self._build_scene())
        self._on_osd_cfg_preview(self._spin_osd_cfg.value())
        self._undo.clear()
        self._undo.set_clean()
        self._act_save.setEnabled(True)
        self._act_save_osd.setEnabled(True)
        self._act_revert.setEnabled(True)
        self._palette.refresh_types()
        self._settings.add_recent_file(str(p))
        self._rebuild_recent_menu()
        self._update_title()
        self._update_status_bar()
        self._fit_view()
        self._sync_delete_osd_action()

    def _open_file(self) -> None:
        start = self._settings.last_open_dir() or str(Path.home())
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open navit.xml",
            start,
            "Navit XML (*.xml);;All files (*)",
        )
        if not path:
            return
        self._open_path(Path(path))

    def _save_file(self) -> bool:
        if self._config is None:
            return True
        try:
            if self._gui_elem is not None:
                MenuHtmlWriter.write_to_gui_element(self._gui_elem, self._menu_model)
            self._config.save()
        except Exception as e:
            QMessageBox.critical(self, "Save failed", str(e))
            return False
        self._undo.set_clean()
        self.statusBar().showMessage("Saved.", 3000)
        self._update_title()
        return True

    def _save_osd_only(self) -> None:
        if self._config is None:
            return
        start = str(self._config.root_path.parent / "navitOSD.xml")
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save OSD fragment",
            start,
            "XML (*.xml);;All files (*)",
        )
        if not path:
            return
        try:
            NavitOsdExporter.export_osd_only(self._collection, Path(path))
        except Exception as e:
            QMessageBox.critical(self, "Export failed", str(e))
            return
        self.statusBar().showMessage(f"Wrote {path}", 3000)

    def _revert(self) -> None:
        if self._config is None:
            return
        if not self._undo.is_clean():
            r = QMessageBox.question(
                self,
                "Revert",
                "Discard unsaved changes and reload from disk?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if r != QMessageBox.StandardButton.Yes:
                return
        try:
            self._config.reload()
        except Exception as e:
            QMessageBox.critical(self, "Revert failed", str(e))
            return
        self._replace_collection(OsdCollection.from_loaded_config(self._config, self))
        self._load_menu_from_config()
        self._view.setScene(self._build_scene())
        self._on_osd_cfg_preview(self._spin_osd_cfg.value())
        self._undo.clear()
        self._undo.set_clean()
        self._update_title()
        self._update_status_bar()
        self._sync_delete_osd_action()

    def _sync_delete_osd_action(self) -> None:
        if not hasattr(self, "_act_delete_osd"):
            return
        if self._config is None or self._scene is None:
            self._act_delete_osd.setEnabled(False)
            return
        n = sum(1 for i in self._scene.selectedItems() if isinstance(i, OsdGraphicsItem))
        self._act_delete_osd.setEnabled(n > 0)

    def _delete_selected_osd_elements(self) -> None:
        if self._config is None or self._scene is None:
            return
        items = [i for i in self._scene.selectedItems() if isinstance(i, OsdGraphicsItem)]
        if not items:
            return
        rows: list[tuple[OsdElement, int, int]] = []
        for it in items:
            osd = it.osd_element
            el = osd.element
            p = el.getparent()
            if p is not None:
                rows.append((osd, id(p), p.index(el)))
        rows.sort(key=lambda r: (r[1], -r[2]))
        if len(rows) == 1:
            self._undo.push(RemoveOsdElementCommand(self._collection, self._config, rows[0][0]))
        else:
            self._undo.beginMacro(f"remove {len(rows)} OSD items")
            for osd, _pid, _idx in rows:
                self._undo.push(RemoveOsdElementCommand(self._collection, self._config, osd))
            self._undo.endMacro()
        self._scene.clearSelection()
        self._on_document_modified()
        self._update_status_bar()
        self._sync_delete_osd_action()

    def _on_palette_drop(self, osd_type: str) -> None:
        if self._config is None:
            QMessageBox.information(self, "Open a file", "Open navit.xml before adding OSD elements.")
            return
        self._undo.push(AddElementCommand(self._collection, self._config, osd_type))
        self._on_document_modified()

    def closeEvent(self, event) -> None:
        if not self._confirm_discard_unsaved():
            event.ignore()
            return
        self._settings.save_geometry(self)
        super().closeEvent(event)

    def _confirm_discard_unsaved(self) -> bool:
        if self._undo.is_clean():
            return True
        box = QMessageBox(self)
        box.setWindowTitle("Unsaved changes")
        box.setText("Save changes before closing?")
        save = box.addButton("Save", QMessageBox.ButtonRole.AcceptRole)
        discard = box.addButton("Discard", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked == save:
            return self._save_file()
        if clicked == discard:
            return True
        return False
