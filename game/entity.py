from .shapes import SHAPES
from .item import item_damage, get_penetration, apply_support_damage, inflict_lethal_wound, check_integrity, item_has_tag
import hashlib
import random
import time

HP_BASE = 5


class Piece:
    def __init__(self, x, y, speed, name, color, body_size=3, max_wounds=1,
                 mind=5, physique=5, strength=5):
        self.x = x
        self.y = y
        self.speed = speed
        self.name = name
        self.color = color
        self._body_size = body_size
        self.mind = mind
        self.physique = physique
        self._strength = strength
        self.energy = 0.0
        self.behavior = None
        self.max_hp = HP_BASE + physique * body_size
        self.hp = self.max_hp
        self.max_wounds = max_wounds
        self.wounds = 0
        self.dead = False
        self.inventory = []
        self.anatomy = []
        self.armor_defense = 0
        self.armor_hp = 0
        self.nutrition = 0
        self.nutrition_max = 0
        self.faction = "中立"
        self.damage_floats = []
        self.hit_by = None

        raw = f"{name}_{time.time_ns()}"
        tag = hashlib.md5(raw.encode()).hexdigest()[:6]
        self.uid = f"{name}_{tag}"

    def _scale_anatomy(self):
        for part in self.anatomy:
            base = part.get("_base_size", part["size"])
            part["_base_size"] = base
            ratio = self._body_size
            part["size"] = base * ratio
            if "integrity" in part:
                shape = SHAPES.get(part["shape"])
                if shape:
                    part["integrity"] = round(shape["integrity_base"] * base * ratio, 2)
            for organ in part.get("器官", []):
                obase = organ.get("_base_size", organ["size"])
                organ["_base_size"] = obase
                organ["size"] = obase * ratio
                if "integrity" in organ:
                    shape = SHAPES.get(organ["shape"])
                    if shape:
                        organ["integrity"] = round(shape["integrity_base"] * obase * ratio, 2)

    @property
    def body_size(self):
        return self._body_size

    @body_size.setter
    def body_size(self, value):
        if value != self._body_size:
            self._body_size = value
            self._scale_anatomy()

    @property
    def strength(self):
        return self._strength

    @strength.setter
    def strength(self, value):
        self._strength = value

    def can_act(self):
        return self.energy >= self.speed

    def spend_energy(self):
        self.energy = 0

    def take_damage(self, amount):
        if self.dead:
            return None

        candidates = []
        for part in self.anatomy:
            if part.get("_destroyed") or part.get("_hidden"):
                continue
            candidates.append(part)

        chosen = None
        if candidates:
            total_size = sum(c.get("size", 0) for c in candidates)
            if total_size > 0:
                r = random.uniform(0, total_size)
                cumulative = 0.0
                chosen = candidates[0]
                for c in candidates:
                    cumulative += c.get("size", 0)
                    if r <= cumulative:
                        chosen = c
                        break
                integrity_dmg = round(amount * 3, 2)
                integrity_dmg = apply_support_damage(chosen, integrity_dmg)
                chosen["integrity"] = max(0, chosen.get("integrity", 0) - integrity_dmg)
                check_integrity(chosen)

        self.hp = round(self.hp - amount, 2)
        if self.hp <= 0:
            self.wounds += 1
            if candidates:
                target = random.choice(candidates)
                inflict_lethal_wound(target)
            self.hp = self.max_hp // 2
            if self.wounds >= self.max_wounds:
                self.dead = True
                self.hp = 0

        if chosen is not None:
            shape = SHAPES.get(chosen["shape"])
            if shape:
                return shape.get("name", chosen["shape"])
            return chosen["shape"]
        return None

    def get_attack(self):
        for part in self.anatomy:
            shape = SHAPES.get(part["shape"])
            if shape and "原生武器" in shape.get("tags", {}):
                source = part.get("持物") or part
                dmg = item_damage(source)
                pen = get_penetration(source)
                name = part.get("_name", part.get("name", "手"))
                return {"name": name, "damage": dmg, "penetration": pen}
            if item_has_tag(part, "原生武器"):
                source = part.get("持物") or part
                dmg = item_damage(source)
                pen = get_penetration(source)
                name = part.get("_name", part.get("name", "手"))
                return {"name": name, "damage": dmg, "penetration": pen}
        for part in self.anatomy:
            source = part.get("持物") or part
            dmg = item_damage(source)
            pen = get_penetration(source)
            name = part.get("_name", part.get("name", "手"))
            return {"name": name, "damage": dmg, "penetration": pen}
        return None

    def is_hostile_to(self, other):
        return (self.faction == "玩家" and other.faction == "敌对") or \
               (self.faction == "敌对" and other.faction == "玩家")


def find_organ(entity, shape_name):
    for part in entity.anatomy:
        if part["shape"] == shape_name:
            return part
        for o in part.get("器官", []):
            if o["shape"] == shape_name:
                return o
    return None