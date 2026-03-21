# Golden reference XML files

Bundled fixtures (each file listed below must exist next to this README):

- `minimal_navit.xml` — single-file OSD round-trip
- `root_xinclude.xml` — root config that includes `fragment_osd.xml`
- `fragment_osd.xml` — OSD fragment for xi:include provenance and split save
- `cycle_a.xml` — mutual include fixture (pair with `cycle_b.xml`)
- `cycle_b.xml` — mutual include fixture (expect resolver error when combined)
- `menu_cdata.html` — internal menu HTML for parser tests
- `navit_with_gui_menu.xml` — full config with `<gui>` CDATA for integration tests

Tests compare semantic equivalence (e.g. OSD attributes), not byte-identical output.
