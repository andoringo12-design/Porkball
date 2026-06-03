import os
import logging
from logging.handlers import RotatingFileHandler
from .materials import MATERIALS
from .shapes import SHAPES

_LOG_DIR = os.path.join(os.path.dirname(__file__), "..", "debug_logs")
os.makedirs(_LOG_DIR, exist_ok=True)

_handler = RotatingFileHandler(
    os.path.join(_LOG_DIR, "debug.log"),
    maxBytes=1_048_576,
    backupCount=2,
    encoding="utf-8",
)
_handler.setFormatter(logging.Formatter("%(message)s"))

_logger = logging.getLogger("debug")
_logger.setLevel(logging.DEBUG)
_logger.addHandler(_handler)


def log(turn, entity_name, action_type, from_pos, to_pos):
    fx, fy = from_pos
    tx, ty = to_pos
    _logger.info("[TURN %d] %s %s (%s,%s) -> (%s,%s)", turn, entity_name, action_type, fx, fy, tx, ty)


def debug(msg):
    _logger.info("[DEBUG] %s", msg)


def log_item_state(label, item):
    shape_name = item.get("shape", "?")
    shape = SHAPES.get(shape_name)
    imax = shape["integrity_base"] * item.get("size", 0) if shape else 0
    _logger.info("[ITEM %s] shape=%s material=%s size=%.4f integrity=%.2f/%d",
                 label, shape_name, item.get("material", "?"),
                 item.get("size", 0), item.get("integrity", 0), imax)


def dump_materials():
    _logger.info("")
    _logger.info("=== 材质数值目录 ===")
    _logger.info("%-8s %-8s %-8s %-8s %-8s  %s", "名称", "硬度", "韧性", "重量", "颜色", "标签")
    _logger.info("-------- -------- -------- -------- --------  -----------------------------")
    for name, mat in MATERIALS.items():
        tags_str = ", ".join(mat.get("tags", {}).keys())
        _logger.info("%-8s %-8s %-8s %-8s %-8s  %s",
                     mat.get("name", name),
                     mat.get("hardness", "?"),
                     mat.get("toughness", "?"),
                     mat.get("weight", "?"),
                     mat.get("color", "?"),
                     tags_str)
    _logger.info("")


def dump_shapes():
    _logger.info("")
    _logger.info("=== 形状数值目录 ===")
    _logger.info("%-10s %-6s %-6s %-6s  %s", "名称", "基础伤害", "穿甲", "完整度", "标签/槽位")
    _logger.info("---------- ------ ------ ------  -----------------------------")
    for name, s in SHAPES.items():
        slots_info = ""
        slots = s.get("slots", {})
        if slots:
            slot_parts = []
            for sn, sd in slots.items():
                max_i = sd.get("max_items", "∞")
                if max_i is None:
                    max_i = "∞"
                sl = sd.get("tags", {}).get("比例", ["无"])[0]
                slot_parts.append(f"{sn}(x{max_i},上限{sl})")
            slots_info = " 槽:" + ",".join(slot_parts)
        tags_str = ", ".join(s.get("tags", {}).keys())
        integ = s.get("integrity_base", "?")
        if integ == 999999:
            integ = "无限"
        _logger.info("%-10s %-6s %-6s %-6s  %s%s",
                     s.get("name", name),
                     s.get("base_damage", "?"),
                     s.get("penetration_base", "?"),
                     integ,
                     tags_str,
                     slots_info)
    _logger.info("")


def dump_pockets_spec():
    _logger.info("")
    _logger.info("=== 口袋系统规范（文档参考 docs/pockets_spec.md）===")
    _logger.info("pocket = 形状的通用 slot 槽位，与器官的 slots 同系统")
    _logger.info("")
    _logger.info("数据结构:")
    _logger.info('  "slots": {')
    _logger.info('      "零件": {')
    _logger.info('          "max_items": 1,              # 单物品槽')
    _logger.info('          "size_match": 0.2,           # 子物品精确尺寸')
    _logger.info('          "size_tolerance": 0.001,     # 误差容忍')
    _logger.info('          "shape_match": ["棍型"],     # 子物品形状限制')
    _logger.info('          "algorithm": "柄材",         # 属性影响算法名')
    _logger.info('          "prefix_filled": "",         # 有子物品时前缀（空=不改名）')
    _logger.info('          "prefix_empty": "无柄",      # 无子物品时前缀')
    _logger.info('      }')
    _logger.info('  }')
    _logger.info("")
    _logger.info("算法（写死，按名引用）:")
    _logger.info("  柄材: 按外层与子物品的尺寸占比加权影响韧性")
    _logger.info("  表面: 按外层与子物品的尺寸占比加权影响外观/手感")
    _logger.info("")
    _logger.info("递归规则:")
    _logger.info("  子物品也可以有自己的 slots → 自底向上传播")
    _logger.info("  多个口袋按定义顺序链式叠加")
    _logger.info("")
    _logger.info("占用规则:")
    _logger.info("  max_items=1  → 单物品槽（持物、零件）")
    _logger.info("  max_items=∞  → 多物品槽（装备、进食）")
    _logger.info("  locked=True  → 玩家不可直接操作（进食槽通过菜单）")
    _logger.info("")


def dump_state(turn, entities):
    from .item import item_label
    _logger.info("")
    _logger.info("=== TURN %d STATE ===", turn)
    for e in entities:
        parts_info = []
        for part in e.anatomy:
            s = part["shape"]
            pshape = SHAPES.get(part["shape"])
            if pshape:
                for sn, sd in pshape.get("slots", {}).items():
                    sub = part.get(sn)
                    if sub is not None:
                        if sd.get("max_items") == 1:
                            s += f" {sn}:{item_label(sub)}"
                        else:
                            items_in_slot = [item_label(x) for x in sub]
                            if items_in_slot:
                                s += f" {sn}:{','.join(items_in_slot)}"
            parts_info.append(s)
        line = (
            f"  {e.name} B{e.body_size} "
            f"({e.x},{e.y}) "
            f"faction={e.faction} "
            f"hp={e.hp:.1f}/{e.max_hp} "
            f"wounds={e.wounds}/{e.max_wounds} "
            f"energy={e.energy:.2f}/{e.speed} "
            f"armor={e.armor_hp:.0f}/{e.armor_defense} "
            f"anatomy=[{'; '.join(parts_info)}]"
        )
        if e.inventory:
            line += f" inv=[{', '.join(item_label(x) for x in e.inventory)}]"
        if e.nutrition_max > 0:
            line += f" nutrition={e.nutrition:.0f}/{e.nutrition_max}"
        _logger.info(line)
