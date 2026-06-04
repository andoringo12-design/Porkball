"""诊断：侧栏物品点击链路"""
import os
os.environ['SDL_VIDEODRIVER'] = 'dummy'
import pygame
pygame.display.set_mode((1, 1))
pygame.font.init()

from game.engine import Engine
import game.renderer as renderer
from game.shapes import SHAPES


def log(msg):
    print(f"[TEST] {msg}")

e = Engine()
e.draw(); e.update()
renderer.push_panel("backpack")

# 器官面板
renderer._side_panel = "organ"
e.draw()

# 看 _item_hit_zones 里有哪些侧栏相关的条目
anatomy_hits = [(i, zone) for i, zone in enumerate(renderer._item_hit_zones)
                if len(zone) >= 6 and zone[5] in ("anatomy", "header", "slot_header")
                and isinstance(zone[4], str) and zone[4].startswith("side_")]
inventory_hits = [(i, zone) for i, zone in enumerate(renderer._item_hit_zones)
                  if len(zone) >= 6 and zone[5] == "inventory"]

log(f"总 _item_hit_zones 数量: {len(renderer._item_hit_zones)}")
log(f"侧栏相关 hit zones: {len(anatomy_hits)}")
log(f"背包栏 hit zones: {len(inventory_hits)}")

if anatomy_hits:
    for i, (idx, zone) in enumerate(anatomy_hits[:5]):
        x, y, w, h, item, ctx = zone
        log(f"  侧栏[{i}]: rect=({x},{y},{w},{h}) ctx={ctx} item_type={type(item).__name__}")

# 找侧栏中可点击的物品（ctx="anatomy" 且有实际 item）
clickable_side = [(idx, zone) for idx, zone in enumerate(renderer._item_hit_zones)
                  if len(zone) >= 6 and zone[5] == "anatomy" and zone[4] is not None]
log(f"侧栏可点击物品: {len(clickable_side)}")

if clickable_side:
    idx, (x, y, w, h, item, ctx) = clickable_side[0]
    cx, cy = x + w//2, y + h//2
    log(f"点击侧栏物品: 坐标({cx},{cy}), 区域({x},{y},{w},{h})")
    consumed, action = renderer.route_click(cx, cy)
    log(f"  consumed={consumed} action={action}")
    assert consumed, "点击应被消费"
    assert action and action[0] == "backpack_item", f"应返回backpack_item，实际={action}"
    log(f"  ✅ 侧栏物品可点击")

    # 再试一个子槽位 header
    slot_hits = [(idx, zone) for idx, zone in enumerate(renderer._item_hit_zones)
                 if len(zone) >= 6 and zone[5] == "slot_header"
                 and isinstance(zone[4], str) and "side_organ" in zone[4]]
    if slot_hits:
        idx, (x, y, w, h, item, ctx) = slot_hits[0]
        cx, cy = x + w//2, y + h//2
        log(f"点击侧栏slot_header: 坐标({cx},{cy})")
        consumed, action = renderer.route_click(cx, cy)
        log(f"  consumed={consumed} action={action}")
        assert consumed, "点击应被消费"
        log(f"  ✅ 侧栏slot_header可点击")

    # 再试 header (折叠箭头)
    header_hits = [(idx, zone) for idx, zone in enumerate(renderer._item_hit_zones)
                   if len(zone) >= 6 and zone[5] == "header"
                   and isinstance(zone[4], str) and zone[4].startswith("side_organ_")]
    if header_hits:
        idx, (x, y, w, h, item, ctx) = header_hits[0]
        cx, cy = x + w//2, y + h//2
        log(f"点击侧栏header箭头: 坐标({cx},{cy})")
        before = renderer._backpack_collapsed.copy()
        consumed, action = renderer.route_click(cx, cy)
        log(f"  consumed={consumed} action={action}")
        after = renderer._backpack_collapsed
        if len(after) != len(before):
            log(f"  ✅ 折叠状态已切换")
        else:
            log(f"  ⚠️ 折叠状态未变化")
else:
    log("⚠️ 未找到可点击的侧栏物品")
    # 列出所有 anatomy 相关
    all_anatomy = [(i, zone) for i, zone in enumerate(renderer._item_hit_zones)
                   if len(zone) >= 6 and (zone[5] in ("anatomy", "header", "slot_header"))]
    for i, (idx, zone) in enumerate(all_anatomy[:10]):
        x, y, w, h, item, ctx = zone
        log(f"  [{i}] ({x},{y},{w},{h}) ctx={ctx} item={type(item).__name__}:{str(item)[:40]}")

log("")
log("=== 诊断完成 ===")
