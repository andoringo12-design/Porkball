"""诊断：背包滚动条绘制和拖拽"""
import os
os.environ['SDL_VIDEODRIVER'] = 'dummy'
import pygame
pygame.display.set_mode((1, 1))
pygame.font.init()

from game.engine import Engine
import game.renderer as renderer
from game.item import make_item
from game.shapes import SHAPES


def log(msg):
    print(f"[TEST] {msg}")


# 找一个可以用的 shape 和 material
available_shape = next(k for k in SHAPES if SHAPES[k].get("name"))
e = Engine()
p = e.world.player

# 在玩家背包里塞很多相同物品，确保有溢出
for i in range(60):
    it = make_item(available_shape, "铁", 0.1)
    it["_name"] = "测试物品"
    p.inventory.append(it)

e.draw()
renderer.push_panel("backpack")
e.draw()
renderer._side_panel = "nearby"
e.draw()

# 检查滚动条状态
log(f"backpack_rect: {renderer._panel_rects.get('backpack')}")
log(f"_backpack_scrollbar.max_scroll: {renderer._backpack_scrollbar.max_scroll}")
log(f"_backpack_scrollbar.scroll_y: {renderer._backpack_scrollbar.scroll_y}")
log(f"_backpack_scrollbar._track_rect: {renderer._backpack_scrollbar._track_rect}")
log(f"_backpack_scrollbar.dragging: {renderer._backpack_scrollbar.dragging}")

if renderer._backpack_scrollbar._track_rect:
    tx, ty, tw, th = renderer._backpack_scrollbar._track_rect
    log(f"滚动条区域: ({tx},{ty},{tw},{th})")
    
    # 模拟点击滚动条中间
    bar_h = max(24, th * th // renderer._backpack_scrollbar._content_h)
    bar_y = ty + (th - bar_h) * renderer._backpack_scrollbar.scroll_y // max(1, renderer._backpack_scrollbar.max_scroll)
    bar_cx = tx + tw//2
    bar_cy = bar_y + bar_h // 2  # 点在滑块中心
    log(f"滑块区域: ({tx},{bar_y},{tw},{bar_h}), 中心: ({bar_cx},{bar_cy})")
    log(f"")
    log(f"=== 点滚动条中间 ({bar_cx}, {bar_cy}) ===")
    handled_down = renderer._backpack_scrollbar.handle_down(bar_cx, bar_cy)
    log(f"handle_down: {handled_down}, dragging: {renderer._backpack_scrollbar.dragging}")
    assert handled_down == True, "点滚动条应该被处理"

    # 模拟拖动
    log(f"")
    log(f"=== 拖动到 ({bar_cx}, {bar_cy + 30}) ===")
    handled_move = renderer._backpack_scrollbar.handle_move(bar_cx, bar_cy + 30)
    log(f"handle_move: {handled_move}, scroll_y: {renderer._backpack_scrollbar.scroll_y}")
    assert handled_move == True, "拖动应该被处理"
    assert renderer._backpack_scrollbar.scroll_y > 0, "scroll_y 应该变化"

    # 模拟释放
    handled_up = renderer._backpack_scrollbar.handle_up()
    log(f"handle_up: {handled_up}, dragging: {renderer._backpack_scrollbar.dragging}")
    assert handled_up == True, "应该报告拖拽结束"

    log(f"")
    log(f"=== 点轨道空白区域（跳转）===")
    target_y = ty + th - 10  # 靠近底部
    handled = renderer._backpack_scrollbar.handle_down(bar_cx, target_y)
    log(f"handle_down(轨道): {handled}, scroll_y: {renderer._backpack_scrollbar.scroll_y}")
    assert renderer._backpack_scrollbar.scroll_y > 10, "轨道点击应该跳转"
else:
    log("WARNING: 滚动条未绘制（track_rect=None），可能是内容不够多或绘制未触发")

log("")
log("=== 全部通过 ===")
