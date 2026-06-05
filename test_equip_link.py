"""验证手套和鞋的装备链路"""
import os
os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame
pygame.display.set_mode((1, 1))
pygame.font.init()

from game.engine import Engine
from game.item import make_item, item_has_tag
from game.shapes import SHAPES

e = Engine()
e.draw()
e.update()

glove = make_item("手套", "亚麻布", 0.2)
shoe = make_item("尖头鞋", "皮革", 0.3)
e.world.player.inventory.append(glove)
e.world.player.inventory.append(shoe)

assert item_has_tag(glove, "手套")
assert item_has_tag(shoe, "鞋具")
print("tag 链路正常")

p = e.world.player
limbs_with_equip = []
for idx, part in enumerate(p.anatomy):
    shape = SHAPES.get(part["shape"])
    if not shape or "装备" not in shape.get("tags", {}):
        continue
    name = part.get("_name") or f"{shape['name']}{idx}"
    limbs_with_equip.append(name)
    for sn, sd in shape.get("slots", {}).items():
        tm = sd.get("tag_match")
        if tm:
            print(f"  {name}.{sn}: tag_match={tm}")

print(f"可装备肢体: {limbs_with_equip}")
assert any("手" in n for n in limbs_with_equip), "手应可装备"
assert any("脚" in n for n in limbs_with_equip), "脚应可装备"
print("\n全部通过")
