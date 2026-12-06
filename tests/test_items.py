"""Item map: the built-in example and the validation of edited maps."""

import pytest

from hcahps_lab.items import ITEMS_TOML, ItemsError, load_items, parse_items

S = load_items()
COMPOSITES = ["nurse_communication", "doctor_communication", "responsiveness",
              "medicine_information", "pain_management", "environment", "discharge_information"]


def edit(old, new, count=1):
    assert old in ITEMS_TOML, old
    return ITEMS_TOML.replace(old, new, count)


def test_default_map_matches_built_in_text():
    assert parse_items(ITEMS_TOML) == S


def test_composite_ids_and_order():
    assert [c.id for c in S.composites] == COMPOSITES


def test_item_count_and_roles():
    roles = [i.role for i in S.items]
    assert len(S.items) == 22
    assert roles.count("gate") == 4 and roles.count("overall") == 1
    assert roles.count("recommend") == 1 and roles.count("scored") == 16


def test_measures_are_composites_then_overall_then_recommend():
    ms = S.measures
    assert [m.id for m in ms] == [*COMPOSITES, "q_overall", "q_recommend"]
    assert [m.kind for m in ms][-3:] == ["composite", "overall", "recommend"]


@pytest.mark.parametrize("comp,n", [("nurse_communication", 3), ("doctor_communication", 3),
                                    ("responsiveness", 2), ("medicine_information", 2),
                                    ("pain_management", 2), ("environment", 2),
                                    ("discharge_information", 2)])
def test_items_per_composite(comp, n):
    m = next(m for m in S.measures if m.id == comp)
    assert len(m.items) == n


@pytest.mark.parametrize("scale,top,middle,bottom", [
    ("frequency", {4}, {3}, {1, 2}), ("rating", {9, 10}, {7, 8}, set(range(7))),
    ("recommend", {4}, {3}, {1, 2}), ("yesno", {1}, set(), {2})])
def test_scale_boxes(scale, top, middle, bottom):
    sc = S.scales[scale]
    assert (set(sc.top), set(sc.middle), set(sc.bottom)) == (top, middle, bottom)


@pytest.mark.parametrize("scale", ["frequency", "rating", "recommend", "yesno"])
def test_every_value_is_in_exactly_one_box(scale):
    sc = S.scales[scale]
    assert sorted(sc.top | sc.middle | sc.bottom) == sorted(sc.values)


@pytest.mark.parametrize("gate,followups", [
    ("g_call_button", ["q_call_button_wait"]), ("g_bathroom_help", ["q_bathroom_wait"]),
    ("g_new_medicine", ["q_med_purpose", "q_med_effects"]),
    ("g_had_pain", ["q_pain_controlled", "q_pain_staff"])])
def test_gate_followups(gate, followups):
    assert [i.id for i in S.items if i.gate == gate] == followups


def test_item_lookup_and_scale_of():
    assert S.item("q_overall").scale == "rating"
    assert S.scale_of("q_quiet_night").id == "frequency"
    with pytest.raises(KeyError):
        S.item("nope")


def test_item_ids_in_file_order():
    assert S.item_ids[0] == "q_nurse_courtesy" and S.item_ids[-1] == "q_recommend"


def test_labels_are_short_and_not_official_wording():
    assert all(len(i.label) <= 60 for i in S.items)
    assert "official" in ITEMS_TOML.lower() and "paraphrase" in ITEMS_TOML.lower()


def test_composite_labels_present():
    assert all(c.label for c in S.composites)


@pytest.mark.parametrize("bad,match", [
    ("[scales.frequency]", "no scales"),
])
def test_no_scales(bad, match):
    text = "\n".join(ln for ln in ITEMS_TOML.splitlines() if "scales" not in ln)
    with pytest.raises(ItemsError):
        parse_items(text)


def test_invalid_toml():
    with pytest.raises(ItemsError, match="not valid TOML"):
        parse_items("= nope")


@pytest.mark.parametrize("old,new,match", [
    ('top = [4]\nmiddle = [3]\nbottom = [1, 2]', 'top = [4]\nmiddle = [4]\nbottom = [1, 2]',
     "overlap"),
    ('top = [9, 10]', 'top = [9, 12]', "not in values"),
    ('top = [1]\nmiddle = []', 'top = []\nmiddle = []', "top-box"),
    ('values = [1, 2]', 'values = [1, 1]', "unique"),
    ('values = [1, 2]', 'values = "a"', "whole numbers"),
    ('scale = "yesno", composite = "discharge_information"',
     'scale = "ghost", composite = "discharge_information"', "unknown scale"),
    ('composite = "environment" },\n  { id = "q_quiet_night"',
     'composite = "nowhere" },\n  { id = "q_quiet_night"', "known composite"),
    ('gate = "g_call_button"', 'gate = "q_overall"', "not a gate"),
    ('role = "overall"', 'role = "mystery"', "unknown role"),
    ('id = "q_recommend"', 'id = "q_nurse_listen"', "duplicate item id"),
    ('id = "responsiveness"', 'id = "q_overall"', "repeats a composite id"),
    ('id = "environment"\nlabel = "Room and quiet"', 'id = "nurse_communication"\n'
     'label = "Room and quiet"', "duplicate composite"),
    ('role = "overall"', 'role = "recommend"', "exactly one"),
    ('role = "recommend"', 'role = "overall"', "exactly one"),
])
def test_bad_maps_are_rejected(old, new, match):
    with pytest.raises(ItemsError, match=match):
        parse_items(edit(old, new))


def test_composite_without_items_is_rejected():
    text = ITEMS_TOML.replace('[[composites]]\nid = "environment"',
                              '[[composites]]\nid = "empty_one"\nlabel = "x"\n\n'
                              '[[composites]]\nid = "environment"')
    with pytest.raises(ItemsError, match="has no items"):
        parse_items(text)


def test_gate_value_must_be_a_gate_code():
    with pytest.raises(ItemsError, match="gate_value"):
        parse_items(edit('gate = "g_call_button"', 'gate = "g_call_button", gate_value = 9'))


def test_gate_on_a_global_item_is_rejected():
    with pytest.raises(ItemsError):
        parse_items(edit('scale = "rating", role = "overall"',
                         'scale = "rating", role = "overall", gate = "g_call_button"'))


def test_composite_on_a_gate_item_is_rejected():
    with pytest.raises(ItemsError, match="cannot join"):
        parse_items(edit('{ id = "g_call_button", label = "Used the call button", scale = "yesno", '
                         'role = "gate"', '{ id = "g_call_button", label = "x", scale = "yesno", '
                         'role = "gate", composite = "environment"'))


def test_a_user_can_move_an_item_between_composites():
    s = parse_items(edit('{ id = "q_room_clean", label = "My room and bathroom were clean", '
                         'scale = "frequency", composite = "environment"',
                         '{ id = "q_room_clean", label = "My room and bathroom were clean", '
                         'scale = "frequency", composite = "responsiveness"'))
    assert "q_room_clean" in next(m for m in s.measures if m.id == "responsiveness").items


def test_load_items_reads_a_file(tmp_path):
    f = tmp_path / "i.toml"
    f.write_text(ITEMS_TOML, encoding="utf-8")
    assert load_items(f) == S


def test_load_items_missing_file(tmp_path):
    with pytest.raises(ItemsError, match="cannot read item map"):
        load_items(tmp_path / "nope.toml")


def test_schema_is_frozen():
    with pytest.raises(AttributeError):
        S.items = ()
