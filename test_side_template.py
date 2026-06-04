"""侧栏模板测试：各面板绘制+折叠+点击"""
import os
os.environ['SDL_VIDEODRIVER'] = 'dummy'
import pygame
pygame.display.set_mode((1, 1))
pygame.font.init()

from game.engine import Engine
import game.renderer as renderer


def log(msg):
    print(f"[TEST] {msg}")

e = Engine()
e.draw(); e.update()
renderer.push_panel("backpack")
e.draw()

log(f"z_stack: {renderer._z_stack}")

# 测试四个侧栏模式
log("")
log("=== 1. 附近面板 (有物品堆时) ===")
renderer._side_panel = "nearby"
e.draw()
log(f"  backpack_rect: {renderer._panel_rects.get('backpack')}")
log(f"  _side_scrollbar.scroll_y: {renderer._side_scrollbar.scroll_y}")
log(f"  _item_hit_zones 数量: {len(renderer._item_hit_zones)}")
log("  绘制 OK")

log("")
log("=== 2. 器官面板 ===")
renderer._side_panel = "organ"
e.draw()
log(f"  backpack_rect: {renderer._panel_rects.get('backpack')}")
log("  绘制 OK")

log("")
log("=== 3. 装备面板 ===")
renderer._side_panel = "equipment"
e.draw()
log(f"  backpack_rect: {renderer._panel_rects.get('backpack')}")
log("  绘制 OK")

log("")
log("=== 4. 隐藏 ===")
renderer._side_panel = "hidden"
e.draw()
log(f"  backpack_rect: {renderer._panel_rects.get('backpack')}")
log("  绘制 OK")

log("")
log("=== 5. 折叠测试 ===")
renderer._side_panel = "organ"
renderer._backpack_collapsed.add("side_organ_0")  # 折叠第一个肢体
e.draw()
log(f"  折叠后绘制 OK")

log("")
log("=== 6. 点击测试（点backpack内空白）===")
c, a = renderer.route_click(200, 100)
log(f"  点击背包内部: consumed={c} action={a}")
log(f"  z_stack: {renderer._z_stack}")

log("")
log("=== 7. 侧栏菜单测试 ===")
bx, by, bw, bh = renderer._nearby_toggle_rect
c, a = renderer.route_click(bx + bw//2, by + bh//2)
assert renderer._side_menu is not None, "菜单应弹出"
log(f"  菜单弹出: z_stack={renderer._z_stack}")

# 取消菜单
c, a = renderer.route_click(1, 1)
assert renderer._side_menu is None, "菜单应取消"
log(f"  菜单取消: z_stack={renderer._z_stack}")

log("")
log("=== 全部通过 ===")
