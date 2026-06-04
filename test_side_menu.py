"""验证侧栏菜单系统"""
import os
os.environ['SDL_VIDEODRIVER'] = 'dummy'
import pygame
pygame.display.set_mode((1, 1))
pygame.font.init()

from game.engine import Engine
import game.renderer as renderer


def plog(msg):
    print(f"[TEST] {msg}")

def btn_xy():
    bx, by, bw, bh = renderer._nearby_toggle_rect
    return bx + bw//2, by + bh//2

def menu_item_xy(idx):
    item = renderer._side_menu["items"][idx]
    rx, ry, rw, rh = item["rect"]
    return rx + rw//2, ry + rh//2


plog("=== 初始状态 ===")
e = Engine()
e.draw(); e.update()
plog(f"_side_panel = {renderer._side_panel}")
assert renderer._side_panel == "nearby"

plog("")
plog("=== 打开背包 ===")
renderer.push_panel("backpack")
e.draw()
plog(f"z_stack = {renderer._z_stack}")

plog("")
plog("=== 场景1: 点M按钮 -> 弹出菜单 ===")
cx, cy = btn_xy()
c, a = renderer.route_click(cx, cy)
plog(f"consumed={c} menu_open={renderer._side_menu is not None}")
assert c and renderer._side_menu is not None

plog("")
plog("=== 场景2: 选'隐藏侧栏' ===")
cx, cy = menu_item_xy(3)
c, a = renderer.route_click(cx, cy)
plog(f"_side_panel={renderer._side_panel} menu_open={renderer._side_menu is None}")
assert renderer._side_panel == "hidden" and renderer._side_menu is None

plog("")
plog("=== 场景3: 点M按钮 -> 选'器官面板' ===")
c, a = renderer.route_click(*btn_xy())
assert renderer._side_menu is not None
c, a = renderer.route_click(*menu_item_xy(1))
plog(f"_side_panel={renderer._side_panel}")
assert renderer._side_panel == "organ"

plog("")
plog("=== 场景4: 点M按钮 -> 选'装备面板' ===")
c, a = renderer.route_click(*btn_xy())
assert renderer._side_menu is not None
c, a = renderer.route_click(*menu_item_xy(2))
plog(f"_side_panel={renderer._side_panel}")
assert renderer._side_panel == "equipment"

plog("")
plog("=== 场景5: 点M按钮 -> 选'附近物品' ===")
c, a = renderer.route_click(*btn_xy())
assert renderer._side_menu is not None
c, a = renderer.route_click(*menu_item_xy(0))
plog(f"_side_panel={renderer._side_panel}")
assert renderer._side_panel == "nearby"

plog("")
plog("=== 场景6: 点M按钮 -> 点空白取消菜单 ===")
c, a = renderer.route_click(*btn_xy())
assert renderer._side_menu is not None
c, a = renderer.route_click(1, 1)  # 点空白处取消菜单
plog(f"consumed={c} menu_open={renderer._side_menu is None}")
assert renderer._side_menu is None, "点空白应关闭菜单"
assert c == True

plog("")
plog("=== 场景7: 点面板外空白 -> 关背包 ===")
c, a = renderer.route_click(1, 1)
plog(f"consumed={c} action={a}")
assert isinstance(a, tuple) and a[0] == "close_top", "应关背包"

plog("")
plog("=== 场景8: 绘制各面板（不崩溃）===")
renderer.push_panel("backpack")
renderer._side_panel = "organ"
e.draw()
plog("器官面板绘制 OK")
renderer._side_panel = "equipment"
e.draw()
plog("装备面板绘制 OK")
renderer._side_panel = "hidden"
e.draw()
plog("隐藏 OK")

plog("")
plog("=== 全部通过 ===")
