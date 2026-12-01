"""
Menu principal natif OpenGL (_r2d2.Texture) pour Earth and Space Race.
Utilise des quads GPU colorés via shader + cache de textures de texte individuelles.
"""

import _r2d2

FONT_5X7 = {
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    "D": ("11100", "10010", "10001", "10001", "10001", "10010", "11100"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("11111", "00100", "00100", "00100", "00100", "00100", "11111"),
    "J": ("00111", "00010", "00010", "00010", "10010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "00000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    "0": ("01110", "10011", "10101", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00110", "01000", "10000", "11111"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("01110", "10000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00001", "01110"),
    ":": ("00000", "00100", "00100", "00000", "00100", "00100", "00000"),
    "/": ("00001", "00010", "00010", "00100", "01000", "01000", "10000"),
    "%": ("11001", "11010", "00100", "00100", "01011", "10011", "00000"),
    "<": ("00010", "00100", "01000", "10000", "01000", "00100", "00010"),
    ">": ("01000", "00100", "00010", "00001", "00010", "00100", "01000"),
    "#": ("01010", "11111", "01010", "01010", "11111", "01010", "00000"),
    "-": ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
    "|": ("00100", "00100", "00100", "00100", "00100", "00100", "00100"),
    " ": ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
}


class GameMenu:
    def __init__(self, num_tracks: int = 3):
        self.selected_row = 0  # 0: Jouer, 1: Circuit départ, 2: Véhicule, 3: Taille, 4: IA, 5: Quitter
        self.track_idx = 0
        self.num_tracks = max(1, num_tracks)
        self.car_idx = 0
        self.kart_scale = 0.42
        self.ai_count = 7
        self.input_cd = 0.0

        self._white_tex = _r2d2.Texture()
        self._white_tex.load_from_memory([255, 255, 255, 255], 1, 1, True)

        self._text_cache: dict[str, tuple[_r2d2.Texture, int, int]] = {}

    def _get_text_texture(self, text: str) -> tuple[_r2d2.Texture, int, int]:
        text = text.upper()
        cached = self._text_cache.get(text)
        if cached is not None:
            return cached

        w = max(1, len(text) * 6 - 1)
        h = 7
        buf = bytearray(w * h * 4)

        for idx, ch in enumerate(text):
            glyph = FONT_5X7.get(ch, FONT_5X7[" "])
            x_off = idx * 6
            for r, row_str in enumerate(glyph):
                gl_row = 6 - r
                for c, bit in enumerate(row_str):
                    if bit == "1":
                        p = (gl_row * w + (x_off + c)) * 4
                        buf[p : p + 4] = b"\xff\xff\xff\xff"

        tex = _r2d2.Texture()
        tex.load_from_memory(list(buf), w, h, True)
        self._text_cache[text] = (tex, w, h)
        return tex, w, h

    def _draw_box(self, draw_fn, x: float, y: float, w: float, h: float, fill_col: tuple, border_col: tuple, border_t: float = 0.008):
        draw_fn(self._white_tex, x, y, w + border_t * 2.0, h + border_t * 2.0, angle=0.0, col=border_col)
        draw_fn(self._white_tex, x, y, w, h, angle=0.0, col=fill_col)

    def _draw_label(self, draw_fn, x: float, y: float, text: str, pixel_h: float, col: tuple):
        tex, w, h = self._get_text_texture(text)
        aspect = 750.0 / 900.0
        sx = pixel_h * (w / h) * aspect
        draw_fn(tex, x, y, sx, pixel_h, angle=0.0, col=col)

    def update(self, win: _r2d2.Window, dt: float, num_cars: int) -> str | None:
        self.input_cd = max(0.0, self.input_cd - dt)
        if self.input_cd > 0.0:
            return None

        up = win.is_key_pressed(_r2d2.KEY_Z) or win.is_key_pressed(_r2d2.KEY_W) or win.is_key_pressed(_r2d2.KEY_UP)
        down = win.is_key_pressed(_r2d2.KEY_S) or win.is_key_pressed(_r2d2.KEY_DOWN)
        left = win.is_key_pressed(_r2d2.KEY_Q) or win.is_key_pressed(_r2d2.KEY_A) or win.is_key_pressed(_r2d2.KEY_LEFT)
        right = win.is_key_pressed(_r2d2.KEY_D) or win.is_key_pressed(_r2d2.KEY_RIGHT)
        confirm = win.is_key_pressed(257) or win.is_key_pressed(32)

        num_rows = 6
        if up:
            self.selected_row = (self.selected_row - 1) % num_rows
            self.input_cd = 0.16
        elif down:
            self.selected_row = (self.selected_row + 1) % num_rows
            self.input_cd = 0.16
        elif left or right:
            step = -1 if left else 1
            if self.selected_row == 1:
                self.track_idx = (self.track_idx + step) % self.num_tracks
            elif self.selected_row == 2 and num_cars > 0:
                self.car_idx = (self.car_idx + step) % num_cars
            elif self.selected_row == 3:
                self.kart_scale = round(max(0.24, min(0.76, self.kart_scale + step * 0.04)), 2)
            elif self.selected_row == 4:
                big_step = step * 5 if (self.ai_count > 20 or (self.ai_count == 20 and step > 0)) else step
                self.ai_count = max(4, self.ai_count + big_step)
            self.input_cd = 0.16
        elif confirm:
            self.input_cd = 0.25
            if self.selected_row == 0:
                return "START"
            if self.selected_row == 5:
                return "QUIT"

        return None

    def render(self, draw_fn, car_textures: list):
        self._draw_box(draw_fn, 0.0, 0.0, 1.48, 1.66, (0.04, 0.06, 0.10, 0.94), (0.0, 0.82, 1.0, 1.0), 0.010)

        self._draw_label(draw_fn, 0.0, 0.65, "EARTH AND SPACE RACE", 0.080, (0.0, 0.90, 1.0, 1.0))
        self._draw_label(draw_fn, 0.0, 0.53, "ROTATION DE CIRCUIT TOUS LES 3 TOURS", 0.034, (1.0, 0.75, 0.24, 1.0))

        items = [
            "LANCER LA COURSE",
            f"DEPART MAP : < #{self.track_idx + 1} / {self.num_tracks} >",
            f"VEHICULE : < #{self.car_idx + 1} / {max(1, len(car_textures))} >",
            f"TAILLE KARTS : < {int(round(self.kart_scale * 100))}% >",
            f"ADVERSAIRES IA : < {self.ai_count} >",
            "QUITTER",
        ]

        start_y = 0.34
        for i, label in enumerate(items):
            y = start_y - i * 0.175
            is_sel = (i == self.selected_row)
            fill_col = (0.0, 0.52, 0.78, 0.85) if is_sel else (0.10, 0.13, 0.20, 0.85)
            border_col = (1.0, 0.90, 0.30, 1.0) if is_sel else (0.28, 0.36, 0.48, 1.0)
            txt_col = (1.0, 1.0, 1.0, 1.0) if is_sel else (0.72, 0.78, 0.86, 1.0)

            self._draw_box(draw_fn, 0.0, y, 1.12, 0.11, fill_col, border_col, 0.007)
            self._draw_label(draw_fn, 0.0, y, label, 0.040, txt_col)

        if car_textures:
            tex = car_textures[self.car_idx % len(car_textures)]
            preview_scale = self.kart_scale * 0.42
            draw_fn(tex, 0.65, 0.02, preview_scale * (750.0 / 900.0), preview_scale, angle=3.14159265)

        self._draw_label(draw_fn, 0.0, -0.72, "Z/S : NAVIGUER | Q/D : MODIFIER | ENTREE : VALIDER", 0.028, (0.62, 0.70, 0.80, 1.0))

    def cleanup(self):
        self._text_cache.clear()
        self._white_tex = None
