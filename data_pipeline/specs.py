from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SpecInfo:
    spec_id: int
    class_name: str
    spec_name: str
    role: str

    @property
    def metric(self) -> str:
        return get_metric_for_role(self.role)


def get_metric_for_role(role: str) -> str:
    if role == "healer":
        return "hps"
    return "dps"


ALL_SPECS: list[SpecInfo] = [
    SpecInfo(250, "DeathKnight", "Blood", "tank"),
    SpecInfo(251, "DeathKnight", "Frost", "dps"),
    SpecInfo(252, "DeathKnight", "Unholy", "dps"),
    SpecInfo(577, "DemonHunter", "Havoc", "dps"),
    SpecInfo(581, "DemonHunter", "Vengeance", "tank"),
    SpecInfo(102, "Druid", "Balance", "dps"),
    SpecInfo(103, "Druid", "Feral", "dps"),
    SpecInfo(104, "Druid", "Guardian", "tank"),
    SpecInfo(105, "Druid", "Restoration", "healer"),
    SpecInfo(1467, "Evoker", "Devastation", "dps"),
    SpecInfo(1468, "Evoker", "Preservation", "healer"),
    SpecInfo(1473, "Evoker", "Augmentation", "dps"),
    SpecInfo(253, "Hunter", "BeastMastery", "dps"),
    SpecInfo(254, "Hunter", "Marksmanship", "dps"),
    SpecInfo(255, "Hunter", "Survival", "dps"),
    SpecInfo(62, "Mage", "Arcane", "dps"),
    SpecInfo(63, "Mage", "Fire", "dps"),
    SpecInfo(64, "Mage", "Frost", "dps"),
    SpecInfo(268, "Monk", "Brewmaster", "tank"),
    SpecInfo(269, "Monk", "Windwalker", "dps"),
    SpecInfo(270, "Monk", "Mistweaver", "healer"),
    SpecInfo(65, "Paladin", "Holy", "healer"),
    SpecInfo(66, "Paladin", "Protection", "tank"),
    SpecInfo(70, "Paladin", "Retribution", "dps"),
    SpecInfo(256, "Priest", "Discipline", "healer"),
    SpecInfo(257, "Priest", "Holy", "healer"),
    SpecInfo(258, "Priest", "Shadow", "dps"),
    SpecInfo(259, "Rogue", "Assassination", "dps"),
    SpecInfo(260, "Rogue", "Outlaw", "dps"),
    SpecInfo(261, "Rogue", "Subtlety", "dps"),
    SpecInfo(262, "Shaman", "Elemental", "dps"),
    SpecInfo(263, "Shaman", "Enhancement", "dps"),
    SpecInfo(264, "Shaman", "Restoration", "healer"),
    SpecInfo(265, "Warlock", "Affliction", "dps"),
    SpecInfo(266, "Warlock", "Demonology", "dps"),
    SpecInfo(267, "Warlock", "Destruction", "dps"),
    SpecInfo(71, "Warrior", "Arms", "dps"),
    SpecInfo(72, "Warrior", "Fury", "dps"),
    SpecInfo(73, "Warrior", "Protection", "tank"),
]

SPEC_BY_ID: dict[int, SpecInfo] = {s.spec_id: s for s in ALL_SPECS}
