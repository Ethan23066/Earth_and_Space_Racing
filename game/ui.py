"""
HUD / Interface de course en pixel-art procédural pour R2D2Engine2D.
Affiche : Position, Tour, Santé exacte (barre + %), Temps au tour, Dernier tour, Écart et Minimap.
"""

import _r2d2

FONT_3X5 = {
    "0": ("111", "101", "101", "101", "111"),
    "1": ("010", "110", "010", "010", "111"),
    "2": ("111", "001", "111", "100", "111"),
    "3": ("111", "001", "111", "001", "111"),
    "4": ("101", "101", "111", "001", "001"),
    "5": ("111", "100", "111", "001", "111"),
    "6": ("111", "100", "111", "101", "111"),
    "7": ("111", "001", "001", "010", "010"),
    "8": ("111", "101", "111", "101", "111"),
    "9": ("111", "101", "111", "001", "111"),
    "A": ("010", "101", "111", "101", "101"),
    "C": ("111", "100", "100", "100", "111"),
    "E": ("111", "100", "110", "100", "111"),
    "G": ("111", "100", "101", "101", "111"),
    "H": ("101", "101", "111", "101", "101"),
    "I": ("111", "010", "010", "010", "111"),
    "L": ("100", "100", "100", "100", "111"),
    "M": ("101", "111", "111", "101", "101"),
    "O": ("111", "101", "101", "101", "111"),
    "P": ("111", "101", "111", "100", "100"),
    "R": ("110", "101", "110", "101", "101"),
    "S": ("111", "100", "111", "001", "111"),
    "T": ("111", "010", "010", "010", "010"),
    "V": ("101", "101", "101", "101", "010"),
    ".": ("000", "000", "000", "000", "010"),
    ":": ("000", "010", "000", "010", "000"),
    "+": ("000", "010", "111", "010", "000"),
    "-": ("000", "000", "111", "000", "000"),
    "/": ("001", "001", "010", "100", "100"),
    "%": ("101", "001", "010", "100", "101"),
}


def _build_glyph_tex(rows) -> _r2d2.Texture:
    first_row = next(iter(rows))
    w, h = len(first_row), len(rows)
    pixels = []
    for row in reversed(rows):
        for bit in row:
            pixels.extend((255, 255, 255, 255) if bit == "1" else (0, 0, 0, 0))
    tex = _r2d2.Texture()
    tex.load_from_memory(pixels, w, h, True)
    return tex


class RaceHUD:
    def __init__(self):
        self.glyphs = {ch: _build_glyph_tex(rows) for ch, rows in FONT_3X5.items()}
        self.box_tex = _r2d2.Texture()
        self.box_tex.load_from_memory([255, 255, 255, 255], 1, 1, True)

    def draw_text(self, draw_fn, text: str, x: float, y: float, cw: float, ch: float, col=(1.0, 1.0, 1.0, 1.0), align="left"):
        text = text.upper()
        step = cw * 1.32
        total_w = max(0.0, (len(text) - 1) * step)
        if align == "center":
            cursor_x = x - total_w * 0.5
        elif align == "right":
            cursor_x = x - total_w
        else:
            cursor_x = x

        for char in text:
            tex = self.glyphs.get(char)
            if tex:
                draw_fn(tex, cursor_x, y, cw, ch, angle=0.0, col=col)
            cursor_x += step

    def render(self, draw_fn, hp: float, lap: int, rank: int, total_karts: int, lap_pct: int, gap_pct: float):
        # Bandeau supérieur semi-sombre
        draw_fn(self.box_tex, 0.0, 0.89, 2.0, 0.22, angle=0.0, col=(0.02, 0.03, 0.05, 0.80))

        # 1. Gauche : Position (POS 1/8) et Tour actuel (LAP 2)
        pos_col = (1.0, 0.85, 0.25, 1.0) if rank == 1 else (0.9, 0.95, 1.0, 1.0)
        self.draw_text(draw_fn, f"POS {rank}/{total_karts}", -0.94, 0.93, 0.022, 0.042, col=pos_col, align="left")
        self.draw_text(draw_fn, f"LAP {lap}", -0.94, 0.86, 0.022, 0.042, col=(0.45, 0.85, 1.0, 1.0), align="left")

        # 2. Centre : Rapport de Santé (Barre visuelle + pourcentage exact)
        hp_clamped = max(0.0, min(100.0, hp))
        ratio = hp_clamped / 100.0
        hp_col = (0.2, 0.95, 0.45, 1.0) if ratio > 0.5 else (
            (1.0, 0.75, 0.2, 1.0) if ratio > 0.25 else (1.0, 0.25, 0.3, 1.0))

        bar_w = 0.50
        draw_fn(self.box_tex, 0.0, 0.93, bar_w + 0.015, 0.036, angle=0.0, col=(0.15, 0.18, 0.22, 1.0))
        if ratio > 0.0:
            fill_w = bar_w * ratio
            fill_x = -bar_w * 0.5 + fill_w * 0.5
            draw_fn(self.box_tex, fill_x, 0.93, fill_w, 0.026, angle=0.0, col=hp_col)

        self.draw_text(draw_fn, f"HP {int(round(hp_clamped))}%", 0.0, 0.86, 0.022, 0.042, col=hp_col, align="center")

        # 3. Droite : Progression exacte du tour (%) et écart de statut avec le rival
        self.draw_text(draw_fn, f"PROG {lap_pct}%", 0.94, 0.93, 0.022, 0.042, col=(0.95, 0.95, 1.0, 1.0), align="right")

        if rank == 1:
            self.draw_text(draw_fn, "GAP +0%", 0.94, 0.86, 0.020, 0.038, col=(0.25, 0.95, 0.5, 1.0), align="right")
        else:
            diff_pct = int(round(abs(gap_pct)))
            self.draw_text(draw_fn, f"GAP -{diff_pct}%", 0.94, 0.86, 0.020, 0.038, col=(1.0, 0.35, 0.4, 1.0),
                           align="right")

    def render_minimap_and_board(
            self,
            draw_fn,
            map_w: int,
            map_h: int,
            road_cells: list[tuple[int, int]],
            finish_cells: set[tuple[int, int]],
            karts_info: list[tuple[str, float, float, bool]],
            standings_progress: list[tuple[float, int, bool]],
    ):
        # --- 1. RAIL DE CLASSEMENT AVEC PASTILLES NUMÉROTÉES (Bord gauche) ---
        if standings_progress:
            rail_x = -0.92
            rail_y_min = -0.62
            rail_y_max = 0.62
            rail_h = rail_y_max - rail_y_min

            # Fond discret + trait vertical central
            draw_fn(self.box_tex, rail_x, 0.0, 0.11, rail_h + 0.10, angle=0.0, col=(0.02, 0.03, 0.05, 0.72))
            draw_fn(self.box_tex, rail_x, 0.0, 0.008, rail_h, angle=0.0, col=(0.45, 0.52, 0.62, 0.85))

            # Trie du 1er (index 0) au 8e (index 7)
            ordered = sorted(standings_progress, reverse=True)
            n_karts = len(ordered)

            # Dessine les bots d'abord, puis la pastille du joueur par-dessus
            badges = []
            for rank_idx, (_, lap_ratio, eid, is_player) in enumerate(ordered):
                rank_num = rank_idx + 1
                py = rail_y_min + max(0.0, min(1.0, lap_ratio)) * rail_h
                badges.append((is_player, rank_num, py))

            for is_player, rank_num, py in sorted(badges, key=lambda b: b):
                if is_player:
                    # Pastille joueur (double bordure or/cyan)
                    draw_fn(self.box_tex, rail_x, py, 0.068, 0.078, angle=0.0, col=(1.0, 0.85, 0.20, 1.0))
                    draw_fn(self.box_tex, rail_x, py, 0.056, 0.064, angle=0.0, col=(0.10, 0.80, 0.95, 1.0))
                    self.draw_text(draw_fn, str(rank_num), rail_x, py, 0.020, 0.036, col=(0.02, 0.04, 0.08, 1.0),
                                   align="center")
                else:
                    # Pastille bot
                    draw_fn(self.box_tex, rail_x, py, 0.048, 0.056, angle=0.0, col=(0.85, 0.25, 0.30, 0.92))
                    self.draw_text(draw_fn, str(rank_num), rail_x, py, 0.016, 0.028, col=(1.0, 1.0, 1.0, 1.0),
                                   align="center")

        # --- 2. MINIMAP TEMPS RÉEL (Bas-Droite) ---
        mm_h = 0.35
        mm_w = mm_h * (750.0 / 900.0)
        cx, cy = 0.95 - mm_w * 0.5, -0.95 + mm_h * 0.5

        draw_fn(self.box_tex, cx, cy, mm_w + 0.02, mm_h + 0.02, angle=0.0, col=(0.02, 0.03, 0.05, 0.85))

        cell_w = mm_w / max(1, map_w)
        cell_h = mm_h / max(1, map_h)
        x0 = cx - mm_w * 0.5
        y0 = cy + mm_h * 0.5

        for gx, gy in road_cells:
            px = x0 + (gx + 0.5) * cell_w
            py = y0 - (gy + 0.5) * cell_h
            col = (1.0, 1.0, 1.0, 0.95) if (gx, gy) in finish_cells else (0.42, 0.48, 0.56, 0.95)
            draw_fn(self.box_tex, px, py, cell_w * 0.95, cell_h * 0.95, angle=0.0, col=col)

        for _, kx, ky, is_player in sorted(karts_info, key=lambda item: item):
            px = x0 + kx * cell_w
            py = y0 - ky * cell_h
            dot_col = (0.15, 0.95, 1.0, 1.0) if is_player else (1.0, 0.30, 0.35, 1.0)
            dot_mul = 1.45 if is_player else 1.15
            draw_fn(self.box_tex, px, py, cell_w * dot_mul, cell_h * dot_mul, angle=0.0, col=dot_col)

    def cleanup(self):
        self.glyphs.clear()
        del self.box_tex
