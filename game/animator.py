import config


class Animator:
    def __init__(self, paths, total_frames=20):
        self.paths = paths
        self.total_frames = total_frames
        self.frame = 0

    def is_done(self):
        return self.frame >= self.total_frames

    def advance(self):
        self.frame += 1

    def get_visual_pos(self, entity):
        ts = config.TILE_SIZE
        if entity not in self.paths:
            return entity.x * ts, entity.y * ts

        path = self.paths[entity]
        seg_count = len(path) - 1
        if seg_count == 0:
            return path[0][0] * ts, path[0][1] * ts

        progress = self.frame / self.total_frames
        total_progress = progress * seg_count
        idx = int(total_progress)
        frac = total_progress - idx

        if idx >= seg_count:
            px, py = path[-1]
            return px * ts, py * ts

        x1, y1 = path[idx]
        x2, y2 = path[idx + 1]
        vx = (x1 + (x2 - x1) * frac) * ts
        vy = (y1 + (y2 - y1) * frac) * ts
        return vx, vy
