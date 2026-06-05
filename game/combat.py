import random
import math
from .item import get_penetration, apply_wear, item_damage, item_has_tag
from .shapes import SHAPES
from . import action_log
from .item import item_label
from . import message_log as msglog


def select_attack_limb(attacker):
    limbs = []
    for part in attacker.anatomy:
        shape = SHAPES.get(part["shape"])
        if shape and "原生武器" in shape.get("tags", {}):
            weight = 2 if part.get("持物") else 1
            limbs.extend([part] * weight)
        elif item_has_tag(part, "原生武器"):
            limbs.append(part)
    if not limbs:
        limbs = [p for p in attacker.anatomy if not p.get("_hidden")]
    return random.choice(limbs) if limbs else None


def apply_attack(weapon, attacker, defender):
    action_log.debug(f"COMBAT: {attacker.name}({attacker.x},{attacker.y}) -> {defender.name}({defender.x},{defender.y}) weapon={item_label(weapon)} str={attacker.strength}")
    pre_pen = get_penetration(weapon)
    orphans = []
    apply_wear(weapon, attacker.strength, defender.armor_defense, pre_pen, eject_target=orphans)

    post_pen = get_penetration(weapon)
    dmg = item_damage(weapon)

    effective_def = defender.armor_defense if defender.armor_hp > 0 else 0
    blocked = max(0, effective_def - post_pen)
    actual_absorbed = min(blocked, defender.armor_hp)
    defender.armor_hp -= actual_absorbed

    hp_dmg = dmg - actual_absorbed
    part_name = None
    if hp_dmg > 0:
        part_name = defender.take_damage(hp_dmg)

    angle_deg = random.uniform(-30, 30)
    angle_rad = math.radians(angle_deg)
    drift_dx = math.sin(angle_rad)
    drift_dy = -math.cos(angle_rad)

    defender.damage_floats.append({
        "armor": actual_absorbed,
        "hp": max(0, hp_dmg),
        "age": 0,
        "offset_top": len(defender.damage_floats),
        "dx": drift_dx,
        "dy": drift_dy,
    })

    weapon_name = item_label(weapon)
    part_label = part_name or "身体"
    if hp_dmg > 0:
        msg = f"{attacker.name}用{weapon_name}攻击了{defender.name}的{part_label}，造成了{round(hp_dmg, 1)}点伤害。"
    else:
        msg = f"{attacker.name}用{weapon_name}攻击了{defender.name}的{part_label}，但没造成伤害。"
    msglog.add(msg)

    return {
        "penetration": post_pen,
        "damage": dmg,
        "blocked": blocked,
        "absorbed": actual_absorbed,
        "hp_damage": max(0, hp_dmg),
        "orphans": orphans,
    }
