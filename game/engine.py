import pygame
import random
import sys
import config
from .screen import Screen
from . import renderer
from .world import World
from .animator import Animator


_CLICK_TRACE = False


def _ct(*args):
    if _CLICK_TRACE:
        print(f"[CLICKTRACE] {pygame.time.get_ticks():6d}ms", *args, file=sys.stderr)
from .behavior import bfs_path
from .shapes import SHAPES
from .materials import MATERIALS
from . import action_log
from .item import has_food_tag, organ_scale, item_integrity_max, check_integrity, make_item, item_has_tag, get_nutrition_value, item_label, check_damaged_shape
from .entity import find_organ


ANIM_FRAMES = 20

_DIRKEY = {
    pygame.K_UP: (0, -1), pygame.K_DOWN: (0, 1),
    pygame.K_LEFT: (-1, 0), pygame.K_RIGHT: (1, 0),
    pygame.K_w: (0, -1), pygame.K_s: (0, 1),
    pygame.K_a: (-1, 0), pygame.K_d: (1, 0),
}

_DIRS_DEBUG = [(0, -1), (1, 0), (0, 1), (-1, 0)]
_TILE_NAMES = {config.TILE_FLOOR: "地板", config.TILE_WALL: "墙壁",
               config.TILE_TABLE: "桌子", config.TILE_CHAIR: "椅子"}


class Engine:
    def __init__(self):
        pygame.init()
        self.screen = Screen()
        self.clock = pygame.time.Clock()
        self.running = True
        self.world = World()
        self.world.spawn_player(5, 8)
        self.world.spawn_green_slime(5, 11)
        action_log.dump_state(0, self.world.entities)
        action_log.dump_materials()
        action_log.dump_shapes()
        action_log.dump_pockets_spec()

        self.waiting_for_input = True
        self.animator = None
        self._pressed_last = False
        self.inspected_entity = None
        self.inspected_item = None
        self.player_path = []
        self._press_start_time = 0
        self._last_progress_time = 0
        self._last_progress_turn = 0
        self._last_progress_pos = (0, 0)
        self._press_pixel = None
        self._press_tile = None
        self._long_press_triggered = False
        self.long_press_hold_ms = 600
        self._pending_click_tile = None
        self._player_hp_at_cycle_start = 0.0
        self._pending_digest = None
        self._pending_context_command = None
        self._pending_wait = False
        self._input_dir = None
        self._input_frame = 0
        self._input_wait = 3

    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
                return

            if event.type == pygame.KEYDOWN and event.key == pygame.K_F5:
                self._debug_preview_moves()
                continue

            if event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE:
                if self.waiting_for_input:
                    self._pending_wait = True
                    self._advance_step_cycle(force=True)
                continue

            if event.type == pygame.KEYDOWN and event.key in _DIRKEY:
                if self.waiting_for_input and not renderer.is_input_active():
                    dx, dy = _DIRKEY[event.key]
                    if self._input_dir is None:
                        self._input_dir = (dx, dy)
                        self._input_frame = 0
                    else:
                        bx, by = self._input_dir
                        if (dx == -bx and dy == 0) or (dy == -by and dx == 0):
                            self._input_dir = (dx, dy)
                            self._input_frame = 0
                        elif (bx == 0 and dx != 0) or (by == 0 and dy != 0):
                            self._input_dir = (bx + dx, by + dy)
                            self._input_frame = 0
                        elif dx == bx and dy == by:
                            self.player_path = []
                            self._player_step(dx, dy)
                            self._input_dir = None
                            self._input_frame = 0
                continue

            if event.type == pygame.MOUSEMOTION:
                ix = event.pos[0] // config.SCALE
                iy = event.pos[1] // config.SCALE
                if renderer.handle_motion(ix, iy):
                    continue

            if event.type == pygame.MOUSEWHEEL:
                if renderer._msg_panel_open:
                    renderer._msg_scrollbar.wheel(event.y)
                    continue
                if renderer._confirm_dialog and renderer._confirm_dialog.get("mode") == "multiline":
                    renderer._write_scroll_y -= event.y * 20
                    if renderer._write_scroll_y < 0:
                        renderer._write_scroll_y = 0
                    continue
                if renderer.is_panel_open("backpack") and not (self.inspected_entity or self.inspected_item):
                    if renderer._side_panel != "hidden":
                        renderer._side_scrollbar.wheel(event.y)
                    else:
                        renderer._backpack_scrollbar.wheel(event.y)
                    continue
                if renderer.is_panel_open("skill") or renderer.is_panel_open("knowledge"):
                    if renderer.is_panel_open("knowledge"):
                        renderer._knowledge_scroll_y -= event.y * 20
                        if renderer._knowledge_scroll_y < 0:
                            renderer._knowledge_scroll_y = 0
                    else:
                        renderer._inspected_scrollbar.wheel(event.y)
                    continue
                if self.inspected_entity or self.inspected_item:
                    renderer._inspected_scrollbar.wheel(event.y)
                    continue

            if event.type == pygame.KEYDOWN and renderer.is_input_active():
                d = renderer._confirm_dialog
                if d.get("mode") in ("multiline", "copying"):
                    if event.key == pygame.K_ESCAPE:
                        renderer.close_confirm_dialog()
                    elif event.key == pygame.K_BACKSPACE:
                        if d["value"]:
                            d["value"] = d["value"][:-1]
                    elif event.key == pygame.K_RETURN or event.key == pygame.K_KP_ENTER:
                        if pygame.key.get_mods() & pygame.KMOD_CTRL:
                            if d.get("mode") == "multiline":
                                if d["value"]:
                                    item = d["item"]
                                    item["_written"] = d["value"]
                            renderer.close_confirm_dialog()
                        else:
                            d["value"] += "\n"
                else:
                    if event.key == pygame.K_RETURN or event.key == pygame.K_KP_ENTER:
                        self._handle_rename_confirm(d)
                    elif event.key == pygame.K_ESCAPE:
                        renderer.close_confirm_dialog()
                    elif event.key == pygame.K_BACKSPACE:
                        if d["value"]:
                            d["value"] = d["value"][:-1]
                continue

            if event.type == pygame.TEXTINPUT and renderer.is_input_active():
                d = renderer._confirm_dialog
                if d.get("mode") in ("multiline", "copying"):
                    d["value"] += event.text
                else:
                    if len(d["value"]) < d["max_length"]:
                        d["value"] += event.text
                continue

            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                mx, my = pygame.mouse.get_pos()
                ix = mx // config.SCALE
                iy = my // config.SCALE
                _ct(f"DOWN ({ix},{iy})")

                if renderer.route_press(ix, iy):
                    _ct(f"  route_press=TRUE -> consumed, press cleared")
                    self._press_start_time = 0
                    self._press_pixel = None
                    self._press_tile = None
                    self._long_press_triggered = False
                    continue

                # B/S 按钮已移入 route_click 统一路由
                clicked = renderer.get_panel_at(ix, iy)
                if clicked is not None:
                    _ct(f"  get_panel_at={clicked} -> store press, z_stack={renderer._z_stack}")
                    self._press_start_time = pygame.time.get_ticks()
                    self._press_pixel = (ix, iy)
                    self._press_tile = None
                    self._long_press_triggered = False
                    continue

                _ct(f"  no panel hit, z_stack={renderer._z_stack}")
                if renderer._msg_panel_open:
                    renderer._msg_panel_open = False
                    _ct(f"  msg panel closed, consume click")
                    continue
                if any(p != "baseui_bar" for p in renderer._z_stack):
                    top = renderer._z_stack[-1]
                    _ct(f"  top panel={top}")
                    if top != "baseui_bar":
                        _ct(f"  -> pop {top}")
                        renderer.pop_panel(top)
                        if top == "inspect":
                            self._clear_inspection()
                        continue
                    _ct(f"  -> baseui_bar skip, fall through")

                ts = config.TILE_SIZE
                ox, oy = self.world.camera_offset()
                tx = (ix + ox) // ts
                ty = (iy + oy) // ts
                _ct(f"  -> map tile ({tx},{ty}), press stored")
                self._press_start_time = pygame.time.get_ticks()
                self._press_pixel = (ix, iy)
                self._press_tile = (tx, ty)
                self._long_press_triggered = False

            if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                _ct(f"UP event, press_pixel={self._press_pixel} press_tile={self._press_tile} long_press={self._long_press_triggered}")
                if renderer.handle_release():
                    _ct(f"  handle_release=TRUE -> consumed")
                    self._press_start_time = 0
                    self._press_pixel = None
                    self._press_tile = None
                    self._long_press_triggered = False
                    continue
                if not self._long_press_triggered:
                    mx, my = event.pos
                    ix = mx // config.SCALE
                    iy = my // config.SCALE
                    _ct(f"  route_click({ix},{iy})")

                    consumed, action = renderer.route_click(ix, iy)
                    _ct(f"  route_click -> consumed={consumed}, action={action}")

                    if consumed:
                        if action == "confirm" and self._pending_digest:
                            self._pending_context_command = self._pending_digest
                            self._pending_digest = None
                            if self.waiting_for_input:
                                self._advance_step_cycle(force=True)
                        elif action == "cancel":
                            self._pending_digest = None
                        elif action == "open_knowledge":
                            renderer.push_panel("knowledge")
                        elif action == "close_inspection":
                            self._clear_inspection()
                            renderer.close_context_menu()
                        elif isinstance(action, tuple) and action[0] == "rename_done":
                            _, item, value = action
                            self._apply_rename(item, value)
                        elif isinstance(action, tuple) and action[0] == "write_done":
                            _, item, value = action
                            if value:
                                item["_written"] = value
                            else:
                                item.pop("_written", None)
                        elif isinstance(action, tuple) and action[0] == "read_done":
                            pass
                        elif isinstance(action, tuple) and action[0] == "close_top":
                            top = action[1]
                            renderer.pop_panel(top)
                            if top == "inspect":
                                self._clear_inspection()
                            if top == "skill":
                                self._clear_inspection()
                                renderer.close_context_menu()
                            if top == "backpack":
                                self._clear_inspection()
                                renderer.close_context_menu()
                        elif isinstance(action, tuple) and action[0] == "toggle_backpack":
                            if renderer.is_panel_open("backpack"):
                                renderer.pop_panel("backpack")
                            else:
                                renderer.clear_panels()
                                renderer.push_panel("backpack")
                                renderer._backpack_scrollbar.scroll_y = 0
                            self._clear_inspection()
                            renderer.close_context_menu()
                        elif isinstance(action, tuple) and action[0] == "toggle_skill":
                            brain = find_organ(self.world.player, "脑组织")
                            if brain is not None:
                                if renderer.is_panel_open("skill"):
                                    renderer.pop_panel("skill")
                                else:
                                    renderer.clear_panels()
                                    renderer.push_panel("skill")
                                self._clear_inspection()
                                renderer.close_context_menu()
                        elif isinstance(action, tuple) and action[0] == "inspect_item":
                            self.inspected_item = action[1]
                        elif isinstance(action, tuple) and action[0] == "knowledge_item":
                            _, item, ix, iy = action
                            if item.get("shape") == "孤手法":
                                p = self.world.player
                                limb_options = []
                                for idx, part in enumerate(p.anatomy):
                                    shape = SHAPES.get(part["shape"])
                                    if not shape or "装备" not in shape.get("tags", {}):
                                        continue
                                    label = part.get("_name") or f"{shape.get('name', '肢体')}{idx+1}"
                                    limb_options.append((label, f"equip_skill:{idx}"))
                                if limb_options:
                                    items = [("装备", limb_options)]
                                    renderer.open_context_menu(ix, iy, items, target_item=item, target_ctx="knowledge")
                                else:
                                    renderer.open_context_menu(ix, iy, [("装备", "equip_skill")], target_item=item, target_ctx="knowledge")
                            else:
                                renderer.open_context_menu(ix, iy, [("装备", "equip_skill")], target_item=item, target_ctx="knowledge")
                        elif isinstance(action, tuple) and action[0] == "backpack_item":
                            _, item, ctx, bx, by = action
                            self._open_item_menu(item, ctx, bx, by)
                        elif isinstance(action, tuple) and action[0] == "limb_slot_menu":
                            _, menu_item, mx, my = action
                            self._open_header_menu(menu_item, mx, my)
                        elif isinstance(action, tuple) and action[0] != "inspect_item":
                            cmd, item, ctx = action
                            if cmd == "rename":
                                renderer.open_rename_dialog(item)
                            elif cmd == "write":
                                renderer.open_write_dialog(item)
                            elif cmd == "read":
                                renderer.open_read_dialog(item)
                            elif cmd == "header_toggle_hide":
                                self._execute_context_command(cmd, item, ctx)
                            elif cmd.startswith("digest:") and not has_food_tag(item):
                                self._pending_digest = (cmd, item, ctx)
                                renderer.open_confirm_dialog("你的消化系统无法\n消化这种东西，\n你确认要吃吗？")
                            else:
                                self._pending_context_command = (cmd, item, ctx)
                                if self.waiting_for_input:
                                    self._advance_step_cycle(force=True)
                        elif action == "__close__":
                            pass
                        self._press_start_time = 0
                        self._press_pixel = None
                        self._press_tile = None
                        self._long_press_triggered = False
                        _ct(f"  consumed->press cleared, return")
                        return

                    _ct(f"  not consumed, check inspection/tile: press_tile={self._press_tile} waiting={self.waiting_for_input} backpack={renderer.is_panel_open('backpack')}")
                    had_inspection = self.inspected_entity is not None
                    self._clear_inspection()
                    if had_inspection:
                        _ct(f"  had_inspection->clear, return")
                        self._press_start_time = 0
                        self._press_pixel = None
                        self._press_tile = None
                        self._long_press_triggered = False
                        return

                    if self.waiting_for_input and not renderer.is_panel_open("backpack") and self._press_tile:
                        tx, ty = self._press_tile
                        p = self.world.player
                        _ct(f"  -> tile move triggered! tile=({tx},{ty}) player=({p.x},{p.y})")
                        if (tx, ty) != (p.x, p.y):
                            dx, dy = tx - p.x, ty - p.y
                            if abs(dx) <= 1 and abs(dy) <= 1:
                                _ct(f"  -> adjacent move ({dx},{dy})")
                                self.player_path = []
                                self._player_step(dx, dy)
                            else:
                                _ct(f"  -> pathfind to ({tx},{ty})")
                                path = bfs_path((p.x, p.y), (tx, ty), self.world, p)
                                if path:
                                    self.player_path = self._compute_path_abs(p, path)
                                    self._last_progress_time = pygame.time.get_ticks()
                                    self._last_progress_turn = self.world.turn
                                    self._last_progress_pos = (p.x, p.y)
                                    self._advance_step_cycle()
                                else:
                                    self.player_path = []
                        else:
                            _ct(f"  -> wait on same tile")
                            self._pending_wait = True
                            self._advance_step_cycle(force=True)
                            self.player_path = []
                    elif not renderer.is_panel_open("backpack") and self._press_tile:
                        _ct(f"  -> store pending_click_tile={self._press_tile}")
                        self._pending_click_tile = self._press_tile
                self._press_start_time = 0
                self._press_pixel = None
                self._press_tile = None
                self._long_press_triggered = False
                _ct(f"  UP final: press cleared")

        if any(p != "baseui_bar" for p in renderer._z_stack):
            self._pressed_last = True
            return

        if self._input_dir is not None:
            self._input_frame += 1
            if self._input_frame >= self._input_wait:
                if self.waiting_for_input:
                    dx, dy = self._input_dir
                    self.player_path = []
                    self._player_step(dx, dy)
                    self._pressed_last = True
                self._input_dir = None
                self._input_frame = 0
            return

        if self.waiting_for_input:
            keys = pygame.key.get_pressed()
            held = [d for k, d in _DIRKEY.items() if keys[k]]

            if held and not self._pressed_last:
                dx = sum(h[0] for h in held)
                dy = sum(h[1] for h in held)
                if dx != 0:
                    dx = dx // abs(dx)
                if dy != 0:
                    dy = dy // abs(dy)

                if dx and dy and self.world.player.body_size >= 4:
                    dx = dx if not dy else 0
                    dy = dy if not dx else 0

                if dx or dy:
                    self.world.player.behavior.queue.clear()
                    self.world.player.behavior.queue.append((dx, dy))
                    self.player_path = []
                    self._last_progress_time = pygame.time.get_ticks()
                    self._last_progress_turn = self.world.turn
                    self._last_progress_pos = (self.world.player.x, self.world.player.y)
                    self._advance_step_cycle()
                    self._log_player_move()

            self._pressed_last = bool(held)

    def _debug_preview_moves(self):
        w = self.world
        p = w.player
        ox, oy = p.x, p.y

        lines = []
        squeezed = w._is_giant_squeezed(p)
        lines.append(f"=== 移动预览 (玩家 {p.name} B{p.body_size} @ ({ox},{oy})){' ⛔夹住' if squeezed else ''} ===")
        lines.append(f"一格容量: {config.SLOT_CAPACITY}  溢出量: {p.body_size - config.SLOT_CAPACITY}  夹住: {'是' if squeezed else '否'}")
        lines.append("")

        for dx, dy in _DIRS_DEBUG:
            dir_name = {(-1,0):"←左", (1,0):"→右", (0,-1):"↑上", (0,1):"↓下"}[(dx,dy)]
            cx, cy = ox, oy
            lines.append(f"--- 方向 {dir_name} ---")

            for step in range(1, 4):
                nx, ny = ox + dx * step, oy + dy * step
                if not (0 <= nx < config.MAP_WIDTH and 0 <= ny < config.MAP_HEIGHT):
                    lines.append(f"  第{step}步 ({nx},{ny}): 超出地图边界")
                    break

                valid = w._can_giant_move_to(p, nx, ny)
                tile = w.map_data[ny][nx]
                tile_name = _TILE_NAMES.get(tile, "未知")
                fb = config.TILE_BODY.get(tile, 0)

                occupied = w._get_effective_occupancy(nx, ny, p)
                remaining = config.SLOT_CAPACITY - occupied - fb

                lines.append(f"  第{step}步 ({nx},{ny}): {'可移动' if valid else '不可移动'}")
                lines.append(f"    地块: {tile_name}  家具占容量: {fb}  其他棋子占: {occupied}  剩余容量: {remaining}")

                p.x, p.y = nx, ny
                cells = w.get_giant_cells(p)
                p.x, p.y = ox, oy

                lines.append(f"    巨人细胞 ({len(cells)}格):")
                for gx, gy, role in cells:
                    role_name = {"main": "主格", "overflow": "溢出格", "fill": "填充格"}.get(role, role)
                    gtile = w.map_data[gy][gx]
                    gtile_name = _TILE_NAMES.get(gtile, "未知")
                    gfb = config.TILE_BODY.get(gtile, 0)
                    gocc = w._get_effective_occupancy(gx, gy, p)
                    grem = config.SLOT_CAPACITY - gfb - gocc
                    lines.append(f"      ({gx},{gy}) {role_name}  地块:{gtile_name}  家具:{gfb}  占用:{gocc}  余量:{grem}")

                if not valid:
                    lines.append(f"     ⛔ 方向被堵，后续步停止")
                    break

            lines.append("")

        with open("debug_moves.txt", "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        print("[DEBUG] 已写入 debug_moves.txt")

    def _log_player_move(self):
        w = self.world
        p = w.player

        lines = []
        squeezed = w._is_giant_squeezed(p)
        lines.append(f"=== 玩家移动 (B{p.body_size}) @ ({p.x},{p.y}) 第{w.turn}回合{' ⛔夹住' if squeezed else ''} ===")
        lines.append(f"一格容量: {config.SLOT_CAPACITY}  溢出量: {p.body_size - config.SLOT_CAPACITY}  夹住: {'是' if squeezed else '否'}")
        lines.append("")

        for dx, dy in _DIRS_DEBUG:
            dir_name = {(-1,0):"←左", (1,0):"→右", (0,-1):"↑上", (0,1):"↓下"}[(dx,dy)]
            nx, ny = p.x + dx, p.y + dy
            if not (0 <= nx < config.MAP_WIDTH and 0 <= ny < config.MAP_HEIGHT):
                continue

            valid = w._can_giant_move_to(p, nx, ny)
            tile = w.map_data[ny][nx]
            tile_name = _TILE_NAMES.get(tile, "未知")
            fb = config.TILE_BODY.get(tile, 0)
            occupied = w._get_effective_occupancy(nx, ny, p)
            remaining = config.SLOT_CAPACITY - occupied - fb

            lines.append(f"  {dir_name} ({nx},{ny}): {'可' if valid else '否'} "
                         f"地块:{tile_name} 家具:{fb} 占:{occupied} 余:{remaining}")

            old_x, old_y = p.x, p.y
            p.x, p.y = nx, ny
            cells = w.get_giant_cells(p)
            p.x, p.y = old_x, old_y

            for gx, gy, role in cells:
                role_name = {"main": "主格", "overflow": "溢出格", "fill": "填充格"}.get(role, role)
                gtile = w.map_data[gy][gx]
                gtile_name = _TILE_NAMES.get(gtile, "未知")
                gfb = config.TILE_BODY.get(gtile, 0)
                gocc = w._get_effective_occupancy(gx, gy, p)
                grem = config.SLOT_CAPACITY - gfb - gocc
                lines.append(f"    ({gx},{gy}) {role_name} 地块:{gtile_name} 家具:{gfb} 占:{gocc} 余:{grem}")

        lines.append("")

        with open("debug_moves.txt", "a", encoding="utf-8") as f:
            f.write("\n".join(lines))
        print(f"[DEBUG] 第{w.turn}回合已记录")

    def _replace_queue_with_pending(self):
        if self._pending_click_tile is None:
            return False
        tx, ty = self._pending_click_tile
        self._pending_click_tile = None
        p = self.world.player
        if (tx, ty) == (p.x, p.y):
            return False
        path = bfs_path((p.x, p.y), (tx, ty), self.world, p)
        if path:
            self.player_path = self._compute_path_abs(p, path)
            self._last_progress_time = pygame.time.get_ticks()
            self._last_progress_turn = self.world.turn
            self._last_progress_pos = (p.x, p.y)
            return True
        else:
            self.player_path = []
            return False

    def _advance_step_cycle(self, force=False):
        p = self.world.player

        self._replace_queue_with_pending()

        if not self.player_path:
            self._finish_step_cycle()
            return

        if (p.x, p.y) != self.player_path[0]:
            self.player_path = []
            self._finish_step_cycle()
            return

        if p.hit_by is not None:
            p.hit_by = None
            self.player_path = []
            self._finish_step_cycle()
            return

        self.player_path.pop(0)
        if not self.player_path:
            self._finish_step_cycle()
            return
        tx, ty = self.player_path[0]
        dx, dy = tx - p.x, ty - p.y
        self._player_step(dx, dy)

    def _player_step(self, dx, dy):
        p = self.world.player
        p.behavior.queue.clear()
        p.behavior.queue.append((dx, dy))

        self._player_hp_at_cycle_start = p.hp
        self.world.turn += 1
        action_log.dump_state(self.world.turn, self.world.entities)

        all_paths = self.world.resolve_step_cycle(settle_callback=self._settle_entity)
        if p.hp < self._player_hp_at_cycle_start:
            p.behavior.queue.clear()
        if all_paths:
            self.animator = Animator(all_paths, ANIM_FRAMES)
            self.waiting_for_input = False
        else:
            self._digest_all()
            self._advance_step_cycle()

    def _finish_step_cycle(self):
        p = self.world.player
        self._digest_all()
        if p.behavior and not p.behavior.queue:
            p.energy = 0
        self.waiting_for_input = True

        if self._pending_context_command:
            cmd, item, ctx = self._pending_context_command
            self._pending_context_command = None
            self._execute_context_command(cmd, item, ctx)

        self._pending_wait = False

        if self._pending_click_tile is not None:
            self._process_pending_click()

    def _process_pending_click(self):
        if self._replace_queue_with_pending():
            self._advance_step_cycle()

    def update(self):
        now = pygame.time.get_ticks()

        for e in self.world.entities:
            e.damage_floats = [d for d in e.damage_floats if d["age"] < 80]
            for d in e.damage_floats:
                d["age"] += 1

        if self.animator and not self.animator.is_done():
            self.animator.advance()
            self._last_progress_time = now
            self._last_progress_turn = self.world.turn
            self._last_progress_pos = (self.world.player.x, self.world.player.y)
            if self.animator.is_done():
                self._advance_step_cycle()

        if self._press_start_time and not self._long_press_triggered:
            elapsed = pygame.time.get_ticks() - self._press_start_time
            if elapsed >= self.long_press_hold_ms:
                _ct(f"UPDATE long_press triggered: press_pixel={self._press_pixel} press_tile={self._press_tile} elapsed={elapsed}")
                if self._press_pixel:
                    ix, iy = self._press_pixel
                    item, ctx = renderer.get_item_at(ix, iy)
                    if item and ctx != "slot_header":
                        self.inspected_item = item
                        renderer.push_panel("inspect")
                        self._long_press_triggered = True
                        return
                if self._press_tile:
                    tx, ty = self._press_tile
                    if 0 <= tx < config.MAP_WIDTH and 0 <= ty < config.MAP_HEIGHT:
                        piece = self._get_piece_at(tx, ty)
                        if piece:
                            if self.inspected_entity is not piece:
                                renderer._inspected_scrollbar.scroll_y = 0
                            self.inspected_entity = piece
                            renderer.push_panel("inspect")
                            self._long_press_triggered = True

    def _get_piece_at(self, tx, ty):
        for e in self.world.entities:
            if e.body_size > config.SLOT_CAPACITY:
                cells = self.world.get_giant_cells(e)
                for cx, cy, _ in cells:
                    if cx == tx and cy == ty:
                        return e
            else:
                if e.x == tx and e.y == ty:
                    return e
        return None

    def _compute_path_abs(self, piece, path):
        result = [(piece.x, piece.y)]
        cx, cy = piece.x, piece.y
        for dx, dy in path:
            cx += dx
            cy += dy
            result.append((cx, cy))
        return result

    def _clear_inspection(self):
        self.inspected_entity = None
        self.inspected_item = None
        renderer._inspected_scrollbar.scroll_y = 0
        renderer._info_panel_close_rect = None
        if renderer.is_panel_open("inspect"):
            renderer.pop_panel("inspect")

    def _open_item_menu(self, item, ctx, ix, iy):
        p = self.world.player
        if ctx == "inventory":
            items = []
            menu_groups = {}
            for idx, part in enumerate(p.anatomy):
                shape = SHAPES.get(part["shape"])
                if not shape or "装备" not in shape.get("tags", {}):
                    continue
                limb_label = part.get("_name") or f"{shape.get('name', '肢体')}{idx+1}"
                for slot_name, slot_def in shape.get("slots", {}).items():
                    group = slot_def.get("group", slot_name)
                    if group not in menu_groups:
                        menu_groups[group] = []
                    sub_names = slot_def.get("tags", {}).get("子名", [])
                    option_label = limb_label + sub_names[0] if sub_names else limb_label
                    if slot_name == "持物":
                        if part.get("持物") is None:
                            menu_groups[group].append((option_label, f"slot:{slot_name}:{idx}"))
                        continue
                    if part.get(slot_name) is not None:
                        continue
                    shape_matches = slot_def.get("shape_match")
                    if shape_matches and not any(item["shape"] == sm for sm in shape_matches):
                        continue
                    tag_matches = slot_def.get("tag_match")
                    if tag_matches and not any(item_has_tag(item, t) for t in tag_matches):
                        continue
                    ratio_tags = slot_def.get("tags", {}).get("比例")
                    if ratio_tags is not None:
                        limit = float(ratio_tags[0])
                        base = part.get("_base_size")
                        if base and base > 0:
                            limit = limit * (part["size"] / base)
                        tolerance_tags = slot_def.get("tags", {}).get("误差")
                        if tolerance_tags is not None:
                            tolerance = float(tolerance_tags[0])
                            if base and base > 0:
                                tolerance = tolerance * (part["size"] / base)
                            effective_limit = limit + tolerance
                        else:
                            effective_limit = limit
                        if not (item["size"] <= effective_limit):
                            continue
                    menu_groups[group].append((option_label, f"slot:{slot_name}:{idx}"))
            subs_swallow = []
            subs_chew = []
            gut = find_organ(p, "消化系统")
            if gut:
                shape = SHAPES.get(gut["shape"])
                if shape:
                    slot_def = shape["slots"]["进食"]
                    scaled_limit = float(slot_def["tags"]["比例"][0]) * organ_scale(gut)
                    trough = gut.get("进食", [])
                    trough_used = sum(f["size"] for f in trough)
                    remaining = scaled_limit - trough_used
                    swallow_limit = float(shape["tags"]["吞咽"]["上限"][0]) * organ_scale(gut)
                    if remaining > 0 and item["size"] <= swallow_limit:
                        subs_swallow.append(("消化系统", "digest:swallow"))
                    mat = MATERIALS.get(item.get("material", ""))
                    chew_level = float(shape["tags"]["咀嚼"]["等级"][0])
                    if mat and mat["hardness"] <= chew_level:
                        bite_size = min(swallow_limit, item["size"])
                        if bite_size > 0 and remaining > 0 and bite_size <= remaining:
                            subs_chew.append(("消化系统", "digest:chew"))
            if subs_swallow:
                items.append(("吞咽", subs_swallow))
            if subs_chew:
                items.append(("咀嚼", subs_chew))
            for group_name, sub in menu_groups.items():
                if sub:
                    items.append((group_name, sub))
            if "文本" in item.get("_tags", set()) and item.get("_written"):
                items.insert(0, ("阅读", "read"))
            items.insert(0, ("丢弃", "drop"))
            items.append(("重命名", "rename"))
            if items:
                renderer.open_context_menu(ix, iy, items, target_item=item, target_ctx=ctx)
        elif ctx == "anatomy":
            items = []
            p = self.world.player
            permanent = False
            for part in p.anatomy:
                shape = SHAPES.get(part["shape"])
                if not shape:
                    continue
                for sn, sd in shape.get("slots", {}).items():
                    if part.get(sn) is item and "固定" in sd.get("tags", {}):
                        permanent = True
                        break
                if permanent:
                    break
            if not permanent:
                items.append(("放回背包", "return_to_inventory"))
                items.append(("丢弃", "drop"))
            if items:
                renderer.open_context_menu(ix, iy, items, target_item=item, target_ctx=ctx)
        elif ctx == "nearby_pile":
            items = [("拾取", "pickup"), ("持物", "equip_hand")]
            renderer.open_context_menu(ix, iy, items, target_item=item, target_ctx=ctx)

    def _parse_slot_key(self, key):
        """解析槽位 key 字符串，返回 (idx, slot_name, part) 或 None。
        支持格式: limb_{idx}_{slot}, side_organ_{idx}_{slot}, side_equip_{idx}_{slot}"""
        if not isinstance(key, str):
            return None
        for prefix, split_n in [("limb_", 2), ("side_organ_", 3), ("side_equip_", 3)]:
            if key.startswith(prefix):
                parts = key.split("_", split_n)
                if len(parts) <= split_n:
                    return None
                idx = int(parts[split_n - 1])
                slot_name = parts[split_n]
                if 0 <= idx < len(self.world.player.anatomy):
                    return idx, slot_name, self.world.player.anatomy[idx]
        return None

    def _open_header_menu(self, menu_item, mx, my):
        p = self.world.player
        items = []
        if isinstance(menu_item, dict):
            hide_label = "显示" if menu_item.get("_hidden") else "隐藏"
            items.append((hide_label, "header_toggle_hide"))
        elif isinstance(menu_item, str):
            parsed = self._parse_slot_key(menu_item)
            if parsed:
                idx, slot_name, part = parsed
                shape = SHAPES.get(part["shape"])
                if shape:
                    sd = shape.get("slots", {}).get(slot_name, {})
                    if sd.get("max_items") == 1:
                        sub = part.get(slot_name)
                        slot_items = [sub] if sub else []
                    else:
                        slot_items = part.get(slot_name, [])
                    any_hidden = any(s.get("_hidden") for s in slot_items)
                    hide_label = "显示" if any_hidden else "隐藏"
                    items.append((hide_label, "header_toggle_hide"))
        if items:
            renderer.open_context_menu(mx, my, items, target_item=menu_item, target_ctx="header")

    def _execute_context_command(self, cmd, item=None, ctx=None):
        if cmd == "header_toggle_hide":
            parsed = self._parse_slot_key(item)
            if parsed:
                idx, slot_name, part = parsed
                shape = SHAPES.get(part["shape"])
                if shape:
                    sd = shape.get("slots", {}).get(slot_name, {})
                    if sd.get("max_items") == 1:
                        slot_items = [part.get(slot_name)] if part.get(slot_name) else []
                    else:
                        slot_items = part.get(slot_name, [])
                    any_hidden = any(s.get("_hidden") for s in slot_items)
                    for s in slot_items:
                        if any_hidden:
                            s.pop("_hidden", None)
                        else:
                            s["_hidden"] = True
            else:
                if item.get("_hidden"):
                    del item["_hidden"]
                else:
                    item["_hidden"] = True
        elif cmd == "return_to_inventory":
            p = self.world.player
            for part in p.anatomy:
                if part.get("持物") is item:
                    part["持物"] = None
                    p.inventory.append(item)
                    return
                shape = SHAPES.get(part["shape"])
                if shape:
                    for sn in shape.get("slots", {}):
                        if part.get(sn) is item:
                            part[sn] = None
                            p.inventory.append(item)
                            return
        elif cmd == "drop":
            p = self.world.player
            if ctx == "inventory":
                if item in p.inventory:
                    p.inventory.remove(item)
            elif ctx == "anatomy":
                for part in p.anatomy:
                    if part.get("持物") is item:
                        part["持物"] = None
                        break
                    shape = SHAPES.get(part["shape"])
                    if shape:
                        found = False
                        for sn in shape.get("slots", {}):
                            if part.get(sn) is item:
                                part[sn] = None
                                found = True
                                break
                        if found:
                            break
            result = self.world.drop_item(p.x, p.y, item)
            if result is None:
                if ctx == "inventory":
                    p.inventory.append(item)
                elif ctx == "anatomy":
                    p.inventory.append(item)
            return
        elif cmd == "pickup":
            self.world._remove_from_pile(item)
            self.world.player.inventory.append(item)
            return
        elif cmd == "equip_hand":
            p = self.world.player
            for part in p.anatomy:
                shape = SHAPES.get(part["shape"])
                if not shape or "操作" not in shape.get("tags", {}):
                    continue
                if part.get("持物") is None:
                    self.world._remove_from_pile(item)
                    part["持物"] = item
                    return
            p.inventory.append(item)
            self.world._remove_from_pile(item)
            return
        elif cmd == "equip_skill":
            brain = find_organ(self.world.player, "脑组织")
            if brain is not None and item is not None:
                item.pop("选用肢体", None)
                brain["攻击行为逻辑"] = item
        elif cmd.startswith("equip_skill:"):
            parts = cmd.split(":")
            limb_idx = int(parts[1])
            brain = find_organ(self.world.player, "脑组织")
            if brain is not None and item is not None:
                item["选用肢体"] = limb_idx
                brain["攻击行为逻辑"] = item
        elif cmd == "rename":
            renderer.open_rename_dialog(item)
        elif cmd.startswith("digest:"):
            parts = cmd.split(":")
            action = parts[1]
            gut = find_organ(self.world.player, "消化系统")
            if not gut:
                return
            shape = SHAPES.get(gut["shape"])
            if not shape:
                return
            slot_def = shape["slots"]["进食"]
            scaled_limit = float(slot_def["tags"]["比例"][0]) * organ_scale(gut)
            trough = gut.setdefault("进食", [])
            trough_used = sum(food["size"] for food in trough)
            if item in self.world.player.inventory and action == "swallow":
                swallow_limit = float(shape["tags"]["吞咽"]["上限"][0]) * organ_scale(gut)
                if item["size"] > swallow_limit or item["size"] > scaled_limit - trough_used:
                    return
                self.world.player.inventory.remove(item)
                trough.append(item)
            elif item in self.world.player.inventory and action == "chew":
                mat = MATERIALS.get(item.get("material", ""))
                chew_level = float(shape["tags"]["咀嚼"]["等级"][0])
                if mat is None or mat["hardness"] > chew_level:
                    return
                scale = organ_scale(gut)
                tag_data = shape["tags"]["吞咽"]["上限"]
                swallow_limit = float(tag_data[0]) * scale
                bite_size = min(swallow_limit, item["size"])
                if bite_size <= 0 or bite_size > scaled_limit - trough_used:
                    return
                item["size"] -= bite_size
                orphans, destroyed = check_damaged_shape(item)
                scrap = make_item("碎屑", item["material"], bite_size)
                trough.append(scrap)
                if orphans:
                    self.world.eject_orphans(orphans, item)
                if destroyed:
                    if item in self.world.player.inventory:
                        self.world.player.inventory.remove(item)
                    elif orphans:
                        self.world.eject_orphans(orphans, item)
        elif cmd.startswith("slot:"):
            parts = cmd.split(":")
            slot_name = parts[1]
            idx = int(parts[2])
            if 0 <= idx < len(self.world.player.anatomy):
                part = self.world.player.anatomy[idx]
                if item in self.world.player.inventory:
                    shape = SHAPES.get(part["shape"])
                    if shape:
                        for sn, sd in shape.get("slots", {}).items():
                            if sn == slot_name:
                                tag_matches = sd.get("tag_match")
                                if tag_matches and not any(item_has_tag(item, t) for t in tag_matches):
                                    return
                                break
                    self.world.player.inventory.remove(item)
                    if slot_name == "持物":
                        part["持物"] = item
                    else:
                        part[slot_name] = item
                    sd = shape.get("slots", {}).get(slot_name, {})
                    if "固定" in sd.get("tags", {}):
                        item["_hidden"] = True

    def _digest_entity(self, e):
        part = find_organ(e, "消化系统")
        if not part:
            return
        shape = SHAPES.get(part["shape"])
        if not shape:
            return
        trough = part.get("进食", [])
        foods = [f for f in trough if has_food_tag(f)]
        if not foods:
            return
        food = random.choice(foods)
        digest_level = float(shape["tags"]["消化"]["速度"][0])
        scale = organ_scale(part)
        reduction = 0.01 * digest_level * scale
        old_size = food["size"]
        food["size"] = max(0, food["size"] - reduction)
        orphans, destroyed = check_damaged_shape(food)
        if orphans:
            self.world.eject_orphans(orphans, food)
        if destroyed:
            trough.remove(food)
            return
        actual = old_size - food["size"]
        if actual > 0:
            ratio = actual / old_size
            food["integrity"] -= ratio * 2 * item_integrity_max(food)
            check_integrity(food, trough)
            if food.get("_destroyed"):
                trough.remove(food)
            if e is self.world.player:
                gain = (actual / 0.01) * get_nutrition_value(food)
                e.nutrition = min(e.nutrition + gain, e.nutrition_max)

    def _settle_entity(self, e, was_wait=False):
        self._digest_entity(e)
        self._apply_regen(e, was_wait)

    def _apply_regen(self, e, was_wait=False):
        raw = e.physique * 0.01
        gain = raw * (3 if was_wait else 1)
        if e is self.world.player:
            if e.nutrition <= 0:
                return
            cost = raw * (10 if was_wait else 5)
            e.nutrition -= cost
        e.hp = min(e.hp + gain, e.max_hp)

    def _handle_rename_confirm(self, d):
        value = d["value"]
        item = d["item"]
        renderer.close_confirm_dialog()
        self._apply_rename(item, value)

    def _apply_rename(self, item, value):
        if value:
            if "_original_name" not in item:
                item["_original_name"] = item_label(item)
            item["_name"] = value.strip()
        else:
            item.pop("_name", None)
            item.pop("_original_name", None)

    def _digest_all(self):
        for e in self.world.entities:
            self._digest_entity(e)
        p = self.world.player
        if p.nutrition_max > 0:
            p.nutrition = max(0, p.nutrition - p.body_size)

    def draw(self):
        self.screen.start_frame()
        brain = find_organ(self.world.player, "脑组织")
        knowledge_items = brain.get("知识", []) if brain else []
        skill_item = brain.get("攻击行为逻辑") if brain else None
        p = self.world.player
        nearby_piles = self.world.get_nearby_piles(p.x, p.y) if renderer.is_panel_open("backpack") else None
        renderer.draw(self.screen.canvas, self.world, self.animator, self.player_path, knowledge_items, skill_item, self.inspected_entity, self.inspected_item, nearby_piles)
        self.screen.end_frame()

    def run(self):
        import traceback
        while self.running:
            try:
                self.handle_events()
                self.update()
                self.draw()
                self.clock.tick(config.FPS)
            except Exception:
                traceback.print_exc(file=sys.stderr)
                self.running = False
        self.quit()

    def quit(self):
        pygame.quit()
