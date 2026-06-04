"""验证鞋和手套的 tag_match 链路"""
import os
os.environ['SDL_VIDEODRIVER'] = 'dummy'
import pygame
pygame.display.set_mode((1, 1))
pygame.font.init()

from game.item import make_item, item_has_tag
from game.shapes import SHAPES

# 1. 形状定义
for name in ("尖头鞋", "手套"):
    s = SHAPES.get(name)
    assert s, f"{name} 未在 SHAPES 中注册"
    print(f"  {name}: tags={s['tags']}")

# 2. item_has_tag 链路
shoe = make_item("尖头鞋", "皮革", 0.3)
glove = make_item("手套", "亚麻布", 0.2)
assert item_has_tag(shoe, "鞋具"), "尖头鞋应带鞋具tag"
assert item_has_tag(glove, "手套"), "手套应带手套tag"
assert not item_has_tag(glove, "鞋具"), "手套不应带鞋具tag"
print("  tag_match 链路正常")

# 3. slot 引用验证
for shape_name in ("操作肢体", "移动肢体"):
    shape = SHAPES[shape_name]
    for sn, sd in shape.get("slots", {}).items():
        tm = sd.get("tag_match")
        if tm:
            print(f"  {shape_name}.{sn}: tag_match={tm}")

# 4. 引擎右键菜单验证（模拟）
from game.engine import Engine
e = Engine()
e.draw(); e.update()

# 鞋放入背包
shoe2 = make_item("尖头鞋", "皮革", 0.3)
e.world.player.inventory.append(shoe2)

# 模拟右键点击该鞋
from game.renderer import get_item_at, _item_hit_zones
# 通过点击验证
hit = False
for zone in _item_hit_zones:
    if len(zone) >= 6 and zone[4] is shoe2:
        hit = True
        break
if not hit:
    # 手动构建菜单
    menu_items = []
    for idx, part in enumerate(e.world.player.anatomy):
        pshape = SHAPES.get(part["shape"])
        if not pshape or "装备" not in pshape.get("tags", {}):
            continue
        for sn, sd in pshape.get("slots", {}).items():
            group = sd.get("group")
            if group != "装备":
                continue
            tm = sd.get("tag_match")
            if tm and not any(item_has_tag(shoe2, t) for t in tm):
                continue
            sub_names = sd.get("tags", {}).get("子名", [])
            limb_label = part.get("_name") or f"肢体{idx+1}"
            label = limb_label + sub_names[0] if sub_names else limb_label
            menu_items.append((label, f"slot:{sn}:{idx}"))
    if menu_items:
        print(f"  鞋可装备槽位: {[m[0] for m in menu_items]}")
    else:
        print("  ❌ 鞋无可用装备槽位！")
        assert False, "tag_match 链路断裂"

print("\n全部通过")
