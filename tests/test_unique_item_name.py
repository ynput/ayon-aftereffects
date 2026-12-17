from types import SimpleNamespace

import pytest

from ayon_aftereffects.api.lib import get_unique_item_name
from ayon_aftereffects.api.plugin import AfterEffectsLoader
from ayon_aftereffects.api.ws_stub import AfterEffectsServerStub

ICON = AfterEffectsServerStub.LOADED_ICON


@pytest.mark.parametrize(
    ("existing", "expected"),
    [
        pytest.param([], "sh010_plate_001", id="first_item_gets_001"),
        pytest.param(
            ["sh010_plate_001"], "sh010_plate_002", id="one_existing"
        ),
        pytest.param(
            ["sh010_plate_001", "sh010_plate_003"],
            "sh010_plate_004",
            id="gap_after_delete_does_not_repeat_003",
        ),
        pytest.param(
            ["sh010_plate_003", "sh010_plate_001"],
            "sh010_plate_004",
            id="listed_out_of_order",
        ),
        pytest.param(
            ["sh010_plate_001", "sh010_plate_old"],
            "sh010_plate_002",
            id="text_suffix_is_ignored",
        ),
        pytest.param(
            ["sh010_plate_²"],
            "sh010_plate_001",
            id="non_decimal_digit_is_ignored",
        ),
        pytest.param(
            ["sh010_plate"],
            "sh010_plate_001",
            id="name_without_suffix_is_ignored",
        ),
        pytest.param(
            ["sh020_plate_007", "sh010_plate_extra_005", "sh010_plateB_009"],
            "sh010_plate_001",
            id="other_base_names_are_ignored",
        ),
        pytest.param(["sh010_plate_999"], "sh010_plate_1000", id="past_999"),
        pytest.param(
            ["sh010_plate_1000"], "sh010_plate_1001", id="four_digit_suffix"
        ),
    ],
)
def test_get_unique_item_name(existing, expected):
    assert get_unique_item_name(existing, "sh010_plate") == expected


def test_loaded_icon_is_ignored_when_comparing_names():
    stub = SimpleNamespace(LOADED_ICON=ICON)
    items = [
        SimpleNamespace(name=f"{ICON}sh010_plate_001"),
        SimpleNamespace(name=f"{ICON}sh010_plate_002"),
    ]
    loader = AfterEffectsLoader()
    name = loader._get_unique_loaded_item_name(stub, items, "sh010_plate")
    assert name == "sh010_plate_003"
