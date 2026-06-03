import config
from . import action_log
from .pieces import spawn_piece
from .item import make_item, make_anatomy_part, item_add_tag, item_effective_size, item_has_tag
from .shapes import SHAPES
from .combat import apply_attack, select_attack_limb
import random


class World:
    def __init__(self):
        self.map_data = [[config.TILE_FLOOR for _ in range(config.MAP_WIDTH)] for _ in range(config.MAP_HEIGHT)]
        self._place_walls()
        self._place_furniture()
        self.entities = []
        self.player = None
        self.turn = 0
        self.dropped_items = {}

    def _place_walls(self):
        blocks = [
            (1, 1), (2, 1), (3, 1), (4, 1),
            (35, 1), (36, 1), (37, 1), (38, 1),
            (1, 28), (2, 28), (3, 28), (4, 28),
            (35, 28), (36, 28), (37, 28), (38, 28),
            (20, 14), (21, 14), (22, 14), (20, 15), (22, 15), (20, 16), (21, 16), (22, 16),
        ]
        for x, y in blocks:
            if 0 <= x < config.MAP_WIDTH and 0 <= y < config.MAP_HEIGHT:
                self.map_data[y][x] = config.TILE_WALL

    def _place_furniture(self):
        items = [
            (8, 8, config.TILE_TABLE),
            (8, 9, config.TILE_CHAIR),
            (8, 10, config.TILE_CHAIR),
            (2, 8, config.TILE_TABLE),
            (2, 9, config.TILE_CHAIR),
        ]
        for x, y, tile_type in items:
            if 0 <= x < config.MAP_WIDTH and 0 <= y < config.MAP_HEIGHT:
                self.map_data[y][x] = tile_type

    def is_walkable(self, x, y, piece=None):
        if x < 0 or x >= config.MAP_WIDTH or y < 0 or y >= config.MAP_HEIGHT:
            return False
        tile = self.map_data[y][x]
        body = piece.body_size if piece is not None else 1
        if body > 0 and tile == config.TILE_WALL:
            return False
        if body > 0:
            if self._is_giant_blocking(x, y, piece):
                return False
            furniture_body = config.TILE_BODY.get(tile, 0)
            if tile == config.TILE_ITEM_PILE:
                furniture_body = self._pile_body(x, y)
            occupied = self._get_effective_occupancy(x, y, piece)
            if occupied + body + furniture_body > config.SLOT_CAPACITY:
                return False
        return True

    def _pile_body(self, x, y):
        items = self.dropped_items.get((x, y))
        if not items:
            return 0
        return min(sum(item_effective_size(i) for i in items), config.SLOT_CAPACITY)

    def _can_drop(self, x, y, item_size):
        if x < 0 or x >= config.MAP_WIDTH or y < 0 or y >= config.MAP_HEIGHT:
            return False
        if self.map_data[y][x] == config.TILE_WALL:
            return False
        occupied = self._get_effective_occupancy(x, y, None)
        pile_body = self._pile_body(x, y)
        return occupied + pile_body + item_size <= config.SLOT_CAPACITY

    def drop_item(self, px, py, item):
        item_size = item_effective_size(item)
        candidates = [(px, py)] + [(px+dx, py+dy) for dx, dy in config.DIRS_4]
        for cx, cy in candidates:
            if self._can_drop(cx, cy, item_size):
                key = (cx, cy)
                if key not in self.dropped_items:
                    self.dropped_items[key] = []
                self.dropped_items[key].append(item)
                self.map_data[cy][cx] = config.TILE_ITEM_PILE
                return (cx, cy)
        return None

    def get_nearby_piles(self, x, y):
        candidates = [(x, y)] + [(x+dx, y+dy) for dx, dy in config.DIRS_4]
        result = []
        for cx, cy in candidates:
            items = self.dropped_items.get((cx, cy))
            if items:
                result.append((cx, cy, items))
        return result

    def _remove_from_pile(self, item):
        for key, items in list(self.dropped_items.items()):
            if item in items:
                items.remove(item)
                if not items:
                    del self.dropped_items[key]
                    x, y = key
                    if self.map_data[y][x] == config.TILE_ITEM_PILE:
                        self.map_data[y][x] = config.TILE_FLOOR
                return

    def eject_orphans(self, orphans, item):
        survivors = [o for o in orphans if not item_has_tag(o, "镀层易碎")]
        if not survivors:
            return
        for entity in self.entities:
            if self._find_item_in_inventory_tree(item, entity.inventory):
                entity.inventory.extend(survivors)
                return
            if self._find_item_in_anatomy_tree(item, entity.anatomy):
                for o in survivors:
                    self.drop_item(entity.x, entity.y, o)
                return
        for o in survivors:
            self.drop_item(self.player.x, self.player.y, o)

    def _find_item_in_inventory_tree(self, item, container):
        if not isinstance(container, list):
            return False
        if item in container:
            return True
        for sub in container:
            if self._search_item_slots(item, sub):
                return True
        return False

    def _find_item_in_anatomy_tree(self, item, anatomy):
        for part in anatomy:
            shape = SHAPES.get(part.get("shape"))
            if not shape:
                continue
            for sn, sd in shape.get("slots", {}).items():
                sub = part.get(sn)
                if sub is None:
                    continue
                max_it = sd.get("max_items")
                subs = [sub] if max_it == 1 else list(sub)
                if item in subs:
                    return True
                for deeper in subs:
                    if self._search_item_slots(item, deeper):
                        return True
        return False

    def _search_item_slots(self, item, container_item):
        shape = SHAPES.get(container_item.get("shape"))
        if not shape:
            return False
        for sn, sd in shape.get("slots", {}).items():
            sub = container_item.get(sn)
            if sub is None:
                continue
            max_it = sd.get("max_items")
            subs = [sub] if max_it == 1 else list(sub)
            if item in subs:
                return True
            for deeper in subs:
                if self._search_item_slots(item, deeper):
                    return True
        return False

    def _get_effective_occupancy(self, x, y, skip_piece):
        total = 0
        for e in self.entities:
            if e is skip_piece:
                continue
            if e.body_size > config.SLOT_CAPACITY:
                cells = self.get_giant_cells(e)
                for cx, cy, role in cells:
                    if cx == x and cy == y:
                        if len(cells) == 1:
                            total += min(e.body_size, config.SLOT_CAPACITY)
                        else:
                            total += config.SLOT_CAPACITY
            else:
                if e.x == x and e.y == y:
                    total += e.body_size
        return total

    def _is_giant_blocking(self, x, y, moving_piece):
        for e in self.entities:
            if e is moving_piece:
                continue
            if e.body_size <= config.SLOT_CAPACITY:
                continue
            for cx, cy, _ in self.get_giant_cells(e):
                if cx == x and cy == y:
                    return True
        return False

    def get_giant_cells(self, piece):
        if piece.body_size <= config.SLOT_CAPACITY:
            return [(piece.x, piece.y, "main")]
        configs = self._get_giant_configs(piece)
        for cells in configs:
            if self._is_config_valid(piece, cells):
                return cells
        return configs[0]

    def _get_giant_configs(self, piece):
        ox, oy = piece.x, piece.y
        _, _, _, has_diag, diags = self._compute_giant_push(piece, ox, oy)

        if not has_diag:
            push_dx, push_dy, _, _, _ = self._compute_giant_push(piece, ox, oy)
            if push_dx == 0 and push_dy == 0:
                return [[(ox, oy, "main")]]
            cells = [(ox, oy, "main")]
            if push_dx != 0 and push_dy != 0:
                cells.append((ox + push_dx, oy + push_dy, "overflow"))
                cells.append((ox + push_dx, oy, "fill"))
                cells.append((ox, oy + push_dy, "fill"))
            elif push_dx != 0:
                cells.append((ox + push_dx, oy, "overflow"))
            else:
                cells.append((ox, oy + push_dy, "overflow"))
            return [cells]

        seen = set()
        configs = []
        for ndx, ndy in diags:
            ox_dir, oy_dir = -ndx, -ndy
            cells = (
                (ox, oy, "main"),
                (ox + ox_dir, oy + oy_dir, "overflow"),
                (ox + ox_dir, oy, "fill"),
                (ox, oy + oy_dir, "fill"),
            )
            key = tuple(sorted((cx, cy) for cx, cy, _ in cells))
            if key not in seen:
                seen.add(key)
                configs.append(list(cells))
        return configs

    def get_giant_hitzone_cells(self, piece):
        if piece.body_size <= config.SLOT_CAPACITY:
            return [(piece.x, piece.y)]
        configs = self._get_giant_configs(piece)
        all_cell_sets = [frozenset((cx, cy) for cx, cy, _ in cfg) for cfg in configs]
        if len(configs) == 1:
            return list(all_cell_sets[0])
        overlap = all_cell_sets[0]
        for s in all_cell_sets[1:]:
            overlap = overlap & s
        return list(overlap)

    def _is_config_valid(self, piece, cells):
        for cx, cy, _ in cells:
            if cx < 0 or cx >= config.MAP_WIDTH or cy < 0 or cy >= config.MAP_HEIGHT:
                return False
            if piece.body_size > 0 and self.map_data[cy][cx] == config.TILE_WALL:
                return False
            if self._is_giant_blocking(cx, cy, piece):
                return False
            gfb = config.TILE_BODY.get(self.map_data[cy][cx], 0)
            gocc = self._get_effective_occupancy(cx, cy, piece)
            if gfb + gocc > 0:
                return False
        return True

    def _compute_giant_push(self, piece, cx, cy):
        overflow = piece.body_size - config.SLOT_CAPACITY
        push_dx, push_dy = 0, 0
        reject_count = 0
        has_diag = False
        diags = []
        for ndx, ndy in config.DIRS_8:
            tx, ty = cx + ndx, cy + ndy
            if not self._can_accept_overflow(tx, ty, overflow, piece):
                push_dx -= ndx
                push_dy -= ndy
                reject_count += 1
                if ndx != 0 and ndy != 0:
                    has_diag = True
                    diags.append((ndx, ndy))
        push_dx = max(-1, min(1, push_dx))
        push_dy = max(-1, min(1, push_dy))
        return push_dx, push_dy, reject_count, has_diag, diags

    def _is_giant_squeezed(self, piece):
        if piece.body_size <= config.SLOT_CAPACITY:
            return False
        configs = self._get_giant_configs(piece)
        return not any(self._is_config_valid(piece, cells) for cells in configs)

    def _can_accept_overflow(self, x, y, overflow, piece):
        if x < 0 or x >= config.MAP_WIDTH or y < 0 or y >= config.MAP_HEIGHT:
            return False
        tile = self.map_data[y][x]
        if tile == config.TILE_WALL:
            return False
        furniture_body = config.TILE_BODY.get(tile, 0)
        occupied = self._get_effective_occupancy(x, y, piece)
        return occupied + furniture_body + overflow <= config.SLOT_CAPACITY

    def _can_giant_move_to(self, piece, nx, ny):
        if self._is_giant_squeezed(piece):
            return False
        if nx < 0 or nx >= config.MAP_WIDTH or ny < 0 or ny >= config.MAP_HEIGHT:
            return False

        dx = nx - piece.x
        dy = ny - piece.y

        old_x, old_y = piece.x, piece.y

        piece.x, piece.y = nx, ny
        configs = self._get_giant_configs(piece)
        piece.x, piece.y = old_x, old_y

        current_cells = self.get_giant_cells(piece)

        for cells in configs:
            if not self._is_config_valid(piece, cells):
                continue
            if not self._is_shift_valid(piece, current_cells, dx, dy):
                continue
            return True

        return False

    def _is_shift_valid(self, piece, cells, dx, dy):
        overflow = piece.body_size - config.SLOT_CAPACITY
        for cx, cy, role in cells:
            sx, sy = cx + dx, cy + dy
            if sx < 0 or sx >= config.MAP_WIDTH or sy < 0 or sy >= config.MAP_HEIGHT:
                return False
            if piece.body_size > 0 and self.map_data[sy][sx] == config.TILE_WALL:
                return False
            if self._is_giant_blocking(sx, sy, piece):
                return False
            gfb = config.TILE_BODY.get(self.map_data[sy][sx], 0)
            gocc = self._get_effective_occupancy(sx, sy, piece)
            if role == "main":
                if gfb + gocc + config.SLOT_CAPACITY > config.SLOT_CAPACITY:
                    return False
            elif role == "overflow":
                if gfb + gocc + overflow > config.SLOT_CAPACITY:
                    return False
            else:
                if gfb + gocc > 0:
                    return False
        return True

    def spawn_player(self, x, y):
        self.player = spawn_piece(self, "Player", x, y)
        self.player.anatomy.insert(1, make_anatomy_part("操作肢体", "血肉", 0.2))
        self.player._scale_anatomy()
        self.player.nutrition_max = 250 * self.player.body_size
        self.player.nutrition = self.player.nutrition_max

        limbs = [p for p in self.player.anatomy if SHAPES.get(p["shape"], {}).get("name") == "操作肢体"]
        for i, limb in enumerate(limbs):
            coating = make_item("层型", "皮肤", 0.02)
            limb["镀层"] = coating
            limb["_name"] = "左手" if i == 0 else "右手"
            limb["骨_0"] = make_item("骨头", "骨", 0.3)
            limb["骨_1"] = make_item("骨头", "骨", 0.3)

        for part in self.player.anatomy:
            pshape = SHAPES.get(part["shape"])
            if pshape:
                for sn, sd in pshape.get("slots", {}).items():
                    if "固定" in sd.get("tags", {}):
                        sub = part.get(sn)
                        if sub is not None:
                            max_it = sd.get("max_items")
                            if max_it == 1:
                                sub["_hidden"] = True
                            else:
                                for s in sub:
                                    s["_hidden"] = True

        sword = make_item("剑型", "铜", 2.0)
        handle = make_item("棍型", "木", 0.4)
        sword["零件"] = handle
        self.player.inventory.append(sword)

        brain = next((p for p in self.player.anatomy if p.get("shape") == "脑组织"), None)
        if brain is not None:
            skill = make_item("恒古法", "思维", 1.0)
            skill["_hidden"] = True
            brain.setdefault("知识", []).append(skill)
            brain["攻击行为逻辑"] = skill
            skill2 = make_item("孤手法", "思维", 1.0)
            skill2["_hidden"] = True
            brain["知识"].append(skill2)

        wsword = make_item("剑型", "木", 0.3)
        whandle = make_item("棍型", "木", 0.06)
        wsword["零件"] = whandle
        wsword["integrity"] = 5.0
        self.player.inventory.append(wsword)

        bread_dagger = make_item("剑型", "面包", 0.3)
        bread_dagger["零件"] = make_item("棍型", "木", 0.06)
        self.player.inventory.append(bread_dagger)

        bread_longsword = make_item("剑型", "面包", 2.0)
        bread_longsword["零件"] = make_item("棍型", "木", 0.4)
        self.player.inventory.append(bread_longsword)

        brick = make_item("锭形", "面包", 1.0)
        brick["镀层"] = make_item("层型", "棕色面包", 0.1)
        self.player.inventory.append(brick)

        stick = make_item("棍型", "木", 1.0)
        stick["镀层"] = make_item("层型", "树皮", 0.1)
        self.player.inventory.append(stick)

        hand = make_item("操作肢体", "血肉", 1.0)
        hand["镀层"] = make_item("层型", "皮肤", 0.1)
        self.player.inventory.append(hand)

        ring = make_item("环形", "铁", 0.05)
        left_hand = limbs[0]
        left_hand["装备_0"] = ring
        self.player.armor_defense = 1
        self.player.armor_hp = 100

        donut = make_item("环形", "铁", 0.05)
        donut["_name"] = "甜甜铁圈"
        item_add_tag(donut, "有机")
        item_add_tag(donut, "食物", {"营养成分": ["12"]})
        self.player.inventory.append(donut)

        poem = make_item("板形", "纸", 0.1)
        poem["_name"] = "诗篇"
        poem["_written"] = "危楼高百尺，\n手可摘星辰。\n不敢高声语，\n恐惊天上人。"
        item_add_tag(poem, "文本")
        self.player.inventory.append(poem)

        piles = [
            ((7, 8), [make_item("剑型", "面包", 2.0)]),
            ((9, 8), [make_item("剑型", "木", 1.0)]),
            ((11, 8), [make_item("剑型", "骨", 0.5)]),
            ((13, 8), [make_item("剑型", "血肉", 0.2)]),
        ]
        piles[0][1][0]["零件"] = make_item("棍型", "木", 0.4)
        piles[1][1][0]["零件"] = make_item("棍型", "木", 0.2)
        piles[2][1][0]["零件"] = make_item("棍型", "木", 0.1)
        for (px, py), pitems in piles:
            self.map_data[py][px] = config.TILE_ITEM_PILE
            self.dropped_items[(px, py)] = pitems

        return self.player

    def spawn_red_slime(self, x, y):
        slime = spawn_piece(self, "RedSlime", x, y)
        slime.inventory.append(make_item("锭形", "铁", 0.1))
        return slime

    def spawn_green_slime(self, x, y):
        slime = spawn_piece(self, "GreenSlime", x, y)
        slime.inventory.append(make_item("锭形", "面包", 0.1))
        slime.armor_defense = 1
        slime.armor_hp = 100
        return slime

    def resolve_step_cycle(self, settle_callback=None):
        """③-⑩ 步循环。返回 {entity: [(x,y), ...]} 用于动画，无动作返回 None。"""
        all_paths = {}

        # ③ 玩家行动（从队列取一步）
        player_acted = False
        if self.player.behavior and self.player.behavior.queue:
            self._execute_action(self.player, all_paths)
            player_acted = True

        # ④ 结算
        if settle_callback:
            settle_callback(self.player, not player_acted)

        # ⑤-⑩ 循环
        while True:
            # ⑤ 检查
            if self.player.can_act():
                # ⑨-⑩ AI 冲刺：所有能动的 AI 轮流行动（哈希顺序），每轮每人一次
                acted = True
                while acted:
                    acted = False
                    ready = sorted(
                        [e for e in self.entities if e is not self.player and not e.dead and e.can_act()],
                        key=lambda e: id(e)
                    )
                    for e in ready:
                        acted = True
                        waited = not self._execute_action(e, all_paths)
                        if settle_callback:
                            settle_callback(e, waited)
                break

            ready_non_player = [
                e for e in self.entities
                if e is not self.player and not e.dead and e.can_act()
            ]

            if ready_non_player:
                # ⑥ 按哈希顺序取一个行动
                chosen = sorted(ready_non_player, key=lambda e: id(e))[0]
                waited = not self._execute_action(chosen, all_paths)
                if settle_callback:
                    settle_callback(chosen, waited)
                # ⑦ → 回⑤
                continue

            # ⑧ 全体注能 → 回⑤
            for e in self.entities:
                e.energy += config.ENERGY_PER_TICK

        return all_paths if all_paths else None

    def _execute_action(self, piece, paths):
        if piece.behavior is None:
            return False

        piece.hit_by = None

        action = piece.behavior.get_action(piece, self)
        if action is None:
            piece.spend_energy()
            return False

        dx, dy = action
        bx, by = piece.x, piece.y
        nx, ny = bx + dx, by + dy

        target = self._entity_at(nx, ny, exclude=piece)
        if target and piece.is_hostile_to(target):
            # 检查装备的「攻击行为逻辑」技能（仅 anatomy 实体有脑子）
            brain = None
            limb = None
            anatomy = getattr(piece, "anatomy", None)
            if anatomy:
                brain = next((p for p in anatomy if p.get("shape") == "脑组织"), None)
                skill = brain.get("攻击行为逻辑") if brain is not None else None
                skill_shape = skill.get("shape") if skill is not None else None
                if skill_shape == "孤手法" and random.random() < 0.2:
                    pass
                elif skill_shape == "孤手法" and skill is not None and "选用肢体" in skill:
                    li = skill["选用肢体"]
                    if 0 <= li < len(anatomy):
                        limb = anatomy[li]
                else:
                    limb = select_attack_limb(piece)
            else:
                limb = select_attack_limb(piece)
            if limb:
                weapon = limb.get("持物") or limb
                apply_attack(weapon, piece, target)
                target.hit_by = piece
            if piece not in paths:
                paths[piece] = [(bx, by)]
            mx = bx + dx * 0.5
            my = by + dy * 0.5
            paths[piece].append((mx, my))
            paths[piece].append((bx, by))
            piece.spend_energy()
            action_log.log(self.turn, piece.name, "ATTACK", (bx, by), (nx, ny))
            return True

        if piece not in paths:
            paths[piece] = [(bx, by)]

        piece.spend_energy()

        can_move = False
        if piece.body_size > config.SLOT_CAPACITY:
            can_move = self._can_giant_move_to(piece, nx, ny)
        else:
            can_move = self.is_walkable(nx, ny, piece)

        if can_move:
            piece.x = nx
            piece.y = ny
            paths[piece].append((nx, ny))
            action_log.log(self.turn, piece.name, "MOVE", (bx, by), (nx, ny))
        else:
            mx = bx + dx * 0.5
            my = by + dy * 0.5
            paths[piece].append((mx, my))
            paths[piece].append((bx, by))
            action_log.log(self.turn, piece.name, "BUMP", (bx, by), (bx, by))
        return True

    def _entity_at(self, x, y, exclude=None):
        for e in self.entities:
            if e is exclude:
                continue
            if e.dead:
                continue
            if e.x == x and e.y == y:
                return e
        return None

    def camera_offset(self, visual_px=None, visual_py=None):
        ts = config.TILE_SIZE
        target_cx = self.player.x * ts if visual_px is None else visual_px
        target_cy = self.player.y * ts if visual_py is None else visual_py
        center_col = config.VIEWPORT_TILES_W // 2
        center_row = config.VIEWPORT_TILES_H // 2
        ox = target_cx - center_col * ts
        oy = target_cy - center_row * ts
        ox = max(0, min(ox, config.MAP_WIDTH * ts - config.INTERNAL_WIDTH))
        oy = max(0, min(oy, config.MAP_HEIGHT * ts - config.INTERNAL_HEIGHT))
        return ox, oy
