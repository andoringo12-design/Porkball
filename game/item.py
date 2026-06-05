from .materials import MATERIALS
from .shapes import SHAPES
from . import action_log


def make_item(shape_name, material_name, size):
    shape = SHAPES[shape_name]
    material = MATERIALS[material_name]
    integrity_max = shape["integrity_base"] * size
    item = {
        "shape": shape_name,
        "material": material_name,
        "size": size,
        "_base_size": size,
        "qty": 1,
        "integrity": integrity_max,
    }
    for slot_name, slot_def in shape.get("slots", {}).items():
        max_items = slot_def.get("max_items")
        if max_items == 1:
            item[slot_name] = None
        else:
            item[slot_name] = []
    return item


def make_anatomy_part(shape_name, material_name, size):
    return make_item(shape_name, material_name, size)


SIZE_CATEGORIES = [
    (0.05, "极小"),
    (0.2, "小"),
    (0.5, "中"),
    (1.0, "大"),
    (2.0, "巨大"),
    (3.0, "特大"),
]

SIZE_CATEGORY_COLOSSAL = "极巨"


def _size_label(size):
    for threshold, label in SIZE_CATEGORIES:
        if size < threshold:
            return label
    return SIZE_CATEGORY_COLOSSAL


def item_effective_size(item):
    mat = MATERIALS.get(item["material"])
    if mat and mat["weight"] == 0:
        return 0.0
    size = item["size"]
    for sub in _get_slot_items(item):
        size += sub.get("size", 0)
    return size


def _get_slot_items(item):
    shape = SHAPES.get(item["shape"])
    if not shape:
        return []
    result = []
    for slot_name, slot_def in shape.get("slots", {}).items():
        if slot_def.get("weight_mult") == 0:
            continue
        max_items = slot_def.get("max_items")
        if max_items == 1:
            if item.get(slot_name) is not None:
                result.append(item[slot_name])
        else:
            result.extend(item.get(slot_name, []))
    return result


def item_label(item):
    custom = item.get("_name")
    if custom:
        return custom
    shape = SHAPES[item["shape"]]
    eff_size = item_effective_size(item)
    sz_label = _size_label(eff_size)
    size_names = shape.get("size_names", {})
    hide_material = shape.get("tags", {}).get("隐藏材料名", [])
    mat = item["material"]
    if sz_label in size_names:
        base = size_names[sz_label] if mat in hide_material else f"{mat}{size_names[sz_label]}"
    else:
        suffix = shape.get("suffix", item["shape"])
        base = f"{sz_label}{suffix}" if mat in hide_material else f"{sz_label}{mat}{suffix}"

    for slot_name, slot_def in shape.get("slots", {}).items():
        prefix_empty = slot_def.get("prefix_empty", "")
        prefix_filled = slot_def.get("prefix_filled", "")
        max_items = slot_def.get("max_items")
        if max_items == 1:
            has_content = item.get(slot_name) is not None
        else:
            has_content = bool(item.get(slot_name, []))
        if has_content:
            if prefix_filled:
                base = prefix_filled + base
        else:
            if prefix_empty:
                base = prefix_empty + base
    return base


def item_weight(item):
    w = item["size"] * MATERIALS[item["material"]]["weight"]
    for sub in _get_slot_items(item):
        w += item_weight(sub)
    return w


def item_own_weight(item):
    return item["size"] * MATERIALS[item["material"]]["weight"]


def total_carry_weight(entity):
    total = 0.0
    for item in entity.inventory:
        total += item_weight(item)
    for part in entity.anatomy:
        shape = SHAPES.get(part["shape"])
        if not shape:
            continue
        for sn, sd in shape.get("slots", {}).items():
            sub = part.get(sn)
            if sub is None:
                continue
            if sd.get("weight_mult") == 0:
                continue
            if sd.get("max_items") is None:
                for s in sub:
                    total += item_weight(s)
            else:
                total += item_weight(sub)
    return total


def item_integrity_max(item):
    return SHAPES[item["shape"]]["integrity_base"] * item["size"]


def item_damage(item):
    shape = SHAPES[item["shape"]]
    return shape.get("base_damage", 0) * item["size"]


def item_hardness(item):
    mat = MATERIALS.get(item.get("material", ""))
    return mat.get("hardness", 0) if mat else 0


def item_toughness(item):
    mat = MATERIALS.get(item.get("material", ""))
    base = mat.get("toughness", 0) if mat else 0
    shape = SHAPES.get(item["shape"])
    if not shape:
        return base
    return base


def _pen_mult(ratio):
    return ratio ** 0.5


def get_penetration(item):
    shape = SHAPES.get(item["shape"])
    if not shape:
        return 0.0
    pen_base = shape.get("penetration_base", 0)
    imax = item_integrity_max(item)
    ratio = item.get("integrity", 0) / imax if imax > 0 else 0
    return pen_base * _pen_mult(ratio)


def apply_support_damage(item, base_damage, eject_target=None):
    shape = SHAPES.get(item["shape"])
    remaining = base_damage
    if shape:
        for sn, sd in shape.get("slots", {}).items():
            support_tags = sd.get("tags", {}).get("支撑", [])
            if not support_tags:
                continue
            sub = item.get(sn)
            if sub is None:
                continue
            share = remaining * float(support_tags[0])
            sub["integrity"] = max(0, sub.get("integrity", 0) - share)
            remaining -= share
            if sub.get("integrity", 0) <= 0:
                check_integrity(sub, eject_target)
    return remaining


LETHAL_DAMAGE = 99999


def inflict_lethal_wound(part, eject_target=None):
    part["integrity"] = max(0, part.get("integrity", 0) - LETHAL_DAMAGE)
    wound_level = part.get("_tags", {}).get("伤势", 0)
    part.setdefault("_tags", {})["伤势"] = wound_level + 1
    check_integrity(part, eject_target)
    damage_orphans, _ = check_damaged_shape(part)
    if damage_orphans and eject_target is not None:
        eject_target.extend(damage_orphans)


def apply_wear(item, strength, armor_defense, pre_pen, eject_target=None):
    mat = MATERIALS.get(item["material"])
    if not mat:
        action_log.log_item_state("wear_no_mat", item)
        item["integrity"] = 0
        check_integrity(item, eject_target)
        return
    tough = item_toughness(item)
    hard = mat.get("hardness", 0)
    if tough == 0 and hard == 0:
        action_log.debug(f"apply_wear: hard={hard} tough={tough} -> integrity=0")
        action_log.log_item_state("wear_zero", item)
        item["integrity"] = 0
        check_integrity(item, eject_target)
        damage_orphans, _ = check_damaged_shape(item)
        if damage_orphans and eject_target is not None:
            action_log.debug(f"damaged_shape: {item['shape']} orphans={len(damage_orphans)}")
            eject_target.extend(damage_orphans)
        return
    base_wear = max(0, (strength + min(strength, max(0, armor_defense - pre_pen)) - hard) / tough) if tough > 0 else 999999
    action_log.log_item_state("wear_before", item)
    action_log.debug(f"apply_wear: strength={strength} armor={armor_defense} pre_pen={pre_pen} hard={hard} tough={tough} wear={base_wear:.2f}")
    base_wear = apply_support_damage(item, base_wear, eject_target)
    item["integrity"] = max(0, item.get("integrity", 0) - base_wear)
    action_log.log_item_state("wear_after", item)
    check_integrity(item, eject_target)
    damage_orphans, _ = check_damaged_shape(item)
    if damage_orphans and eject_target is not None:
        action_log.debug(f"damaged_shape: {item['shape']} orphans={len(damage_orphans)}")
        eject_target.extend(damage_orphans)


def _migrate_slots(old_shape, new_shape, item):
    new_slots = new_shape.get("slots", {})
    old_slots = old_shape.get("slots", {})
    orphans = []

    for sn, sd in old_slots.items():
        sub = item.get(sn)
        if sub is None:
            continue
        max_it = sd.get("max_items")
        subs = [sub] if max_it == 1 else list(sub)
        if not subs:
            item[sn] = None if max_it == 1 else []
            continue

        if sn in new_slots:
            tmax = new_slots[sn].get("max_items")
            if tmax == 1:
                item[sn] = subs[0]
                if len(subs) > 1:
                    orphans.extend(subs[1:])
            else:
                item[sn] = subs
            continue

        orphans.extend(subs)

        if sn not in new_slots:
            if sn in item:
                del item[sn]

    for sn, sd in new_slots.items():
        if sn not in item:
            max_items = sd.get("max_items")
            item[sn] = None if max_items == 1 else []

    for k in list(item.keys()):
        if k in ("shape", "material", "size", "_base_size", "qty", "integrity", "tags", "_tags", "_written", "_name", "_original_name", "_hidden"):
            continue
        if k not in new_slots:
            del item[k]

    return orphans


MIN_SHATTER_SIZE = 0.02


def shatter(item):
    chipped = round(item["size"] * 0.2, 4)
    item["size"] = round(item["size"] - chipped, 4)
    shape = SHAPES.get(item["shape"])
    if shape:
        item["integrity"] = shape["integrity_base"] * item["size"]
    action_log.log_item_state("shrink", item)
    if chipped >= MIN_SHATTER_SIZE:
        scrap = make_item("碎屑", item["material"], chipped)
        action_log.debug(f"shatter -> scrap size={chipped}")
        return scrap
    action_log.debug(f"shatter -> too small, no scrap (chipped={chipped} < {MIN_SHATTER_SIZE})")
    return None


def check_integrity(item, eject_target=None):
    while True:
        shape_def = SHAPES.get(item["shape"])
        if not (item.get("integrity", 0) <= 0):
            break
        deform = shape_def.get("deform") if shape_def else None
        if deform:
            target = deform["target"]
            if item["shape"] == target:
                break
            action_log.debug(f"deform: {item['shape']} -> {target}")
            target_shape = SHAPES.get(target)
            orphans = _migrate_slots(shape_def, target_shape, item) if shape_def and target_shape else []
            item["shape"] = target
            item["integrity"] = target_shape["integrity_base"] * item["size"]
            action_log.log_item_state("deformed", item)
            if orphans:
                filtered = []
                for o in orphans:
                    if item_has_tag(o, "镀层易碎"):
                        o["integrity"] = 0
                        check_integrity(o)
                    filtered.append(o)
                if eject_target is not None:
                    eject_target.extend(filtered)
        else:
            action_log.log_item_state("pre_shatter", item)
            scrap = shatter(item)
            if scrap is not None and eject_target is not None:
                action_log.debug(f"shatter scrap added to eject_target, material={scrap['material']} size={scrap['size']}")
                eject_target.append(scrap)
            break


def organ_scale(part):
    base = part.get("_base_size")
    if base and base > 0:
        return part["size"] / base
    return 1.0


def has_food_tag(item):
    return item_has_tag(item, "食物")


def get_nutrition_value(item):
    mat = MATERIALS.get(item.get("material", ""))
    if mat is not None:
        food_data = mat.get("tags", {}).get("食物", {})
        vals = food_data.get("营养成分")
        if vals:
            return float(vals[0])
    dyn_data = item.get("_tags", {}).get("食物", {})
    vals = dyn_data.get("营养成分")
    if vals:
        return float(vals[0])
    return 0


def item_has_tag(item, tag):
    mat = MATERIALS.get(item.get("material", ""))
    if mat and tag in mat.get("tags", {}):
        return True
    shape = SHAPES.get(item.get("shape", ""))
    if shape and tag in shape.get("tags", {}):
        return True
    if "_tags" in item and tag in item["_tags"]:
        return True
    return False


def item_add_tag(item, tag, data=None):
    if "_tags" not in item:
        item["_tags"] = {}
    item["_tags"][tag] = data or {}


def item_remove_tag(item, tag):
    if "_tags" in item:
        item["_tags"].pop(tag, None)
        if not item["_tags"]:
            del item["_tags"]


def check_damaged_shape(item):
    all_orphans = []
    while True:
        shape = SHAPES.get(item["shape"])
        if not shape:
            return (all_orphans, False)
        ds = shape.get("damaged_shape")
        if not ds:
            return (all_orphans, False)
        target = ds["target"]
        threshold = ds["threshold"]
        base = item.get("_base_size", item["size"])
        if base <= 0:
            return (all_orphans, False)
        ratio = item["size"] / base
        if ratio > threshold:
            return (all_orphans, False)
        if target == "摧毁":
            for sn in shape.get("slots", {}):
                sub = item.pop(sn, None)
                if sub is not None:
                    if isinstance(sub, list):
                        all_orphans.extend(sub)
                    else:
                        all_orphans.append(sub)
            item["_destroyed"] = True
            return (all_orphans, True)
        new_shape = SHAPES.get(target)
        if not new_shape:
            return (all_orphans, False)
        orphans = _migrate_slots(shape, new_shape, item)
        all_orphans.extend(orphans)
        item["shape"] = target
        item["_base_size"] = base * threshold
        current_size = max(item["size"], 0.001)
        integrity_max = new_shape.get("integrity_base", 1) * current_size
        if item.get("integrity", 0) > integrity_max:
            item["integrity"] = integrity_max
