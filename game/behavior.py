from collections import deque
import config


def bfs_path(start, goal, world, piece, max_dist=30):
    if start == goal:
        return []

    dx, dy = goal[0] - start[0], goal[1] - start[1]
    if abs(dx) <= 1 and abs(dy) <= 1:
        return [(dx, dy)]

    dirs = config.DIRS_8
    is_giant = piece.body_size > config.SLOT_CAPACITY
    old_x, old_y = piece.x, piece.y

    goal_walkable = world.is_walkable(goal[0], goal[1], piece) if not is_giant else True

    visited = set()
    came_from = {}
    q = deque()
    q.append(start)
    visited.add(start)
    dist = {start: 0}
    diag_count = {start: 0}
    found = None
    best_goal_dist = None
    best_goal_diag = None
    best_goal_parent = None

    while q:
        cx, cy = q.popleft()
        d = dist[(cx, cy)]
        if best_goal_dist is not None and d >= best_goal_dist:
            break
        if d >= max_dist:
            continue

        if not is_giant and (abs(cx - goal[0]) + abs(cy - goal[1])) <= 1:
            found = (cx, cy)
            break

        piece.x, piece.y = cx, cy

        for dx, dy in dirs:
            nx, ny = cx + dx, cy + dy
            np = (nx, ny)

            new_diag = diag_count[(cx, cy)] + (1 if dx != 0 and dy != 0 else 0)

            if np == goal:
                if best_goal_dist is None or (d + 1 == best_goal_dist and new_diag < best_goal_diag):
                    best_goal_dist = d + 1
                    best_goal_diag = new_diag
                    best_goal_parent = (cx, cy)
                continue

            if np in visited:
                if dist[np] == d + 1 and new_diag < diag_count[np]:
                    came_from[np] = (cx, cy)
                    diag_count[np] = new_diag
                continue

            if is_giant:
                if not world._can_giant_move_to(piece, nx, ny):
                    continue
            else:
                if not world.is_walkable(nx, ny, piece):
                    continue

            visited.add(np)
            came_from[np] = (cx, cy)
            diag_count[np] = new_diag
            dist[np] = d + 1
            q.append(np)

    piece.x, piece.y = old_x, old_y

    if best_goal_parent is not None and found is None:
        came_from[goal] = best_goal_parent
        found = goal

    if found is None:
        # 回退机制暂注释
        #if start != goal:
        #    ddx = max(-1, min(1, goal[0] - start[0]))
        #    ddy = max(-1, min(1, goal[1] - start[1]))
        #    return [(ddx, ddy)]
        return []

    if found == start:
        # 回退机制暂注释
        #ddx = max(-1, min(1, goal[0] - start[0]))
        #ddy = max(-1, min(1, goal[1] - start[1]))
        #return [(ddx, ddy)]
        return []

    steps = []
    cur = found
    while True:
        prev = came_from.get(cur)
        if prev is None:
            break
        if prev == start:
            steps.insert(0, (cur[0] - prev[0], cur[1] - prev[1]))
            break
        steps.insert(0, (cur[0] - prev[0], cur[1] - prev[1]))
        cur = prev

    if not is_giant and goal != found:
        last_step = (goal[0] - found[0], goal[1] - found[1])
        if goal_walkable or (world._entity_at(goal[0], goal[1], piece) and
                             piece.is_hostile_to(world._entity_at(goal[0], goal[1], piece))):
            if len(last_step) == 2 and (last_step[0] != 0 or last_step[1] != 0):
                steps.append(last_step)

    return steps


class Behavior:
    def get_action(self, piece, world):
        raise NotImplementedError


class PlayerBehavior(Behavior):
    def __init__(self):
        self.queue = []

    def get_action(self, piece, world):
        if not self.queue:
            return None

        cx, cy = piece.x, piece.y
        for dx, dy in self.queue:
            nx, ny = cx + dx, cy + dy
            if world.is_walkable(nx, ny, piece):
                cx, cy = nx, ny
                continue
            # 目标格有敌对实体 → 允许通过（攻击由 _execute_action 触发）
            target = world._entity_at(nx, ny, piece)
            if target and piece.is_hostile_to(target):
                cx, cy = nx, ny
                continue
            self.queue.clear()
            return None

        return self.queue.pop(0)


class RedSlimeBehavior(Behavior):
    def __init__(self):
        self.dir_index = 0
        self.dir_cycle = config.DIRS_4[:]

    def get_action(self, piece, world):
        for _ in range(4):
            dx, dy = self.dir_cycle[self.dir_index % 4]
            self.dir_index += 1
            nx = piece.x + dx
            ny = piece.y + dy
            if world.is_walkable(nx, ny, piece):
                return dx, dy
        return None


class GreenSlimeBehavior(Behavior):
    def __init__(self):
        self.path = []

    def get_action(self, piece, world):
        if not self.path:
            target = world.player
            if target is None:
                return None
            self.path = bfs_path((piece.x, piece.y), (target.x, target.y), world, piece)
            if not self.path:
                return None
            self.path.reverse()

        dx, dy = self.path.pop()
        nx, ny = piece.x + dx, piece.y + dy
        if world.is_walkable(nx, ny, piece):
            return dx, dy
        self.path = []
        return None
