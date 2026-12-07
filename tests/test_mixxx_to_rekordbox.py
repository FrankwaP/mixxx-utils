from pathlib import Path
from xml.etree import ElementTree as ET

from python_tools.mixxx_to_rekordbox import main

_IGNORE_TRACK_PROPERTIES = ["Comments"]


def _remove_ignore_fields(tree_root: ET.Element) -> ET.Element:
    collec = tree_root.find("COLLECTION")
    assert isinstance(collec, ET.Element)
    for elt in collec.findall("TRACK"):
        for ign_prop in _IGNORE_TRACK_PROPERTIES:
            elt.attrib.pop(ign_prop, None)
    return tree_root


# Source - https://stackoverflow.com/a/24349916
# Posted by Itamar, modified by community. See post 'Timeline' for change history
# Retrieved 2026-12-07, License - CC BY-SA 3.0


def assert_elements_equal(e1, e2):
    # https://stackoverflow.com/a/24349916
    assert e1.tag == e2.tag
    assert e1.text == e2.text
    assert e1.tail == e2.tail
    assert e1.attrib == e2.attrib
    assert len(e1) == len(e2)
    for c1, c2 in zip(e1, e2):
        assert_elements_equal(c1, c2)


def test_export_with_sqlite_rows(mixxx_to_rekordbox_config) -> None:
    main()

    xml_path = Path(mixxx_to_rekordbox_config.mixxx_to_rekordbox_xml)
    test_xml_path = Path(__file__).parent / Path("test-mixxx_to_rekordbox.xml")

    root = ET.parse(xml_path).getroot()
    assert isinstance(root, ET.Element)
    root = _remove_ignore_fields(root)

    test_root = ET.parse(test_xml_path).getroot()
    assert isinstance(test_root, ET.Element)
    test_root = _remove_ignore_fields(test_root)

    assert_elements_equal(root, test_root)
