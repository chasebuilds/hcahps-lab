"""The item and composite map, user-editable TOML.

Item labels are short paraphrases written for this tool. They are not the official survey
wording, and the grouping into composites is an example you are meant to edit.
A composite top-box rate is the mean of its items' top-box rates (each item over the people who
answered it); its n is the smallest item n. Middle and bottom are computed the same way.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

ITEMS_TOML = """# hcahps-lab item map. Labels are short paraphrases, not official survey wording.
# role: scored (default), gate, overall or recommend. A follow-up names its gate; when the gate
# answer is not gate_value (default 1, yes), the follow-up should be blank (HC008 if it is not).
items = [
  { id = "q_nurse_courtesy", label = "Nurses were courteous", scale = "frequency", composite = "nurse_communication" },
  { id = "q_nurse_listen", label = "Nurses listened to me", scale = "frequency", composite = "nurse_communication" },
  { id = "q_nurse_explain", label = "Nurses explained things clearly", scale = "frequency", composite = "nurse_communication" },
  { id = "q_doc_courtesy", label = "Doctors were courteous", scale = "frequency", composite = "doctor_communication" },
  { id = "q_doc_listen", label = "Doctors listened to me", scale = "frequency", composite = "doctor_communication" },
  { id = "q_doc_explain", label = "Doctors explained things clearly", scale = "frequency", composite = "doctor_communication" },
  { id = "g_call_button", label = "Used the call button", scale = "yesno", role = "gate" },
  { id = "q_call_button_wait", label = "Help came soon after I called", scale = "frequency", composite = "responsiveness", gate = "g_call_button" },
  { id = "g_bathroom_help", label = "Needed help getting to the bathroom", scale = "yesno", role = "gate" },
  { id = "q_bathroom_wait", label = "That help came soon enough", scale = "frequency", composite = "responsiveness", gate = "g_bathroom_help" },
  { id = "g_new_medicine", label = "Was given a new medicine", scale = "yesno", role = "gate" },
  { id = "q_med_purpose", label = "Staff said what the medicine was for", scale = "frequency", composite = "medicine_information", gate = "g_new_medicine" },
  { id = "q_med_effects", label = "Staff described side effects plainly", scale = "frequency", composite = "medicine_information", gate = "g_new_medicine" },
  { id = "g_had_pain", label = "Had pain during the stay", scale = "yesno", role = "gate" },
  { id = "q_pain_controlled", label = "My pain was well controlled", scale = "frequency", composite = "pain_management", gate = "g_had_pain" },
  { id = "q_pain_staff", label = "Staff did what they could about pain", scale = "frequency", composite = "pain_management", gate = "g_had_pain" },
  { id = "q_room_clean", label = "My room and bathroom were clean", scale = "frequency", composite = "environment" },
  { id = "q_quiet_night", label = "The area around my room was quiet at night", scale = "frequency", composite = "environment" },
  { id = "q_discharge_plan", label = "Staff helped me plan for care after leaving", scale = "yesno", composite = "discharge_information" },
  { id = "q_discharge_symptoms", label = "I got written information on symptoms to watch", scale = "yesno", composite = "discharge_information" },
  { id = "q_overall", label = "Overall rating, 9 or 10", scale = "rating", role = "overall" },
  { id = "q_recommend", label = "Would definitely recommend", scale = "recommend", role = "recommend" },
]

# A scale lists the allowed answer codes and which of them are top, middle and bottom box.

[scales.frequency]
values = [1, 2, 3, 4]
top = [4]
middle = [3]
bottom = [1, 2]

[scales.rating]
values = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
top = [9, 10]
middle = [7, 8]
bottom = [0, 1, 2, 3, 4, 5, 6]

[scales.recommend]
values = [1, 2, 3, 4]
top = [4]
middle = [3]
bottom = [1, 2]

[scales.yesno]
values = [1, 2]
top = [1]
middle = []
bottom = [2]

[[composites]]
id = "nurse_communication"
label = "Nurse communication"

[[composites]]
id = "doctor_communication"
label = "Doctor communication"

[[composites]]
id = "responsiveness"
label = "Staff responsiveness"

[[composites]]
id = "medicine_information"
label = "Medicine information"

[[composites]]
id = "pain_management"
label = "Pain management"

[[composites]]
id = "environment"
label = "Room and quiet"

[[composites]]
id = "discharge_information"
label = "Discharge information"

"""

ROLES = ("scored", "gate", "overall", "recommend")


class ItemsError(ValueError):
    """The item map is unreadable or inconsistent."""


@dataclass(frozen=True)
class Scale:
    id: str
    values: tuple[int, ...]
    top: frozenset[int]
    middle: frozenset[int]
    bottom: frozenset[int]


@dataclass(frozen=True)
class Item:
    id: str
    label: str
    scale: str
    role: str
    composite: str
    gate: str
    gate_value: int


@dataclass(frozen=True)
class Composite:
    id: str
    label: str


@dataclass(frozen=True)
class Measure:
    id: str
    label: str
    kind: str  # composite, overall or recommend
    items: tuple[str, ...]

    @property
    def short(self) -> str:
        """A one-word column header: Overall, Recommend, or the label's first word."""
        return {"overall": "Overall", "recommend": "Recommend"}.get(self.kind,
                                                                     self.label.split()[0])


@dataclass(frozen=True)
class Schema:
    scales: dict[str, Scale]
    composites: tuple[Composite, ...]
    items: tuple[Item, ...]

    def item(self, item_id: str) -> Item:
        for it in self.items:
            if it.id == item_id:
                return it
        raise KeyError(item_id)

    def scale_of(self, item_id: str) -> Scale:
        return self.scales[self.item(item_id).scale]

    @property
    def measures(self) -> tuple[Measure, ...]:
        out = [Measure(c.id, c.label, "composite",
                       tuple(i.id for i in self.items if i.composite == c.id))
               for c in self.composites]
        for role in ("overall", "recommend"):
            it = next(i for i in self.items if i.role == role)
            out.append(Measure(it.id, it.label, role, (it.id,)))
        return tuple(out)

    @property
    def item_ids(self) -> tuple[str, ...]:
        return tuple(i.id for i in self.items)


def _ints(raw: object, where: str) -> tuple[int, ...]:
    if (not isinstance(raw, list)
            or not all(isinstance(v, int) and not isinstance(v, bool) for v in raw)):
        raise ItemsError(f"{where} must be a list of whole numbers")
    return tuple(raw)


def parse_items(text: str) -> Schema:
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise ItemsError(f"item map is not valid TOML: {e}") from e
    scales: dict[str, Scale] = {}
    for sid, body in (raw.get("scales") or {}).items():
        if not isinstance(body, dict):
            raise ItemsError(f"scale {sid} must be a table")
        values = _ints(body.get("values"), f"scale {sid} values")
        top, mid, bot = (frozenset(_ints(body.get(k), f"scale {sid} {k}"))
                         for k in ("top", "middle", "bottom"))
        if len(set(values)) != len(values) or not values:
            raise ItemsError(f"scale {sid} values must be non-empty and unique")
        if len(top) + len(mid) + len(bot) != len(top | mid | bot):
            raise ItemsError(f"scale {sid} boxes overlap")
        if not (top | mid | bot) <= set(values):
            raise ItemsError(f"scale {sid} has a box code that is not in values")
        if not top:
            raise ItemsError(f"scale {sid} needs at least one top-box code")
        scales[sid] = Scale(sid, values, top, mid, bot)
    if not scales:
        raise ItemsError("no scales defined")
    comps: list[Composite] = []
    for c in raw.get("composites") or []:
        if not isinstance(c, dict) or not c.get("id") or not c.get("label"):
            raise ItemsError("every composite needs an id and a label")
        comps.append(Composite(str(c["id"]), str(c["label"])))
    if not comps:
        raise ItemsError("no composites defined")
    if len({c.id for c in comps}) != len(comps):
        raise ItemsError("duplicate composite id")
    items: list[Item] = []
    for r in raw.get("items") or []:
        if not isinstance(r, dict) or not r.get("id") or not r.get("scale"):
            raise ItemsError("every item needs an id and a scale")
        role = str(r.get("role", "scored"))
        if role not in ROLES:
            raise ItemsError(f"item {r['id']} has unknown role {role}")
        gv = r.get("gate_value", 1)
        if isinstance(gv, bool) or not isinstance(gv, int):
            raise ItemsError(f"item {r['id']} gate_value must be a whole number")
        items.append(Item(str(r["id"]), str(r.get("label", r["id"])), str(r["scale"]), role,
                          str(r.get("composite", "")), str(r.get("gate", "")), gv))
    ids = [i.id for i in items]
    if len(set(ids)) != len(ids):
        raise ItemsError("duplicate item id")
    if set(ids) & {c.id for c in comps}:
        raise ItemsError("an item id repeats a composite id")
    gates = {i.id for i in items if i.role == "gate"}
    for it in items:
        if it.scale not in scales:
            raise ItemsError(f"item {it.id} uses unknown scale {it.scale}")
        if it.role == "scored" and it.composite not in {c.id for c in comps}:
            raise ItemsError(f"item {it.id} needs a known composite")
        if it.role != "scored" and it.composite:
            raise ItemsError(f"item {it.id} has a role that cannot join a composite")
        if it.gate and it.gate not in gates:
            raise ItemsError(f"item {it.id} names a gate that is not a gate item")
        if it.gate and it.role != "scored":
            raise ItemsError(f"item {it.id} is gated but not scored")
        if it.gate and it.gate_value not in scales[next(
                g.scale for g in items if g.id == it.gate)].values:
            raise ItemsError(f"item {it.id} gate_value is not a code of its gate scale")
    for role in ("overall", "recommend"):
        if sum(1 for i in items if i.role == role) != 1:
            raise ItemsError(f"exactly one {role} item is required")
    for c in comps:
        if not any(i.composite == c.id for i in items):
            raise ItemsError(f"composite {c.id} has no items")
    return Schema(scales, tuple(comps), tuple(items))


def load_items(path: str | Path | None = None) -> Schema:
    if path is None:
        return parse_items(ITEMS_TOML)
    try:
        return parse_items(Path(path).read_text(encoding="utf-8"))
    except OSError as e:
        raise ItemsError(f"cannot read item map {path}: {e.strerror}") from e
