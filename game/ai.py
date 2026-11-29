"""
Pilote IA haute performance (Spatial Hash O(1) + Multi-cœurs Python 3.14t).
Cadence adaptative 100 Hz -> 10 Hz en arrière-plan.
"""

from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
import math
import os
import threading
import time
from ecs import AIDriver, KartPhysics, RaceProgress, Sprite, Transform, World


def build_track_flow_field(map_w: int, map_h: int, is_road_fn, is_wall_fn, is_finish_fn):
    """Déroule le circuit par propagation BFS (0 -> N) depuis la ligne de départ."""
    road_set = set()
    for gy in range(map_h):
        for gx in range(map_w):
            if is_road_fn(gx + 0.5, gy + 0.5) and not is_wall_fn(gx + 0.5, gy + 0.5):
                road_set.add((gx, gy))

    if not road_set:
        return {(1, 1): 0}, [(1, 1)]

    finish_cells = sorted((gx, gy) for gx, gy in road_set if is_finish_fn(gx + 0.5, gy + 0.5))
    if not finish_cells:
        finish_cells = [min(road_set)]

    dist_map = {cell: 0 for cell in finish_cells}
    queue = deque()
    blocked_back = set()

    for fx, fy in finish_cells:
        if (fx, fy - 1) in road_set and (fx, fy - 1) not in dist_map:
            dist_map[(fx, fy - 1)] = 1
            queue.append((fx, fy - 1))
            if (fx, fy + 1) in road_set:
                blocked_back.add((fx, fy + 1))
        elif (fx + 1, fy) in road_set and (fx + 1, fy) not in dist_map:
            dist_map[(fx + 1, fy)] = 1
            queue.append((fx + 1, fy))
            if (fx - 1, fy) in road_set:
                blocked_back.add((fx - 1, fy))

    if not queue:
        for fx, fy in finish_cells:
            for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
                nb = (fx + dx, fy + dy)
                if nb in road_set and nb not in dist_map:
                    dist_map[nb] = 1
                    queue.append(nb)
                    break
            if queue:
                break

    while queue:
        cx, cy = queue.popleft()
        nd = dist_map[(cx, cy)] + 1
        for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
            nb = (cx + dx, cy + dy)
            if nb in road_set and nb not in dist_map and nb not in blocked_back:
                dist_map[nb] = nd
                queue.append(nb)

    max_d = max(dist_map.values(), default=0)
    for cell in road_set:
        if cell not in dist_map:
            max_d += 1
            dist_map[cell] = max_d

    ordered = sorted(road_set, key=lambda c: (dist_map[c], c, c))
    progress_map = {cell: idx for idx, cell in enumerate(ordered)}
    return progress_map, ordered

class AIDriverSystem:
    """Pilote IA optimisé par grille spatiale O(1) et réparti sur les cœurs workers."""

    PROBE_ANGLES = (
        math.radians(-60.0),
        math.radians(-40.0),
        math.radians(-20.0),
        0.0,
        math.radians(20.0),
        math.radians(40.0),
        math.radians(60.0),
    )
    REAR_PROBE_ANGLE = math.pi

    def __init__(self, is_wall_fn, is_road_fn, progress_map: dict, ordered_cells: list):
        self.is_wall = is_wall_fn
        self.is_road = is_road_fn
        self.progress_map = progress_map
        self.ordered_cells = ordered_cells
        self.total_cells = max(1, len(ordered_cells))
        self.road_set = set(ordered_cells)

        self.wall_set = set()
        if ordered_cells:
            max_x = max(x for x, _ in ordered_cells) + 6
            max_y = max(y for _, y in ordered_cells) + 6
            for gy in range(-2, max_y):
                for gx in range(-2, max_x):
                    if is_wall_fn(gx + 0.5, gy + 0.5):
                        self.wall_set.add((gx, gy))

        total_cores = os.cpu_count() or 2
        self.worker_count = max(1, total_cores - 2)
        self.executor = ThreadPoolExecutor(max_workers=self.worker_count, thread_name_prefix="AIWorker")
        self._running = False
        self.current_hz = 100

    def start_adaptive_loop(self, world: World, max_hz: float = 100.0, min_hz: float = 10.0):
        self._running = True
        self._world = world
        self._min_dt = 1.0 / max_hz
        self._max_dt = 1.0 / min_hz
        self.current_hz = int(max_hz)
        self._bg_thread = threading.Thread(target=self._adaptive_loop, name="AIMasterAdaptive", daemon=True)
        self._bg_thread.start()

    def _adaptive_loop(self):
        last = time.perf_counter()
        adaptive_dt = self._min_dt
        while self._running:
            try:
                t0 = time.perf_counter()
                dt = min(t0 - last, 0.12)
                last = t0

                self.update(self._world, dt)

                elapsed = time.perf_counter() - t0
                adaptive_dt = min(self._max_dt, max(self._min_dt, elapsed * 2.2))
                self.current_hz = int(round(1.0 / adaptive_dt))

                sleep_time = adaptive_dt - elapsed
                if sleep_time > 0.0005:
                    time.sleep(sleep_time)
            except Exception as e:
                print(f"[ERREUR THREAD IA] {e}")
                time.sleep(0.1)

    def shutdown(self):
        self._running = False
        self.executor.shutdown(wait=False)

    def spawn_opponents(self, world: World, ordered_cells: list, car_textures: list, player_car_idx: int,
                        base_spd: float, grass_spd: float, accel: float, count: int = 7):
        n_cells = len(ordered_cells)
        for i in range(count):
            row_back = (i // 2) + 2
            lane_offset = -0.22 if (i % 2 == 0) else 0.22
            spawn_idx = (n_cells - row_back) % n_cells
            ax, ay = ordered_cells[spawn_idx]
            nxt_x, nxt_y = ordered_cells[(spawn_idx + 1) % n_cells]
            ai_angle = math.atan2(-(nxt_x - ax), -(nxt_y - ay))

            sx = ax + 0.5 + math.cos(ai_angle) * lane_offset
            sy = ay + 0.5 - math.sin(ai_angle) * lane_offset
            if self.is_wall(sx, sy):
                sx, sy = ax + 0.5, ay + 0.5

            ai_tex = car_textures[(player_car_idx + i + 1) % len(car_textures)]
            ai_comp = AIDriver(skill=1.0)
            ai_comp.visited.append((ax, ay))

            world.create_entity(
                Transform(sx, sy, ai_angle),
                KartPhysics(max_road_speed=base_spd, max_grass_speed=grass_spd, accel_rate=accel),
                Sprite(ai_tex),
                ai_comp,
                RaceProgress(),
            )

    def _nearest_track_index(self, x: float, y: float) -> int:
        ix, iy = int(x), int(y)
        idx = self.progress_map.get((ix, iy))
        if idx is not None:
            return idx
        for r in range(1, 4):
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    idx = self.progress_map.get((ix + dx, iy + dy))
                    if idx is not None:
                        return idx
        return 0

    def _cast_probe(self, eid: int, x: float, y: float, ray_angle: float, spatial_grid: dict, max_dist: float = 3.2):
        step = 0.28
        d = step
        sin_a, cos_a = math.sin(ray_angle), math.cos(ray_angle)
        road_hits = 0
        steps_count = 0
        kart_penalty = 0.0
        road_set = self.road_set
        wall_set = self.wall_set

        while d <= max_dist:
            px = x - sin_a * d
            py = y - cos_a * d
            gx, gy = int(px), int(py)
            if (gx, gy) in wall_set:
                break
            steps_count += 1
            if (gx, gy) in road_set:
                road_hits += 1

            cell_karts = spatial_grid.get((gx, gy))
            if cell_karts:
                for oeid, ox, oy in cell_karts:
                    if oeid != eid:
                        dx, dy = px - ox, py - oy
                        if dx * dx + dy * dy < 0.13:
                            kart_penalty += (max_dist - d) * 1.4
            d += step

        free_dist = d - step
        road_ratio = (road_hits / steps_count) if steps_count > 0 else 0.0
        return free_dist, road_ratio, kart_penalty

    def _compute_batch(self, batch_args: tuple):
        tasks, spatial_grid, dt = batch_args
        return [self._compute_single_ai(task, spatial_grid, dt) for task in tasks]

    def _compute_single_ai(self, task_data: tuple, spatial_grid: dict, dt: float):
        eid, x, y, angle, speed, max_road_speed, max_grass_speed, accel_rate, stuck_timer, reverse_timer, reverse_dir = task_data

        rear_clear, _, rear_kart_pen = self._cast_probe(eid, x, y, angle + self.REAR_PROBE_ANGLE, spatial_grid, max_dist=1.6)

        if abs(speed) < 0.55:
            stuck_timer += dt
            if stuck_timer > 0.65:
                reverse_timer = 0.38 if rear_clear > 0.55 else 0.15
                stuck_timer = 0.0
                reverse_dir = -reverse_dir
        else:
            stuck_timer = max(0.0, stuck_timer - dt * 2.5)

        if reverse_timer > 0.0:
            reverse_timer -= dt
            new_angle = angle + math.radians(160.0) * reverse_dir * dt
            new_speed = -2.0 if (rear_clear > 0.45 and rear_kart_pen < 0.5) else 0.6
            return eid, new_angle, new_speed, stuck_timer, reverse_timer, reverse_dir

        cur_idx = self._nearest_track_index(x, y)
        step_ahead = max(3, self.total_cells // 35)
        aim_gx, aim_gy = self.ordered_cells[(cur_idx + step_ahead) % self.total_cells]
        track_heading = math.atan2(-(aim_gx + 0.5 - x), -(aim_gy + 0.5 - y))
        signed_err = (track_heading - angle + math.pi) % (2.0 * math.pi) - math.pi

        if abs(signed_err) > math.radians(85.0):
            max_turn = math.radians(280.0)
            turn_dir = 1.0 if signed_err > 0.0 else -1.0
            new_angle = angle + turn_dir * max_turn * dt
            new_speed = speed + (1.4 - speed) * min(1.0, 4.0 * dt)
            return eid, new_angle, new_speed, stuck_timer, reverse_timer, reverse_dir

        best_score = -1e9
        best_offset = 0.0
        center_clear = 3.2

        for offset in self.PROBE_ANGLES:
            probe_angle = angle + offset
            free_dist, road_ratio, kart_pen = self._cast_probe(eid, x, y, probe_angle, spatial_grid, max_dist=3.2)
            if offset == 0.0:
                center_clear = free_dist

            heading_err = abs((track_heading - probe_angle + math.pi) % (2.0 * math.pi) - math.pi)
            score = free_dist * 2.6 + road_ratio * 2.5 - heading_err * 4.2 - abs(offset) * 0.30 - kart_pen

            if score > best_score:
                best_score = score
                best_offset = offset

        max_turn = math.radians(250.0)
        turn_cmd = max(-max_turn * dt, min(max_turn * dt, best_offset * 8.0 * dt))
        new_angle = angle + turn_cmd

        on_road = (int(x), int(y)) in self.road_set
        max_spd = max_road_speed if on_road else max_grass_speed
        defense_boost = 1.08 if rear_kart_pen > 0.4 else 1.0
        brake_factor = min(1.0, max(0.45, (center_clear / 1.6) * defense_boost))
        target_spd = max_spd * brake_factor
        new_speed = speed + (target_spd - speed) * min(1.0, accel_rate * dt)

        return eid, new_angle, new_speed, stuck_timer, reverse_timer, reverse_dir

    def update(self, world: World, dt: float):
        spatial_grid = defaultdict(list)
        for eid, (tr,) in world.query(Transform):
            spatial_grid[(int(tr.x), int(tr.y))].append((eid, tr.x, tr.y))

        ai_entities = {}
        tasks = []
        for eid, (tr, phys, ai) in world.query(Transform, KartPhysics, AIDriver):
            ai_entities[eid] = (tr, phys, ai)
            tasks.append((
                eid, tr.x, tr.y, tr.angle,
                phys.speed, phys.max_road_speed, phys.max_grass_speed, phys.accel_rate,
                ai.stuck_timer, ai.reverse_timer, ai.reverse_dir
            ))

        if not tasks:
            return

        chunk_size = max(1, (len(tasks) + self.worker_count - 1) // self.worker_count)
        batches = [
            (tasks[i:i + chunk_size], spatial_grid, dt)
            for i in range(0, len(tasks), chunk_size)
        ]

        for batch_res in self.executor.map(self._compute_batch, batches):
            for eid, new_angle, new_speed, stuck_timer, reverse_timer, reverse_dir in batch_res:
                tr, phys, ai = ai_entities[eid]
                tr.angle = new_angle
                phys.speed = new_speed
                ai.stuck_timer = stuck_timer
                ai.reverse_timer = reverse_timer
                ai.reverse_dir = reverse_dir
