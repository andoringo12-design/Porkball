import pygame
import sys
import re
import config
from .item import item_label, item_weight, item_own_weight, item_integrity_max, item_damage, item_hardness, item_toughness, item_effective_size, get_penetration, total_carry_weight
from .materials import MATERIALS
from .shapes import SHAPES
from .texture_loader import get_texture, get_item_texture, get_placeholder_texture, strip_outline, add_outline, solidify, _extract_palette, quantize_to_palette

if sys.platform == "win32":
    try:
        import ctypes
        sdl2 = ctypes.windll.LoadLibrary("SDL2.dll")
        sdl2.SDL_SetHint(b"SDL_IME_SHOW_UI", b"1")
    except Exception:
        pass

_font = None

class Scrollbar:
    def __init__(self):
        self.scroll_y = 0
        self.dragging = False
        self._track_rect = None
        self._content_h = 0
        self._view_h = 0

    @property
    def max_scroll(self):
        return max(0, self._content_h - self._view_h)

    def begin(self, content_h, view_h):
        self._content_h = content_h
        self._view_h = view_h
        self.scroll_y = max(0, min(self.scroll_y, self.max_scroll))

    def draw_track(self, surface, track_x, track_y, track_w, track_h):
        if self.max_scroll <= 0:
            self._track_rect = None
            return
        self._track_rect = (track_x, track_y, track_w, track_h)
        bar_h = max(24, track_h * track_h // self._content_h)
        bar_y = track_y + (track_h - bar_h) * self.scroll_y // self.max_scroll
        pygame.draw.rect(surface, (60, 60, 70), (track_x, track_y, track_w, track_h), border_radius=3)
        pygame.draw.rect(surface, (140, 140, 160), (track_x, bar_y, track_w, bar_h), border_radius=3)

    def handle_down(self, ix, iy):
        if self._track_rect is None:
            return False
        tx, ty, tw, th = self._track_rect
        if not (tx <= ix <= tx + tw and ty <= iy <= ty + th):
            return False
        if self.max_scroll <= 0:
            return False
        bar_h = max(24, th * th // self._content_h)
        bar_y = ty + (th - bar_h) * self.scroll_y // self.max_scroll
        if bar_y <= iy <= bar_y + bar_h:
            self.dragging = True
        else:
            click_ratio = (iy - ty - bar_h / 2) / (th - bar_h)
            self.scroll_y = max(0, min(int(click_ratio * self.max_scroll), self.max_scroll))
        return True

    def handle_move(self, ix, iy):
        if not self.dragging or self._track_rect is None:
            return False
        tx, ty, tw, th = self._track_rect
        if self.max_scroll <= 0:
            return False
        bar_h = max(24, th * th // self._content_h)
        ratio = (iy - ty - bar_h / 2) / (th - bar_h)
        self.scroll_y = max(0, min(int(ratio * self.max_scroll), self.max_scroll))
        return True

    def handle_up(self):
        was = self.dragging
        self.dragging = False
        return was

    def wheel(self, delta):
        if self.max_scroll <= 0:
            return
        self.scroll_y -= delta * 20
        self.scroll_y = max(0, min(self.scroll_y, self.max_scroll))


_OFFSETS = [
    (0, 0),
    (-3, -3),
    (3, 3),
    (-3, 3),
    (3, -3),
    (0, -4),
    (0, 4),
    (-4, 0),
    (4, 0),
]

_item_hit_zones = []
_backpack_scrollbar = Scrollbar()
_side_scrollbar = Scrollbar()
_inspected_scrollbar = Scrollbar()
_msg_scrollbar = Scrollbar()
_msg_panel_open = False
_msg_panel_rect = None
_backpack_show_hidden = False
_side_panel = "nearby"  # "nearby" | "organ" | "equipment" | "hidden"
_side_menu = None  # { "items": [(label, mode), ...], "rect": (x,y,w,h), "chosen": bool }
_bs_btn_rect = None
_skill_btn_rect = None
_side_menu_rect = None
_nearby_toggle_rect = None
_weight_panel_rect = None
_inspected_panel_rect = None
_context_menu = None
_backpack_collapsed = set()
_MENU_PREVIEW_SIZE = 32
_CONTEXT_MENU_GAP = 2

_confirm_dialog = None

_info_panel_close_rect = None
_skill_slot_rect = None
_skill_panel_rect = None
_skill_close_rect = None
_knowledge_panel_rect = None
_knowledge_scroll_y = 0
_write_scroll_y = 0

# ── Z 堆栈 ──
_z_stack = []  # 按打开顺序排列，越后面越上层
_panel_rects = {}  # {panel_name: (x, y, w, h)}
_z_stack.append("baseui_bar")


def push_panel(name):
    if name in _z_stack:
        _z_stack.remove(name)
    if name == "backpack":
        if "weight_bar" in _z_stack:
            _z_stack.remove("weight_bar")
        _z_stack.append("weight_bar")
    _z_stack.append(name)


def pop_panel(name):
    if name in _z_stack:
        idx = _z_stack.index(name)
        del _z_stack[idx:]
    if name == "backpack" and "weight_bar" in _z_stack:
        _z_stack.remove("weight_bar")


def clear_panels():
    _z_stack.clear()
    _z_stack.append("baseui_bar")


def is_panel_open(name):
    return name in _z_stack


def get_panel_at(ix, iy):
    """从顶层往下找，返回第一个命中的面板名，或 None。"""
    for panel in reversed(_z_stack):
        if panel == "side_menu":
            return panel
        rect = _panel_rects.get(panel)
        if rect is None:
            continue
        px, py, pw, ph = rect
        if px <= ix <= px + pw and py <= iy <= py + ph:
            return panel
    return None


def open_confirm_dialog(message):
    global _confirm_dialog
    _confirm_dialog = {"mode": "message", "message": message}


def open_rename_dialog(item):
    global _confirm_dialog
    _confirm_dialog = {"mode": "input", "prompt": "输入新名称", "value": "", "item": item, "max_length": 16}
    iw = config.INTERNAL_WIDTH
    ih = config.INTERNAL_HEIGHT
    sc = config.SCALE
    pygame.key.start_text_input()
    pygame.key.set_text_input_rect(pygame.Rect(iw // 2 * sc - 100 * sc, ih // 2 * sc, 200 * sc, 30 * sc))


def open_write_dialog(item):
    global _confirm_dialog, _write_scroll_y
    existing = item.get("_written", "")
    _confirm_dialog = {
        "mode": "multiline",
        "prompt": "书写内容",
        "value": existing,
        "item": item,
    }
    _write_scroll_y = 0
    iw = config.INTERNAL_WIDTH
    ih = config.INTERNAL_HEIGHT
    sc = config.SCALE
    pygame.key.start_text_input()
    pygame.key.set_text_input_rect(pygame.Rect(
        16 * sc, 40 * sc,
        (iw - 32) * sc, (ih - 80) * sc
    ))


def open_read_dialog(item):
    global _confirm_dialog, _write_scroll_y
    original = item.get("_written", "")
    _confirm_dialog = {
        "mode": "copying",
        "prompt": "阅读",
        "original": original,
        "value": "",
        "item": item,
    }
    _write_scroll_y = 0
    iw = config.INTERNAL_WIDTH
    ih = config.INTERNAL_HEIGHT
    sc = config.SCALE
    pygame.key.start_text_input()
    pygame.key.set_text_input_rect(pygame.Rect(
        16 * sc, 40 * sc,
        (iw - 32) * sc, (ih - 80) * sc
    ))


def close_confirm_dialog():
    global _confirm_dialog
    _confirm_dialog = None
    pygame.key.stop_text_input()


def is_input_active():
    return _confirm_dialog is not None and _confirm_dialog.get("mode") in ("input", "multiline", "copying")


def _draw_confirm_dialog(surface):
    global _confirm_dialog, _write_scroll_y
    if _confirm_dialog is None:
        return
    font = _get_font()
    iw = config.INTERNAL_WIDTH
    ih = config.INTERNAL_HEIGHT

    dim = pygame.Surface((iw, ih), pygame.SRCALPHA)
    dim.fill((0, 0, 0, 160))
    surface.blit(dim, (0, 0))

    pad = 12
    line_h = font.get_height() + 2
    btn_w = 48
    btn_h = 20
    max_box_w = iw - 16

    mode = _confirm_dialog.get("mode", "message")

    if mode == "input":
        prompt = _confirm_dialog["prompt"]
        value = _confirm_dialog["value"]

        prompt_w = font.render(prompt, False, (0, 0, 0)).get_width()
        box_w = min(max_box_w, max(btn_w * 2 + 12, prompt_w + pad * 2) + pad * 2)
        input_h = line_h + 6
        box_h = pad + line_h + pad + input_h + pad + btn_h + pad

        bx = (iw - box_w) // 2
        by = (ih - box_h) // 2

        pygame.draw.rect(surface, (40, 40, 55), (bx, by, box_w, box_h), border_radius=6)
        pygame.draw.rect(surface, (140, 140, 160), (bx, by, box_w, box_h), 1, border_radius=6)

        ps = font.render(prompt, False, (200, 200, 220))
        surface.blit(ps, (bx + (box_w - ps.get_width()) // 2, by + pad))

        input_rect = pygame.Rect(bx + pad, by + pad + line_h + pad, box_w - pad * 2, input_h)
        pygame.draw.rect(surface, (60, 60, 80), input_rect, border_radius=3)
        pygame.draw.rect(surface, (180, 180, 200), input_rect, 1, border_radius=3)
        display_val = value if value else "（留空还原原名）"
        display_color = (160, 160, 180) if not value else (220, 220, 240)
        vs = font.render(display_val, False, display_color)
        surface.blit(vs, (input_rect.x + 4, input_rect.y + 3))
        _confirm_dialog["input_rect"] = input_rect
        sc = config.SCALE
        pygame.key.set_text_input_rect(pygame.Rect(
            input_rect.x * sc, input_rect.y * sc,
            input_rect.w * sc, input_rect.h * sc
        ))

        btn_y = by + pad + line_h + pad + input_h + pad
        cx = bx + box_w // 2
        confirm_rect = pygame.Rect(cx - btn_w - 4, btn_y, btn_w, btn_h)
        cancel_rect = pygame.Rect(cx + 4, btn_y, btn_w, btn_h)
    elif mode == "multiline":
        prompt = _confirm_dialog["prompt"]
        value = _confirm_dialog["value"]

        box_w = min(iw - 24, 640)
        box_h = min(ih - 24, 540)
        bx = (iw - box_w) // 2
        by = (ih - box_h) // 2

        pygame.draw.rect(surface, (40, 40, 55), (bx, by, box_w, box_h), border_radius=6)
        pygame.draw.rect(surface, (140, 140, 160), (bx, by, box_w, box_h), 1, border_radius=6)

        ps = font.render(prompt, False, (200, 200, 220))
        surface.blit(ps, (bx + pad, by + pad // 2 - 2))

        title_h = line_h + 4
        btn_area_h = btn_h + pad + 4
        input_x = bx + pad + 6
        input_y = by + title_h + 2
        input_w = box_w - pad * 2 - 10
        input_h = box_h - title_h - btn_area_h - 2
        input_rect = pygame.Rect(input_x, input_y, input_w, input_h)
        text_w = input_w - 8
        pygame.draw.rect(surface, (60, 60, 80), input_rect, border_radius=3)
        pygame.draw.rect(surface, (180, 180, 200), input_rect, 1, border_radius=3)

        # 按 \n 分割后逐段自动换行
        raw_lines = value.split("\n") if value else [""]
        lines = []
        for seg in raw_lines:
            wrapped = _wrap_text(font, seg, text_w)
            if wrapped:
                lines.extend(wrapped)
            else:
                lines.append("")

        content_h = len(lines) * line_h
        view_h = input_h
        max_scroll = max(0, content_h - view_h)
        _write_scroll_y = max(0, min(_write_scroll_y, max_scroll))

        old_clip = surface.get_clip()
        clip_rect = pygame.Rect(input_rect.x, input_rect.y, input_rect.w, input_rect.h)
        surface.set_clip(clip_rect)

        for idx, l in enumerate(lines):
            sy = input_rect.y + 4 + idx * line_h - _write_scroll_y
            if sy + line_h < input_rect.y or sy > input_rect.y + input_rect.h:
                continue
            s = font.render(l, False, (220, 220, 240))
            surface.blit(s, (input_rect.x + 4, sy))

        # 闪烁光标
        cursor_visible = (pygame.time.get_ticks() // 500) % 2 == 0
        if cursor_visible:
            last_line_idx = len(lines) - 1
            last_line = lines[last_line_idx]
            cursor_x = input_rect.x + 4 + font.render(last_line, False, (0, 0, 0)).get_width()
            cursor_y = input_rect.y + 4 + last_line_idx * line_h - _write_scroll_y
            if input_rect.y <= cursor_y <= input_rect.y + input_rect.h - 2:
                pygame.draw.line(surface, (220, 220, 240),
                                 (cursor_x, cursor_y),
                                 (cursor_x, cursor_y + line_h - 2), 1)

        surface.set_clip(old_clip)

        if max_scroll > 0:
            bar_w = 6
            bar_x = input_rect.x + input_rect.w - bar_w
            bar_h = max(20, view_h * view_h // content_h)
            bar_y = input_rect.y + (view_h - bar_h) * _write_scroll_y // max_scroll
            pygame.draw.rect(surface, (60, 60, 70), (bar_x, input_rect.y, bar_w, view_h), border_radius=3)
            pygame.draw.rect(surface, (140, 140, 160), (bar_x, bar_y, bar_w, bar_h), border_radius=3)

        sc = config.SCALE
        pygame.key.set_text_input_rect(pygame.Rect(
            input_rect.x * sc, input_rect.y * sc,
            input_rect.w * sc, input_rect.h * sc
        ))

        btn_y = by + box_h - pad - btn_h + 4
        cx = bx + box_w // 2
        confirm_rect = pygame.Rect(cx - btn_w - 4, btn_y, btn_w, btn_h)
        cancel_rect = pygame.Rect(cx + 4, btn_y, btn_w, btn_h)
    elif mode == "copying":
        prompt = _confirm_dialog["prompt"]
        original = _confirm_dialog["original"]
        value = _confirm_dialog["value"]

        box_w = min(iw - 24, 640)
        box_h = min(ih - 24, 540)
        bx = (iw - box_w) // 2
        by = (ih - box_h) // 2

        pygame.draw.rect(surface, (40, 40, 55), (bx, by, box_w, box_h), border_radius=6)
        pygame.draw.rect(surface, (140, 140, 160), (bx, by, box_w, box_h), 1, border_radius=6)

        ps = font.render(prompt, False, (200, 200, 220))
        surface.blit(ps, (bx + pad, by + pad // 2 - 2))

        title_h = line_h + 4
        btn_area_h = btn_h + pad + 4
        input_x = bx + pad + 6
        input_y = by + title_h + 2
        input_w = box_w - pad * 2 - 10
        input_h = box_h - title_h - btn_area_h - 2
        input_rect = pygame.Rect(input_x, input_y, input_w, input_h)
        text_w = input_w - 8
        pygame.draw.rect(surface, (60, 60, 80), input_rect, border_radius=3)
        pygame.draw.rect(surface, (180, 180, 200), input_rect, 1, border_radius=3)

        raw_orig_lines = original.split("\n") if original else [""]
        orig_lines = []
        for seg in raw_orig_lines:
            wrapped = _wrap_text(font, seg, text_w)
            orig_lines.extend(wrapped if wrapped else [""])

        raw_inp_lines = value.split("\n") if value else [""]
        inp_lines = []
        for seg in raw_inp_lines:
            wrapped = _wrap_text(font, seg, text_w)
            inp_lines.extend(wrapped if wrapped else [""])

        disp_lines = max(len(orig_lines), len(inp_lines))
        content_h = disp_lines * line_h
        view_h = input_h
        max_scroll = max(0, content_h - view_h)
        _write_scroll_y = max(0, min(_write_scroll_y, max_scroll))

        flat_original = original

        old_clip = surface.get_clip()
        clip_rect = pygame.Rect(input_rect.x, input_rect.y, input_rect.w, input_rect.h)
        surface.set_clip(clip_rect)

        for idx in range(disp_lines):
            sy = input_rect.y + 4 + idx * line_h - _write_scroll_y
            if sy + line_h < input_rect.y or sy > input_rect.y + input_rect.h:
                continue

            if idx < len(orig_lines):
                orig_s = font.render(orig_lines[idx], False, (180, 180, 200))
                orig_s.set_alpha(80)
                surface.blit(orig_s, (input_rect.x + 4, sy))

            if idx < len(inp_lines):
                line = inp_lines[idx]
                cx = input_rect.x + 4
                flat_offset = sum(len(inp_lines[j]) for j in range(idx))
                for ci, ch in enumerate(line):
                    fi = flat_offset + ci
                    if fi < len(flat_original) and ch == flat_original[fi]:
                        color = (220, 220, 240)
                    else:
                        color = (220, 60, 60)
                    cs = font.render(ch, False, color)
                    surface.blit(cs, (cx, sy))
                    cx += cs.get_width()

        cursor_visible = (pygame.time.get_ticks() // 500) % 2 == 0
        if cursor_visible:
            flat_inp = value.replace("\n", "")
            if len(flat_inp) < len(flat_original.replace("\n", "")):
                last_line_idx = len(inp_lines) - 1 if inp_lines else 0
                last_line = inp_lines[last_line_idx] if inp_lines else ""
                cursor_x = input_rect.x + 4 + font.render(last_line, False, (0, 0, 0)).get_width()
                cursor_y = input_rect.y + 4 + last_line_idx * line_h - _write_scroll_y
                if input_rect.y <= cursor_y <= input_rect.y + input_rect.h - 2:
                    pygame.draw.line(surface, (220, 220, 240),
                                     (cursor_x, cursor_y),
                                     (cursor_x, cursor_y + line_h - 2), 1)

        surface.set_clip(old_clip)

        if max_scroll > 0:
            bar_w = 6
            bar_x = input_rect.x + input_rect.w - bar_w
            bar_h = max(20, view_h * view_h // content_h)
            bar_y = input_rect.y + (view_h - bar_h) * _write_scroll_y // max_scroll
            pygame.draw.rect(surface, (60, 60, 70), (bar_x, input_rect.y, bar_w, view_h), border_radius=3)
            pygame.draw.rect(surface, (140, 140, 160), (bar_x, bar_y, bar_w, bar_h), border_radius=3)

        sc = config.SCALE
        pygame.key.set_text_input_rect(pygame.Rect(
            input_rect.x * sc, input_rect.y * sc,
            input_rect.w * sc, input_rect.h * sc
        ))

        btn_y = by + box_h - pad - btn_h + 4
        cx = bx + box_w // 2
        is_correct = value == original
        if is_correct:
            confirm_rect = pygame.Rect(cx - btn_w - 4, btn_y, btn_w, btn_h)
        else:
            confirm_rect = None
        cancel_rect = pygame.Rect(cx + 4, btn_y, btn_w, btn_h)
    else:
        lines = _confirm_dialog["message"].split("\n")
        wrapped = []
        for l in lines:
            s = font.render(l, False, (0, 0, 0))
            if s.get_width() > max_box_w - pad * 2:
                wrapped.extend(_wrap_text(font, l, max_box_w - pad * 2))
            else:
                wrapped.append(l)
        lines = wrapped
        box_w = min(max_box_w, max(btn_w * 2 + 12, max(font.render(l, False, (0, 0, 0)).get_width() for l in lines)) + pad * 2)
        box_h = len(lines) * line_h + btn_h + pad * 3

        bx = (iw - box_w) // 2
        by = (ih - box_h) // 2

        pygame.draw.rect(surface, (40, 40, 55), (bx, by, box_w, box_h), border_radius=6)
        pygame.draw.rect(surface, (140, 140, 160), (bx, by, box_w, box_h), 1, border_radius=6)

        for i, l in enumerate(lines):
            s = font.render(l, False, (220, 220, 240))
            sx = bx + (box_w - s.get_width()) // 2
            sy = by + pad + i * line_h
            surface.blit(s, (sx, sy))

        btn_y = by + pad + len(lines) * line_h + pad
        cx = bx + box_w // 2
        confirm_rect = pygame.Rect(cx - btn_w - 4, btn_y, btn_w, btn_h)
        cancel_rect = pygame.Rect(cx + 4, btn_y, btn_w, btn_h)

    if confirm_rect is not None:
        pygame.draw.rect(surface, (70, 70, 100), confirm_rect, border_radius=3)
        pygame.draw.rect(surface, (120, 120, 150), confirm_rect, 1, border_radius=3)
        confirm_s = font.render("确认", False, (220, 220, 240))
        surface.blit(confirm_s, (confirm_rect.x + (btn_w - confirm_s.get_width()) // 2, confirm_rect.y + 2))

    pygame.draw.rect(surface, (60, 60, 80), cancel_rect, border_radius=3)
    pygame.draw.rect(surface, (120, 120, 150), cancel_rect, 1, border_radius=3)
    cancel_s = font.render("返回", False, (220, 220, 240))
    surface.blit(cancel_s, (cancel_rect.x + (btn_w - cancel_s.get_width()) // 2, cancel_rect.y + 2))

    if confirm_rect is not None:
        _confirm_dialog["confirm_rect"] = confirm_rect
    else:
        _confirm_dialog.pop("confirm_rect", None)
    _confirm_dialog["cancel_rect"] = cancel_rect


def _menu_size(items):
    font = _get_font()
    line_h = font.get_height() + 1
    pad = 4
    item_w = max(font.render(l, False, (0, 0, 0)).get_width() for l, _ in items) + pad * 2 + 4
    menu_w = item_w + pad * 2
    menu_h = len(items) * line_h + pad * 2
    return menu_w, menu_h, line_h, pad


def _clamp_subpos(mx, my, menu_w, idx, sub_w, sub_h):
    line_h = _get_font().get_height() + 1
    pad = 4
    iw = config.INTERNAL_WIDTH
    ih = config.INTERNAL_HEIGHT

    sx = mx + menu_w + 2
    if sx + sub_w > iw:
        sx = mx - sub_w - 2

    sy = my + idx * line_h
    if sy + sub_h > ih:
        sy = ih - sub_h
    if sy < 0:
        sy = 0

    return sx, sy


def _clamp_menu_pos(px, py, menu_w, menu_h):
    iw = config.INTERNAL_WIDTH
    ih = config.INTERNAL_HEIGHT
    if px + menu_w > iw:
        px = iw - menu_w - 2
    if px < 0:
        px = 0
    if py + menu_h > ih:
        py = ih - menu_h - 2
    if py < 0:
        py = 0
    return px, py


def close_context_menu():
    global _context_menu
    _context_menu = None


def open_context_menu(px, py, items, target_item=None, target_ctx=None):
    global _context_menu
    iw = config.INTERNAL_WIDTH
    ih = config.INTERNAL_HEIGHT
    sw, sh, _, _ = _menu_size(items)

    has_preview = target_item is not None and "shape" in target_item

    preview_rect = None
    preview_h = 0
    if has_preview:
        preview_h = _MENU_PREVIEW_SIZE + 8

    total_h = sh + (preview_h + _CONTEXT_MENU_GAP if has_preview else 0)
    px, py = _clamp_menu_pos(px, py, sw, total_h)

    if has_preview:
        preview_rect = (px, py, sw, preview_h)

    menu_y = py + (preview_h + _CONTEXT_MENU_GAP if has_preview else 0)

    _context_menu = {
        "x": px, "y": py,
        "menu_x": px, "menu_y": menu_y,
        "items": list(items),
        "sub_idx": -1, "sub_x": 0, "sub_y": 0, "sub_items": [],
        "target_item": target_item, "target_ctx": target_ctx,
        "preview_rect": preview_rect,
    }


def _draw_context_menu(surface):
    global _context_menu
    if _context_menu is None:
        return
    font = _get_font()
    line_h = font.get_height() + 1
    pad = 4

    preview_rect = _context_menu.get("preview_rect")
    mx = _context_menu["menu_x"]
    my = _context_menu["menu_y"]
    items = _context_menu["items"]

    if preview_rect:
        px, py, pw, ph = preview_rect
        pygame.draw.rect(surface, (45, 45, 55), (px, py, pw, ph), border_radius=4)
        pygame.draw.rect(surface, (140, 140, 160), (px, py, pw, ph), 1, border_radius=4)

        target = _context_menu["target_item"]
        if target and "shape" in target:
            tx = px + (pw - _MENU_PREVIEW_SIZE) // 2
            ty = py + 4
            texture = get_item_texture(target)
            scaled = pygame.transform.scale(texture, (_MENU_PREVIEW_SIZE, _MENU_PREVIEW_SIZE))
            surface.blit(scaled, (tx, ty))

    item_w = max(font.render(l, False, (0, 0, 0)).get_width() for l, _ in items) + pad * 2 + 4
    menu_w = item_w + pad * 2
    menu_h = len(items) * line_h + pad * 2

    pygame.draw.rect(surface, (45, 45, 55), (mx, my, menu_w, menu_h), border_radius=4)
    pygame.draw.rect(surface, (140, 140, 160), (mx, my, menu_w, menu_h), 1, border_radius=4)

    for i, (label, _) in enumerate(items):
        sy = my + pad + i * line_h
        is_sub = isinstance(items[i][1], list)
        text = font.render(label + (" ▸" if is_sub else ""), False, (220, 220, 240))
        surface.blit(text, (mx + pad, sy))

    if _context_menu["sub_idx"] >= 0:
        sub_items = _context_menu["sub_items"]
        sx = _context_menu["sub_x"]
        sy = _context_menu["sub_y"]
        sw = max(font.render(l, False, (0, 0, 0)).get_width() for l, _ in sub_items) + pad * 2 + 4
        sw += pad * 2
        sh = len(sub_items) * line_h + pad * 2
        pygame.draw.rect(surface, (50, 50, 65), (sx, sy, sw, sh), border_radius=4)
        pygame.draw.rect(surface, (160, 160, 190), (sx, sy, sw, sh), 1, border_radius=4)
        for i, (label, _) in enumerate(sub_items):
            ssy = sy + pad + i * line_h
            stext = font.render(label, False, (220, 220, 240))
            surface.blit(stext, (sx + pad, ssy))


def _get_font():
    global _font
    if _font is None:
        _font = pygame.font.Font(config.FONT_PATH, config.FONT_SIZE)
    return _font


def get_item_at(ix, iy):
    for x, y, w, h, item, ctx in _item_hit_zones:
        if item is None:
            continue
        if x <= ix <= x + w and y <= iy <= y + h:
            return item, ctx
    return None, None


def route_press(ix, iy):
    """MOUSEBUTTONDOWN 时调用。返回 True 表示按下事件被 UI 模态框消耗（不穿透到地图）。"""
    if _side_menu is not None:
        return True
    if _msg_panel_open and _msg_panel_rect:
        mx, my, mw, mh = _msg_panel_rect
        if mx <= ix <= mx + mw and my <= iy <= my + mh:
            if _msg_scrollbar.handle_down(ix, iy):
                return True
    if _backpack_scrollbar.handle_down(ix, iy):
        return True
    if _side_scrollbar.handle_down(ix, iy):
        return True
    if _inspected_scrollbar.handle_down(ix, iy):
        return True
    if _confirm_dialog is not None:
        return True
    if _context_menu is not None:
        return True
    return False


def handle_motion(ix, iy):
    if _msg_scrollbar.handle_move(ix, iy):
        return True
    if _backpack_scrollbar.handle_move(ix, iy):
        return True
    if _side_scrollbar.handle_move(ix, iy):
        return True
    if _inspected_scrollbar.handle_move(ix, iy):
        return True
    return False


def handle_release():
    r1 = _backpack_scrollbar.handle_up()
    r2 = _side_scrollbar.handle_up()
    r3 = _inspected_scrollbar.handle_up()
    r4 = _msg_scrollbar.handle_up()
    return r1 or r2 or r3 or r4


_SIDE_MENU_ITEMS = [
    ("附近物品", "nearby"),
    ("器官面板", "organ"),
    ("装备面板", "equipment"),
    ("隐藏侧栏", "hidden"),
]


def _open_side_menu():
    global _side_menu
    font = _get_font()
    pad = 4
    line_h = font.get_height() + 1

    if not _nearby_toggle_rect:
        return
    bx, by, bw, bh = _nearby_toggle_rect
    menu_x = bx
    menu_y = by - len(_SIDE_MENU_ITEMS) * line_h - pad * 2 - 4

    item_w = max(font.render(l, False, (0, 0, 0)).get_width() for l, _ in _SIDE_MENU_ITEMS) + pad * 2 + 4
    menu_w = item_w + pad * 2
    menu_h = len(_SIDE_MENU_ITEMS) * line_h + pad * 2

    items = []
    for i, (label, mode) in enumerate(_SIDE_MENU_ITEMS):
        sy = menu_y + pad + i * line_h
        items.append({
            "rect": (menu_x + pad, sy, menu_w - pad * 2, line_h),
            "label": label,
            "mode": mode,
        })

    _side_menu = {
        "menu_x": menu_x,
        "menu_y": menu_y,
        "menu_w": menu_w,
        "menu_h": menu_h,
        "items": items,
    }

    _panel_rects["side_menu"] = (menu_x, menu_y, menu_w, menu_h)
    if "side_menu" in _z_stack:
        _z_stack.remove("side_menu")
    _z_stack.append("side_menu")


def _draw_side_menu(surface):
    if _side_menu is None:
        return
    font = _get_font()
    pad = 4
    mx = _side_menu["menu_x"]
    my = _side_menu["menu_y"]
    mw = _side_menu["menu_w"]
    mh = _side_menu["menu_h"]

    pygame.draw.rect(surface, (45, 45, 55), (mx, my, mw, mh), border_radius=4)
    pygame.draw.rect(surface, (140, 140, 160), (mx, my, mw, mh), 1, border_radius=4)

    for item in _side_menu["items"]:
        rx, ry, rw, rh = item["rect"]
        is_active = _side_panel == item["mode"]
        color = (200, 220, 255) if is_active else (220, 220, 240)
        label = font.render(item["label"], False, color)
        surface.blit(label, (rx, ry + (rh - label.get_height()) // 2))


def route_click(ix, iy):
    """Z-stack 路由。返回 (consumed, action)。"""
    global _side_panel, _side_menu, _msg_panel_open, _msg_panel_rect
    if _context_menu is not None:
        result = _handle_context_click(ix, iy)
        if result is not None:
            return (True, result)
        return (True, None)

    if _confirm_dialog is not None:
        confirm = _confirm_dialog.get("confirm_rect")
        cancel = _confirm_dialog.get("cancel_rect")
        if confirm and confirm.collidepoint(ix, iy):
            d = _confirm_dialog
            close_confirm_dialog()
            if d.get("mode") == "input":
                return (True, ("rename_done", d["item"], d["value"]))
            if d.get("mode") == "multiline":
                return (True, ("write_done", d["item"], d["value"]))
            if d.get("mode") == "copying":
                return (True, ("read_done", d["item"]))
            return (True, "confirm")
        if cancel and cancel.collidepoint(ix, iy):
            close_confirm_dialog()
            return (True, "cancel")
        return (True, None)

    for panel in reversed(_z_stack):
        # B/S buttons: 只有 baseui_bar 时响应
        if panel == "baseui_bar" and len(_z_stack) <= 1:
            if _bs_btn_rect:
                bx, by, bw, bh = _bs_btn_rect
                if bx <= ix <= bx + bw and by <= iy <= by + bh:
                    return (True, ("toggle_backpack",))
            if _skill_btn_rect:
                sx, sy, sw, sh = _skill_btn_rect
                if sx <= ix <= sx + sw and sy <= iy <= sy + sh:
                    return (True, ("toggle_skill",))
        # side_menu 顶层弹出菜单：不检查 rect，永远自己消耗点击
        if panel == "side_menu":
            if _side_menu:
                for item in _side_menu["items"]:
                    rx, ry, rw, rh = item["rect"]
                    if rx <= ix <= rx + rw and ry <= iy <= ry + rh:
                        _side_panel = item["mode"]
                        break
            _side_menu = None
            if "side_menu" in _z_stack:
                _z_stack.remove("side_menu")
            return (True, None)

        rect = _panel_rects.get(panel)
        if rect is None:
            continue
        px, py, pw, ph = rect
        if not (px <= ix <= px + pw and py <= iy <= py + ph):
            continue

        # weight_bar 总是由自己处理，不参与 close_top 逻辑
        if panel == "weight_bar":
            if _nearby_toggle_rect:
                bx, by, bw, bh = _nearby_toggle_rect
                if bx <= ix <= bx + bw and by <= iy <= by + bh:
                    _open_side_menu()
            return (True, None)

        # baseui_bar 总是由自己处理，不参与 close_top 逻辑
        if panel == "baseui_bar":
            iw = config.INTERNAL_WIDTH
            ih = config.INTERNAL_HEIGHT
            bar_h = 20
            bar_y = ih - bar_h - 4
            btn_size = 20
            btn_x = 6
            btn_y = bar_y + (bar_h - btn_size) // 2

            # M button
            if btn_x <= ix <= btn_x + btn_size and btn_y <= iy <= btn_y + btn_size:
                return (True, None)

            # Click bar text area → toggle msg panel
            _msg_panel_open = not _msg_panel_open
            if not _msg_panel_open:
                _msg_scrollbar.scroll_y = 0
            return (True, None)

        # 命中的不是最上层面板 → 关掉上层的面板（不处理本次点击）
        if panel != _z_stack[-1]:
            return (True, ("close_top", _z_stack[-1]))

        if panel == "backpack":
            for x, y, w, h, item, ctx in _item_hit_zones:
                if ctx == "toggle" and x <= ix <= x + w and y <= iy <= y + h:
                    return (True, _handle_backpack_click(ix, iy))
            result = _handle_backpack_click(ix, iy)
            return (True, result)

        elif panel == "skill":
            if _skill_close_rect is not None:
                cx, cy, cw, ch = _skill_close_rect
                if cx <= ix <= cx + cw and cy <= iy <= cy + ch:
                    return (True, ("close_top", "skill"))
            if _skill_slot_rect is not None:
                sx, sy, sw, sh = _skill_slot_rect
                if sx <= ix <= sx + sw and sy <= iy <= sy + sh:
                    return (True, "open_knowledge")
            return (True, None)

        elif panel == "knowledge":
            item, ctx = get_item_at(ix, iy)
            if ctx == "info_panel" and item:
                return (True, ("knowledge_item", item, ix, iy))
            return (True, None)

        elif panel == "inspect":
            if _info_panel_close_rect is not None:
                cx, cy, cw, ch = _info_panel_close_rect
                if cx <= ix <= cx + cw and cy <= iy <= cy + ch:
                    return (True, "close_inspection")
            item, ctx = get_item_at(ix, iy)
            if ctx == "info_panel" and item:
                return (True, ("inspect_item", item))
            return (True, None)

    if _z_stack:
        top = _z_stack[-1]
        if top != "baseui_bar":
            return (True, ("close_top", top))
        return (False, None)

    return (False, None)


_route_trace = False


def _handle_context_click(ix, iy):
    font = _get_font()
    line_h = font.get_height() + 1
    pad = 4

    preview = _context_menu.get("preview_rect")
    if preview:
        px, py, pw, ph = preview
        if px <= ix <= px + pw and py <= iy <= py + ph:
            close_context_menu()
            return "__close__"

    mx, my = _context_menu["menu_x"], _context_menu["menu_y"]
    items = _context_menu["items"]
    mw, mh, _, _ = _menu_size(items)

    if _context_menu["sub_idx"] >= 0:
        sx, sy = _context_menu["sub_x"], _context_menu["sub_y"]
        sub_items = _context_menu["sub_items"]
        sw, sh, _, _ = _menu_size(sub_items)
        in_sub = sx <= ix <= sx + sw and sy <= iy <= sy + sh
        if in_sub:
            idx = (iy - sy - pad) // line_h
            if 0 <= idx < len(sub_items):
                cmd = sub_items[idx][1]
                item = _context_menu["target_item"]
                ctx = _context_menu["target_ctx"]
                close_context_menu()
                return (cmd, item, ctx)
        in_main = mx <= ix <= mx + mw and my <= iy <= my + mh
        if in_main:
            idx = (iy - my - pad) // line_h
            if 0 <= idx < len(items) and isinstance(items[idx][1], list):
                sub_w, sub_h, _, _ = _menu_size(items[idx][1])
                _context_menu["sub_idx"] = idx
                _context_menu["sub_items"] = items[idx][1]
                _context_menu["sub_x"], _context_menu["sub_y"] = _clamp_subpos(mx, my, mw, idx, sub_w, sub_h)
                return None
        close_context_menu()
        return "__close__"

    in_menu = mx <= ix <= mx + mw and my <= iy <= my + mh
    if in_menu:
        idx = (iy - my - pad) // line_h
        if 0 <= idx < len(items):
            val = items[idx][1]
            if isinstance(val, list):
                sub_w, sub_h, _, _ = _menu_size(val)
                _context_menu["sub_idx"] = idx
                _context_menu["sub_items"] = val
                _context_menu["sub_x"], _context_menu["sub_y"] = _clamp_subpos(mx, my, mw, idx, sub_w, sub_h)
                return None
            item = _context_menu["target_item"]
            ctx = _context_menu["target_ctx"]
            close_context_menu()
            return (val, item, ctx)

    close_context_menu()
    return "__close__"


def _handle_backpack_click(ix, iy):
    global _backpack_show_hidden
    item, ctx = get_item_at(ix, iy)
    if ctx == "toggle":
        _backpack_show_hidden = not _backpack_show_hidden
        return None
    if ctx == "header" and isinstance(item, str):
        if item in _backpack_collapsed:
            _backpack_collapsed.discard(item)
        else:
            _backpack_collapsed.add(item)
        return None
    if ctx == "limb_header":
        return ("limb_slot_menu", item, ix, iy)
    if ctx == "slot_header":
        return ("limb_slot_menu", item, ix, iy)
    if item:
        if ctx == "info_panel":
            return ("inspect_item", item)
        else:
            return ("backpack_item", item, ctx, ix, iy)
    return None


def _draw_inspected_entity_panel(surface, inspected_entity):
    entity_lines = [
        f"名称: {inspected_entity.name}",
        f"体型: B{inspected_entity.body_size}",
        "",
        f"生命值: {inspected_entity.hp:.1f}/{inspected_entity.max_hp}",
        f"伤势: {inspected_entity.wounds}/{inspected_entity.max_wounds}",
        f"状态: {'已死亡' if inspected_entity.dead else '存活'}",
        "",
        f"护甲值: {inspected_entity.armor_hp:.0f}",
        f"护甲防御力: {inspected_entity.armor_defense}",
        f"派系: {inspected_entity.faction}",
        "",
        f"思维: {inspected_entity.mind}",
        f"体质: {inspected_entity.physique}",
        f"力量: {inspected_entity.strength}",
        "",
        f"速度: {f'{inspected_entity.energy:.0f}/{inspected_entity.speed}' if inspected_entity.energy > 0 else str(inspected_entity.speed)}",
    ]
    if inspected_entity.nutrition_max > 0:
        entity_lines.append(f"营养: {inspected_entity.nutrition:.0f}/{inspected_entity.nutrition_max}")
    if inspected_entity.inventory:
        entity_lines.append("")
        entity_lines.append("背包:")
        for item in inspected_entity.inventory:
            entity_lines.append((item_label(item), item))
    anatomy = getattr(inspected_entity, "anatomy", [])
    if anatomy:
        entity_lines.append("")
        entity_lines.append("解剖结构:")
        for idx, part in enumerate(anatomy):
            entity_lines.append((item_label(part), part))
            pshape = SHAPES.get(part["shape"])
            if pshape:
                pslots = pshape.get("slots", {})
                for sn, sd in pslots.items():
                    slot_label = sd.get("group", sn)
                    max_it = sd.get("max_items")
                    sub = part.get(sn)
                    if max_it == 1:
                        if sub is not None:
                            entity_lines.append((f"  {slot_label}: {item_label(sub)}", sub))
                        else:
                            entity_lines.append(f"  {slot_label}: (空)")
                    else:
                        if sub:
                            for s in sub:
                                entity_lines.append((f"  {slot_label}: {item_label(s)}", s))
                        else:
                            entity_lines.append(f"  {slot_label}: (空)")
    _draw_info_panel(surface, entity_lines, texture=get_placeholder_texture())


def _draw_inspected_item_panel(surface, inspected_item):
    mat = MATERIALS[inspected_item["material"]]
    shape = SHAPES[inspected_item["shape"]]

    texture = get_item_texture(inspected_item)

    eff_size = item_effective_size(inspected_item)
    cur_int = inspected_item.get("integrity", 0)
    max_int = item_integrity_max(inspected_item)
    item_lines = [
        "",
        f"材质: {inspected_item['material']}",
        f"形状: {inspected_item['shape']}",
        f"有效尺寸: {eff_size:.3g}",
        f"名称: {item_label(inspected_item)}",
    ]
    orig_name = inspected_item.get("_original_name")
    if orig_name:
        item_lines.append(f"原名: {orig_name}")
    item_lines += [
        f"最终硬度: {item_hardness(inspected_item):.2f}",
        f"最终韧性: {item_toughness(inspected_item):.2f}",
        f"最终重量: {item_weight(inspected_item):.3f}",
        "",
        f"完整度: {'无法破坏' if inspected_item['shape'] == '碎屑' else f'{cur_int:.2f}/{max_int:.0f}'}",
    ]
    base = inspected_item.get("_base_size")
    if base and base > 0 and shape.get("damaged_shape"):
        cur = inspected_item["size"]
        item_lines.append(f"尺寸完整度: {cur:.3g}/{base:.3g}")
    item_lines += [
        f"攻击力: {item_damage(inspected_item):.2f}",
        f"穿甲基数: {shape.get('penetration_base', 0):.2f}",
        f"剩余穿甲值: {get_penetration(inspected_item):.2f} / {shape.get('penetration_base', 0):.2f}",
        "",
        "标签:",
    ]
    for tag, sub in mat["tags"].items():
        if sub:
            vals = []
            for k, v in sub.items():
                if isinstance(v, list):
                    vals.extend(str(x) for x in v)
                else:
                    vals.append(str(v))
            item_lines.append(f"  {tag}<{', '.join(vals)}>")
        else:
            item_lines.append(f"  {tag}")
    for tag, sub in shape.get("tags", {}).items():
        if not isinstance(sub, dict):
            item_lines.append(f"  {tag}: {sub}")
            continue
        vals = []
        needs_scale = tag in ("吞咽", "消化")
        scale = 1.0
        if needs_scale:
            base = inspected_item.get("_base_size")
            if base and base > 0:
                scale = inspected_item["size"] / base
        for k, v in sub.items():
            if isinstance(v, list):
                scaled = []
                for x in v:
                    try:
                        scaled.append(f"{float(x) * scale:.3g}")
                    except (ValueError, TypeError):
                        scaled.append(str(x))
                vals.append(f"{k}{','.join(scaled)}")
            else:
                try:
                    vals.append(f"{k}{float(v) * scale:.3g}")
                except (ValueError, TypeError):
                    vals.append(f"{k}{v}")
        slots = shape.get("slots", {})
        for sn, sd in slots.items():
            if tag == "操作" and sn == "持物":
                vals.append("握持")
            elif sn == tag:
                ratio_tags = sd.get("tags", {}).get("比例")
                if ratio_tags is not None:
                    limit = float(ratio_tags[0])
                    base = inspected_item.get("_base_size")
                    if base and base > 0:
                        limit = limit * (inspected_item["size"] / base)
                    vals.append(f"尺寸上限{limit:.3g}")
                if sd.get("weight_mult") is not None:
                    vals.append(f"重量倍率{sd['weight_mult']}")
                tag_match = sd.get("tag_match")
                if tag_match:
                    vals.append(f"标签{','.join(tag_match)}")
        if vals:
            item_lines.append(f"  {tag}<{', '.join(vals)}>")
        else:
            item_lines.append(f"  {tag}")
    dyn_tags = inspected_item.get("_tags")
    if dyn_tags:
        item_lines.append("")
        item_lines.append("额外标签:")
        for t, sub in sorted(dyn_tags.items()):
            if sub:
                vals = []
                for k, v in sub.items():
                    if isinstance(v, list):
                        vals.extend(str(x) for x in v)
                    else:
                        vals.append(str(v))
                item_lines.append(f"  {t}<{', '.join(vals)}>")
            else:
                item_lines.append(f"  {t}")
    slots = shape.get("slots", {})
    if slots:
        item_lines.append("")
        item_lines.append("槽位:")
        for sn, sd in slots.items():
            slot_label = sd.get("group", sn)
            max_it = sd.get("max_items")
            sub = inspected_item.get(sn)
            if max_it == 1:
                if sub is not None:
                    item_lines.append((f"  {slot_label}: {item_label(sub)}", sub))
                else:
                    item_lines.append(f"  {slot_label}: (空)")
            else:
                if sub:
                    item_lines.append(f"  {slot_label}:")
                    for s in sub:
                        item_lines.append((f"    {item_label(s)}", s))
                else:
                    item_lines.append(f"  {slot_label}: (空)")
    item_lines.append("")
    item_lines.append(f"原始硬度: {mat['hardness']}")
    item_lines.append(f"原始韧性: {mat['toughness']}")
    item_lines.append(f"物品重量: {item_own_weight(inspected_item):.3f}")
    _draw_info_panel(surface, item_lines, texture=texture)


def draw(surface, world, animator=None, player_path=None, knowledge_items=None, skill_item=None, inspected_entity=None, inspected_item=None, nearby_piles=None):
    global _item_hit_zones, _inspected_panel_rect, _info_panel_close_rect, _skill_close_rect, _weight_panel_rect, _nearby_toggle_rect
    _item_hit_zones = []
    _inspected_panel_rect = None
    _info_panel_close_rect = None
    _skill_close_rect = None
    _weight_panel_rect = None
    _nearby_toggle_rect = None
    _panel_rects.clear()

    ts = config.TILE_SIZE
    iw = config.INTERNAL_WIDTH
    ih = config.INTERNAL_HEIGHT

    if animator and not animator.is_done() and world.player in animator.paths:
        vpx, vpy = animator.get_visual_pos(world.player)
    else:
        vpx = world.player.x * ts
        vpy = world.player.y * ts

    ox, oy = world.camera_offset(vpx, vpy)

    surface.fill(config.COLOR_BG)

    tile_x0 = int(ox // ts)
    tile_y0 = int(oy // ts)
    tile_x1 = tile_x0 + config.VIEWPORT_TILES_W + 1
    tile_y1 = tile_y0 + config.VIEWPORT_TILES_H + 1

    for tx in range(tile_x0, tile_x1):
        sx = tx * ts - ox
        pygame.draw.line(surface, (48, 48, 52), (sx, 0), (sx, ih))
    for ty in range(tile_y0, tile_y1):
        sy = ty * ts - oy
        pygame.draw.line(surface, (48, 48, 52), (0, sy), (iw, sy))

    for ty in range(config.MAP_HEIGHT):
        for tx in range(config.MAP_WIDTH):
            tile = world.map_data[ty][tx]
            if tile == config.TILE_FLOOR:
                continue
            sx = tx * ts - ox
            sy = ty * ts - oy
            if sx + ts < 0 or sx >= iw or sy + ts < 0 or sy >= ih:
                continue
            if tile == config.TILE_WALL:
                pygame.draw.rect(surface, config.COLOR_WALL, (sx, sy, ts, ts))
            elif tile == config.TILE_ITEM_PILE:
                items = world.dropped_items.get((tx, ty))
                if items:
                    show = items[:3]
                    n = len(show)
                    if n == 1:
                        offsets = [(0, 0)]
                    elif n == 2:
                        offsets = [(0, 2), (2, -2)]
                    else:
                        offsets = [(0, 2), (2, -2), (-2, -2)]
                    for i, it in enumerate(show):
                        tex = get_item_texture(it)
                        es = item_effective_size(it)
                        if es >= 2.0:
                            display_ts = ts
                        elif es >= 1.0:
                            display_ts = 18
                        elif es >= 0.5:
                            display_ts = 12
                        else:
                            display_ts = 8
                        if display_ts < ts:
                            palette = _extract_palette(tex)
                            tex = strip_outline(tex)
                            tex = pygame.transform.smoothscale(tex, (display_ts, display_ts))
                            tex = solidify(tex)
                            if palette:
                                tex = quantize_to_palette(tex, palette)
                            tex = add_outline(tex)
                        else:
                            tex = pygame.transform.scale(tex, (ts, ts))
                        dx, dy = offsets[i]
                        cx = sx + (ts - display_ts) // 2
                        cy = sy + (ts - display_ts) // 2
                        surface.blit(tex, (cx + dx, cy + dy))
                else:
                    pygame.draw.rect(surface, (60, 60, 40), (sx, sy, ts, ts))
            else:
                color = config.TILE_COLOR.get(tile, config.COLOR_WALL)
                pygame.draw.rect(surface, color, (sx, sy, ts, ts))

    font = _get_font()

    if player_path:
        if animator and not animator.is_done() and world.player in animator.paths:
            vx, vy = animator.get_visual_pos(world.player)
            ppos_pixel = (vx, vy)
        else:
            ppos_pixel = None
        _draw_path_line(surface, player_path, ox, oy, ts, player_pixel=ppos_pixel)

    _draw_giant_cells(surface, world, animator, ox, oy, ts, iw, ih)

    groups = _collect_entity_groups(world, animator, ts, ox, oy)

    for group in groups:
        for idx, (e, sx, sy) in enumerate(group):
            if e.body_size > config.SLOT_CAPACITY:
                continue
            if sx + ts < 0 or sx >= iw or sy + ts < 0 or sy >= ih:
                continue
            dx, dy = _OFFSETS[idx % len(_OFFSETS)]
            cx = sx + ts // 2 + dx
            cy = sy + ts // 2 + dy
            pygame.draw.circle(surface, e.color, (cx, cy), ts // 2 - 2)

            label = f"{int(e.energy)} B{e.body_size}"
            text = font.render(label, False, (255, 255, 255))
            tw = text.get_width()
            surface.blit(text, (cx - tw // 2, sy - 7 + dy))

            for f in e.damage_floats:
                age = f["age"]
                LIFETIME = 80
                if age >= LIFETIME:
                    continue
                if age < LIFETIME // 2:
                    alpha = 255
                else:
                    alpha = int(255 * (LIFETIME - age) / (LIFETIME // 2))
                drift_speed = 0.5
                drift_x = f["dx"] * age * drift_speed
                drift_y = f["dy"] * age * drift_speed
                stack_off = f["offset_top"] * 6
                base_y = sy - 12 + drift_y - stack_off
                base_x = cx + drift_x

                armor_str = f"{round(f['armor'], 2):g}" if f["armor"] > 0 else None
                hp_str = f"{round(f['hp'], 2):g}" if f["hp"] > 0 else None

                if armor_str and hp_str:
                    armor_surf = font.render(armor_str, False, (255, 255, 255))
                    hp_surf = font.render(hp_str, False, (255, 60, 60))
                    sep_surf = font.render("/", False, (120, 120, 120))
                    pad = 3
                    total_w = armor_surf.get_width() + pad + sep_surf.get_width() + pad + hp_surf.get_width()
                    x0 = base_x - total_w // 2
                    shadow_a = font.render(armor_str, False, (0, 0, 0))
                    shadow_h = font.render(hp_str, False, (0, 0, 0))
                    shadow_a.set_alpha(alpha)
                    shadow_h.set_alpha(alpha)
                    sep_surf.set_alpha(alpha)
                    armor_surf.set_alpha(alpha)
                    hp_surf.set_alpha(alpha)
                    surface.blit(shadow_a, (x0 + 1, base_y + 1))
                    surface.blit(armor_surf, (x0, base_y))
                    sx = x0 + armor_surf.get_width() + pad
                    surface.blit(sep_surf, (sx, base_y))
                    hx = sx + sep_surf.get_width() + pad
                    surface.blit(shadow_h, (hx + 1, base_y + 1))
                    surface.blit(hp_surf, (hx, base_y))
                elif armor_str:
                    txt = font.render(armor_str, False, (255, 255, 255))
                    txt.set_alpha(alpha)
                    shadow = font.render(armor_str, False, (0, 0, 0))
                    shadow.set_alpha(alpha)
                    tx = base_x - txt.get_width() // 2
                    surface.blit(shadow, (tx + 1, base_y + 1))
                    surface.blit(txt, (tx, base_y))
                elif hp_str:
                    txt = font.render(hp_str, False, (255, 60, 60))
                    txt.set_alpha(alpha)
                    shadow = font.render(hp_str, False, (0, 0, 0))
                    shadow.set_alpha(alpha)
                    tx = base_x - txt.get_width() // 2
                    surface.blit(shadow, (tx + 1, base_y + 1))
                    surface.blit(txt, (tx, base_y))

    _draw_bs_buttons(surface)

    for panel in _z_stack:
        if panel == "backpack":
            _draw_backpack_ui(surface, world)
            if _side_panel == "nearby":
                if nearby_piles:
                    rows = _build_nearby_rows(nearby_piles)
                    _draw_side_panel(surface, world, "附近", rows)
            elif _side_panel == "organ":
                rows = _build_organ_rows(world)
                _draw_side_panel(surface, world, "器官", rows)
            elif _side_panel == "equipment":
                rows = _build_equipment_rows(world)
                _draw_side_panel(surface, world, "装备", rows)
            _draw_toggle_pane(surface)
            _draw_weight_panel(surface, world)
        elif panel == "skill":
            _draw_skill_panel(surface, skill_item)
        elif panel == "knowledge":
            _draw_knowledge_panel(surface, knowledge_items or [])
        elif panel == "inspect":
            if inspected_entity:
                _draw_inspected_entity_panel(surface, inspected_entity)
            if inspected_item:
                _draw_inspected_item_panel(surface, inspected_item)
        elif panel == "baseui_bar":
            _draw_baseui_bar(surface, world)

    if _context_menu is not None:
        _draw_context_menu(surface)

    if _side_menu is not None:
        _draw_side_menu(surface)

    if _confirm_dialog is not None:
        _draw_confirm_dialog(surface)


def _wrap_text(font, text, max_width):
    lines = []
    current = ""
    for ch in text:
        test = current + ch
        if font.render(test, False, (0, 0, 0)).get_width() <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = ch
    if current:
        lines.append(current)
    return lines


def _draw_path_line(surface, path, ox, oy, ts, player_pixel=None):
    if len(path) < 2:
        return
    points = []
    if player_pixel:
        px = player_pixel[0] - ox + ts // 2
        py = player_pixel[1] - oy + ts // 2
        points.append((px, py))
    for gx, gy in path:
        px = gx * ts - ox + ts // 2
        py = gy * ts - oy + ts // 2
        points.append((px, py))
    for i in range(len(points) - 1):
        pygame.draw.line(surface, (220, 220, 240), points[i], points[i + 1], 2)
    goal = points[-1]
    pygame.draw.circle(surface, (220, 220, 240), goal, 4, 1)


def _draw_info_panel(surface, raw_lines, texture=None):
    global _inspected_panel_rect
    global _info_panel_close_rect
    font = _get_font()
    ts = config.TILE_SIZE
    line_h = font.get_height() + 1

    panel_w = 160
    max_text_w = panel_w - 16

    preview_size = 48
    top_h = preview_size + 12 if texture else 0

    wrapped = []
    for entry in raw_lines:
        if isinstance(entry, str):
            if not entry:
                wrapped.append(("", None))
            else:
                sublines = _wrap_text(font, entry, max_text_w)
                for wl in sublines:
                    wrapped.append((wl, None))
        else:
            text, item = entry
            wrapped.append((text, item))

    content_h = len(wrapped) * line_h
    panel_h = config.INTERNAL_HEIGHT - 8
    view_h = panel_h - 16 - top_h

    px = ts
    py = 4
    if px + panel_w > config.INTERNAL_WIDTH - 4:
        px = config.INTERNAL_WIDTH - panel_w - 4

    _inspected_panel_rect = (px, py, panel_w, panel_h)

    _inspected_scrollbar.begin(content_h, view_h)

    pygame.draw.rect(surface, (30, 30, 40), (px, py, panel_w, panel_h), border_radius=6)
    pygame.draw.rect(surface, (80, 80, 100), (px, py, panel_w, panel_h), 1, border_radius=6)

    close_btn_size = 20
    close_x = px + panel_w - close_btn_size - 4
    close_y = py + 4
    _info_panel_close_rect = (close_x, close_y, close_btn_size, close_btn_size)
    pygame.draw.rect(surface, (80, 80, 90), (close_x, close_y, close_btn_size, close_btn_size), border_radius=4)
    pygame.draw.rect(surface, (160, 160, 180), (close_x, close_y, close_btn_size, close_btn_size), 1, border_radius=4)
    close_surf = font.render("×", False, (220, 220, 240))
    cx = close_x + (close_btn_size - close_surf.get_width()) // 2
    cy = close_y + (close_btn_size - close_surf.get_height()) // 2
    surface.blit(close_surf, (cx, cy))

    if texture:
        tx = px + (panel_w - preview_size) // 2
        ty = py + 6
        scaled = pygame.transform.scale(texture, (preview_size, preview_size))
        surface.blit(scaled, (tx, ty))

    old_clip = surface.get_clip()
    clip_rect = pygame.Rect(px + 8, py + 8 + top_h, max_text_w, view_h)
    surface.set_clip(clip_rect)

    for idx, (text, item) in enumerate(wrapped):
        sy = py + 8 + top_h + idx * line_h - _inspected_scrollbar.scroll_y
        s = font.render(text, False, (220, 220, 240))
        surface.blit(s, (px + 8, sy))
        if item is not None:
            _item_hit_zones.append((px + 8, sy, s.get_width(), line_h, item, "info_panel"))

    surface.set_clip(old_clip)

    bar_w = 6
    bar_x = px + panel_w - bar_w - 2
    track_y = py + 8 + top_h
    _inspected_scrollbar.draw_track(surface, bar_x, track_y, bar_w, view_h)
    _panel_rects["inspect"] = (px, py, panel_w, panel_h)


def _draw_skill_panel(surface, skill_item=None):
    global _inspected_panel_rect
    global _skill_slot_rect, _skill_panel_rect, _skill_close_rect
    iw = config.INTERNAL_WIDTH
    ih = config.INTERNAL_HEIGHT

    panel_w = min(300, iw - 16)
    panel_x = (iw - panel_w) // 2
    panel_y = 4
    panel_h = ih - 8

    _inspected_panel_rect = (panel_x, panel_y, panel_w, panel_h)
    _skill_panel_rect = (panel_x, panel_y, panel_w, panel_h)
    _panel_rects["skill"] = (panel_x, panel_y, panel_w, panel_h)

    pygame.draw.rect(surface, (30, 30, 40), (panel_x, panel_y, panel_w, panel_h), border_radius=6)
    pygame.draw.rect(surface, (80, 80, 100), (panel_x, panel_y, panel_w, panel_h), 1, border_radius=6)

    close_btn_size = 20
    close_x = panel_x + panel_w - close_btn_size - 4
    close_y = panel_y + 4
    _skill_close_rect = (close_x, close_y, close_btn_size, close_btn_size)
    pygame.draw.rect(surface, (80, 80, 90), (close_x, close_y, close_btn_size, close_btn_size), border_radius=4)
    pygame.draw.rect(surface, (160, 160, 180), (close_x, close_y, close_btn_size, close_btn_size), 1, border_radius=4)
    font = _get_font()
    close_surf = font.render("×", False, (220, 220, 240))
    cx = close_x + (close_btn_size - close_surf.get_width()) // 2
    cy = close_y + (close_btn_size - close_surf.get_height()) // 2
    surface.blit(close_surf, (cx, cy))

    slot_size = 32
    slot_x = panel_x + 8
    slot_y = panel_y + 8
    global _skill_slot_rect
    _skill_slot_rect = (slot_x, slot_y, slot_size, slot_size)
    pygame.draw.rect(surface, (45, 45, 55), (slot_x, slot_y, slot_size, slot_size), border_radius=4)
    pygame.draw.rect(surface, (120, 120, 150), (slot_x, slot_y, slot_size, slot_size), 1, border_radius=4)

    if skill_item is not None:
        tex = get_item_texture(skill_item)
        scaled = pygame.transform.scale(tex, (slot_size, slot_size))
        surface.blit(scaled, (slot_x, slot_y))

    name_surf = font.render("基础攻击逻辑", False, (200, 200, 220))
    nx = slot_x + slot_size + 8
    ny = slot_y + (slot_size - name_surf.get_height()) // 2
    surface.blit(name_surf, (nx, ny))


def _draw_knowledge_panel(surface, knowledge_items):
    global _knowledge_scroll_y, _item_hit_zones, _knowledge_panel_rect
    iw = config.INTERNAL_WIDTH
    ih = config.INTERNAL_HEIGHT
    font = _get_font()
    line_h = font.get_height() + 1

    overlay = pygame.Surface((iw, ih))
    overlay.fill((0, 0, 0))
    overlay.set_alpha(140)
    surface.blit(overlay, (0, 0))

    panel_w = config.INTERNAL_WIDTH // 2
    panel_x = config.INTERNAL_WIDTH - panel_w - 4
    panel_y = 4
    panel_h = ih - 8
    _knowledge_panel_rect = (panel_x, panel_y, panel_w, panel_h)
    _panel_rects["knowledge"] = (panel_x, panel_y, panel_w, panel_h)
    pygame.draw.rect(surface, (30, 30, 40), (panel_x, panel_y, panel_w, panel_h), border_radius=8)
    pygame.draw.rect(surface, (80, 80, 100), (panel_x, panel_y, panel_w, panel_h), 2, border_radius=8)

    title = font.render("知识", False, (220, 220, 240))
    surface.blit(title, (panel_x + panel_w - 8 - title.get_width(), panel_y + 10))

    list_y = panel_y + 36
    list_h = panel_h - 42
    max_text_w = panel_w - 16

    rows = []
    if not knowledge_items:
        rows.append(("（暂无知识）", None))
    else:
        for item in knowledge_items:
            label = item.get("_name") or item.get("shape", "?")
            rows.append((label, item))

    content_h = len(rows) * line_h
    max_scroll = max(0, content_h - list_h)

    old_clip = surface.get_clip()
    clip_rect = pygame.Rect(panel_x + 8, list_y, max_text_w, list_h)
    surface.set_clip(clip_rect)

    for idx, (text, item) in enumerate(rows):
        sy = list_y + idx * line_h - _knowledge_scroll_y
        s = font.render(text, False, (140, 140, 160) if item is None else (220, 220, 240))
        surface.blit(s, (panel_x + 8, sy))
        if item is not None:
            _item_hit_zones.append((panel_x + 8, sy, s.get_width(), line_h, item, "info_panel"))

    surface.set_clip(old_clip)

    bar_w = 6
    bar_x = panel_x + panel_w - bar_w - 2
    track_y = list_y
    if max_scroll > 0:
        bar_h = max(24, list_h * list_h // content_h)
        bar_y = track_y + (list_h - bar_h) * _knowledge_scroll_y // max_scroll
        pygame.draw.rect(surface, (60, 60, 70), (bar_x, track_y, bar_w, list_h), border_radius=3)
        pygame.draw.rect(surface, (140, 140, 160), (bar_x, bar_y, bar_w, bar_h), border_radius=3)


def _draw_bs_buttons(surface):
    global _bs_btn_rect, _skill_btn_rect
    font = _get_font()
    btn_size = 20
    btn_x = config.INTERNAL_WIDTH - btn_size - 4
    btn_y = 4
    _bs_btn_rect = (btn_x, btn_y, btn_size, btn_size)
    pygame.draw.rect(surface, (80, 80, 90), (btn_x, btn_y, btn_size, btn_size), border_radius=4)
    pygame.draw.rect(surface, (160, 160, 180), (btn_x, btn_y, btn_size, btn_size), 1, border_radius=4)
    bp_text = font.render("B", False, (220, 220, 240))
    surface.blit(bp_text, (btn_x + 6, btn_y + 4))
    skill_btn_y = 4 + btn_size + 4
    _skill_btn_rect = (btn_x, skill_btn_y, btn_size, btn_size)
    pygame.draw.rect(surface, (80, 80, 90), (btn_x, skill_btn_y, btn_size, btn_size), border_radius=4)
    pygame.draw.rect(surface, (160, 160, 180), (btn_x, skill_btn_y, btn_size, btn_size), 1, border_radius=4)
    sk_text = font.render("S", False, (220, 220, 240))
    surface.blit(sk_text, (btn_x + 6, skill_btn_y + 4))


def _draw_toggle_pane(surface):
    font = _get_font()
    iw = config.INTERNAL_WIDTH
    toggle_label = font.render("隐藏切换", False, (180, 180, 200))
    eye_icon = "●" if _backpack_show_hidden else "○"
    eye_color = (180, 120, 200) if _backpack_show_hidden else (100, 100, 120)
    eye_render = font.render(eye_icon, False, eye_color)
    pane_w = toggle_label.get_width() + eye_render.get_width() + 20
    pane_h = max(toggle_label.get_height(), eye_render.get_height()) + 10
    pane_x = (iw - pane_w) // 2
    pane_y = 4
    pygame.draw.rect(surface, (40, 40, 55), (pane_x, pane_y, pane_w, pane_h), border_radius=6)
    pygame.draw.rect(surface, (80, 80, 110), (pane_x, pane_y, pane_w, pane_h), 1, border_radius=6)
    surface.blit(toggle_label, (pane_x + 6, pane_y + (pane_h - toggle_label.get_height()) // 2))
    eye_x = pane_x + pane_w - 6 - eye_render.get_width()
    eye_y = pane_y + (pane_h - eye_render.get_height()) // 2
    surface.blit(eye_render, (eye_x, eye_y))
    _item_hit_zones.append((pane_x, pane_y, pane_w, pane_h, "toggle_hidden", "toggle"))


def _parse_anatomy_ref(section_key, anatomy):
    if not section_key:
        return None, None
    m = re.match(r"^(?:limb|side_organ|equip_slot)_(\d+)(?:_(.+))?$", section_key)
    if not m:
        return None, None
    idx = int(m.group(1))
    if idx < 0 or idx >= len(anatomy):
        return None, None
    return anatomy[idx], m.group(2)


def _check_header_has_hidden(section_key, world):
    from .shapes import SHAPES
    part, slot_name = _parse_anatomy_ref(section_key, world.player.anatomy)
    if part is None:
        return False
    if slot_name is not None:
        shape = SHAPES.get(part["shape"])
        if not shape:
            return False
        sd = shape.get("slots", {}).get(slot_name, {})
        if sd.get("max_items") == 1:
            sub = part.get(slot_name)
            return bool(sub and sub.get("_hidden", False))
        slot_items = part.get(slot_name, [])
        return any(s.get("_hidden") for s in slot_items)
    return bool(part.get("_hidden", False))


def _get_header_payload(section_key, tag, world):
    part, _ = _parse_anatomy_ref(section_key, world.player.anatomy)
    if tag == "subheader":
        return (section_key, "slot_header")
    if section_key and section_key.startswith("equip_slot_"):
        return (section_key, "slot_header")
    if part is not None:
        return (part, "limb_header")
    return (section_key, "header")


def _draw_foldable_panel(
    surface, world,
    panel_x, panel_y, panel_w, panel_h,
    title, rows,
    scrollbar,
    collapsed, show_hidden,
    has_overlay=False,
    panel_name=None,
    scrollbar_on_left=False,
    content_pad=0,
    title_align_left=False,
):
    font = _get_font()
    line_h = font.get_height() + 1
    extra = content_pad

    if has_overlay:
        iw = config.INTERNAL_WIDTH
        ih = config.INTERNAL_HEIGHT
        overlay = pygame.Surface((iw, ih))
        overlay.fill((0, 0, 0))
        overlay.set_alpha(140)
        surface.blit(overlay, (0, 0))

    pygame.draw.rect(surface, (30, 30, 40), (panel_x, panel_y, panel_w, panel_h), border_radius=8)
    pygame.draw.rect(surface, (80, 80, 100), (panel_x, panel_y, panel_w, panel_h), 2, border_radius=8)

    title_label = font.render(title, False, (220, 220, 240))
    if title_align_left:
        title_x = panel_x + 8
    else:
        title_x = panel_x + panel_w - 8 - title_label.get_width()
    surface.blit(title_label, (title_x, panel_y + 10))

    list_y = panel_y + 36
    list_h = panel_h - 42
    max_text_w = panel_w - 16 - extra

    visible_rows = []
    collapsed_depths = set()
    for text, payload, tag, depth, section_key in rows:
        skip = any(d < depth for d in collapsed_depths)
        is_header = (tag is True or tag == "subheader")
        if is_header:
            if not skip:
                collapsed_depths = {d for d in collapsed_depths if d < depth}
                if section_key and section_key in collapsed:
                    collapsed_depths.add(depth)
                visible_rows.append((text, payload, tag, depth, section_key))
            continue
        if tag == "spacer_half" and not skip:
            visible_rows.append((text, payload, tag, depth, section_key))
            continue
        if tag is False and not skip:
            visible_rows.append((text, payload, tag, depth, section_key))

    if not visible_rows:
        empty = font.render("（空）", False, (140, 140, 160))
        surface.blit(empty, (panel_x + 12 + extra, list_y))
        return

    content_h = 0
    for text, payload, tag, depth, section_key in visible_rows:
        if tag == "spacer_half":
            content_h += line_h // 2
        else:
            content_h += line_h
    scrollbar.begin(content_h, list_h)

    old_clip = surface.get_clip()
    left_edge = panel_x + 8 + extra
    clip_rect = pygame.Rect(left_edge, list_y, max_text_w, list_h)
    surface.set_clip(clip_rect)

    cy = list_y - scrollbar.scroll_y
    for text, payload, tag, depth, section_key in visible_rows:
        if tag == "spacer_half":
            cy += line_h // 2
            continue
        sy = cy
        indent = min(depth, 1) * 6
        bx = panel_x + 6 + extra + indent
        max_text_w_real = max_text_w - indent
        is_header = (tag is True or tag == "subheader")
        if is_header:
            has_hidden = _check_header_has_hidden(section_key, world)
            header_color = (200, 150, 220) if has_hidden else (160, 160, 200)
            collapsed_state = section_key and section_key in collapsed
            arrow = "+ " if collapsed_state else "- "
            label = font.render(arrow + text, False, header_color)
            bar_w = min(label.get_width() + 8, max_text_w_real)
            bar_y = sy + label.get_height() - 1
            pygame.draw.rect(surface, (70, 70, 100), (bx, bar_y, bar_w, 2))
            arrow_w = font.render(arrow, False, (0, 0, 0)).get_width()
            _item_hit_zones.append((bx, sy, arrow_w, line_h, section_key, "header"))
            payload, ctx = _get_header_payload(section_key, tag, world)
            if ctx == "header":
                _item_hit_zones.append((bx, sy, label.get_width(), line_h, section_key, "header"))
            else:
                _item_hit_zones.append((bx + arrow_w, sy, label.get_width() - arrow_w, line_h, payload, ctx))
        else:
            item_is_hidden = payload is not None and payload[0].get("_hidden", False)
            color = (180, 120, 200) if item_is_hidden else (200, 200, 220)
            label = font.render(text, False, color)
            if payload is not None:
                item, ctx = payload
                _item_hit_zones.append((bx, sy, label.get_width(), line_h, item, ctx))
        surface.blit(label, (bx, sy))
        cy += line_h

    surface.set_clip(old_clip)

    bar_w = 6
    if scrollbar_on_left:
        bar_x = panel_x + 4
    else:
        bar_x = panel_x + panel_w - bar_w - 4
    if scrollbar.max_scroll > 0:
        scrollbar.draw_track(surface, bar_x, list_y, bar_w, list_h)

    if panel_name:
        _panel_rects[panel_name] = (panel_x, panel_y, panel_w, panel_h)


def _draw_backpack_ui(surface, world):
    iw = config.INTERNAL_WIDTH
    ih = config.INTERNAL_HEIGHT

    panel_w = config.INTERNAL_WIDTH // 2 - 4
    panel_x = config.INTERNAL_WIDTH - panel_w - 4
    panel_y = 4
    panel_h = ih - 30

    rows = []
    rows.append(("默认背包", None, True, 0, "default"))
    rows.append((None, None, "spacer_half", 1, None))
    inventory = world.player.inventory
    if not inventory:
        rows.append(("（空）", None, False, 1, None))
    else:
        for item in inventory:
            if not _backpack_show_hidden and item.get("_hidden"):
                continue
            rows.append((item_label(item), (item, "inventory"), False, 1, None))

    _draw_foldable_panel(
        surface, world,
        panel_x, panel_y, panel_w, panel_h,
        "背包", rows,
        _backpack_scrollbar,
        _backpack_collapsed, _backpack_show_hidden,
        has_overlay=True,
        panel_name="backpack",
    )


def _build_nearby_rows(nearby_piles):
    rows = []
    for idx, (px, py, items) in enumerate(nearby_piles):
        section_key = "side_nearby_" + str(idx)
        rows.append(("物品堆", None, True, 0, section_key))
        rows.append((None, None, "spacer_half", 1, None))
        for it in items:
            rows.append((item_label(it), (it, "nearby_pile"), False, 1, None))
    return rows


def _build_organ_rows(world):
    rows = []
    for idx, part in enumerate(world.player.anatomy):
        if not _backpack_show_hidden and part.get("_hidden"):
            continue
        section_key = "side_organ_" + str(idx)
        shape_def = SHAPES.get(part["shape"])
        part_name = part.get("_name") or (shape_def.get("name", part["shape"]) if shape_def else part["shape"])
        rows.append((part_name, None, True, 0, section_key))
        rows.append((None, None, "spacer_half", 1, None))
        if shape_def:
            for slot_name, slot_def in shape_def.get("slots", {}).items():
                item = part.get(slot_name)
                if item is None:
                    continue
                sub_names = slot_def.get("tags", {}).get("子名", [])
                slot_label = part_name + sub_names[0] if sub_names else slot_name
                if slot_def.get("max_items") == 1:
                    if not _backpack_show_hidden and item.get("_hidden"):
                        continue
                    sub_key = f"side_organ_{idx}_{slot_name}"
                    rows.append((slot_label, None, "subheader", 1, sub_key))
                    rows.append((item_label(item), (item, "anatomy"), False, 2, None))
                else:
                    visible_subs = [s for s in item if _backpack_show_hidden or not s.get("_hidden")]
                    if not visible_subs:
                        continue
                    sub_key = f"side_organ_{idx}_{slot_name}"
                    rows.append((slot_label, None, "subheader", 1, sub_key))
                    for sub in visible_subs:
                        rows.append((item_label(sub), (sub, "anatomy"), False, 2, None))
    return rows


def _build_equipment_rows(world):
    rows = []
    for idx, part in enumerate(world.player.anatomy):
        if not _backpack_show_hidden and part.get("_hidden"):
            continue
        shape_def = SHAPES.get(part["shape"])
        if not shape_def:
            continue
        part_name = part.get("_name") or shape_def.get("name", part["shape"])
        for slot_name, slot_def in shape_def.get("slots", {}).items():
            if slot_def.get("group") != "装备" and slot_name != "持物":
                continue
            item = part.get(slot_name)
            if not item:
                continue
            if not _backpack_show_hidden and item.get("_hidden"):
                continue
            sub_names = slot_def.get("tags", {}).get("子名", [])
            slot_label = part_name + sub_names[0] if sub_names else slot_name
            sub_key = f"equip_slot_{idx}_{slot_name}"
            rows.append((slot_label, None, True, 0, sub_key))
            rows.append((None, None, "spacer_half", 1, None))
            rows.append((item_label(item), (item, "anatomy"), False, 1, None))
    return rows


def _draw_side_panel(surface, world, title, rows):
    iw = config.INTERNAL_WIDTH
    ih = config.INTERNAL_HEIGHT

    panel_w = iw // 2 - 4
    panel_x = 4
    panel_y = 4
    panel_h = ih - 30

    _draw_foldable_panel(
        surface, world,
        panel_x, panel_y, panel_w, panel_h,
        title, rows,
        _side_scrollbar,
        _backpack_collapsed, _backpack_show_hidden,
        scrollbar_on_left=True,
        content_pad=8,
        title_align_left=True,
    )

    rect = _panel_rects.get("backpack")
    if rect:
        px, py, pw, ph = rect
        _panel_rects["backpack"] = (4, py, pw + (px - 4), ph)


def _draw_weight_panel(surface, world):
    font = _get_font()
    iw = config.INTERNAL_WIDTH
    ih = config.INTERNAL_HEIGHT

    global _nearby_toggle_rect, _weight_panel_rect

    weight = total_carry_weight(world.player)
    max_weight = world.player.strength * 2
    weight_text = font.render(f"负重: {round(weight)} / {round(max_weight)}", False, (220, 220, 240))

    panel_w = iw - 8 - 22 - 24
    panel_h = 20
    panel_x = 4 + 24
    panel_y = ih - panel_h - 4
    _weight_panel_rect = (6, panel_y, iw - 32, panel_h)

    pygame.draw.rect(surface, (30, 30, 40), (panel_x, panel_y, panel_w, panel_h), border_radius=8)
    pygame.draw.rect(surface, (80, 80, 100), (panel_x, panel_y, panel_w, panel_h), 2, border_radius=8)

    tx = panel_x + (panel_w - weight_text.get_width()) // 2
    ty = panel_y + (panel_h - weight_text.get_height()) // 2
    surface.blit(weight_text, (tx, ty))

    btn_size = 20
    btn_x = 6
    btn_y = panel_y + (panel_h - btn_size) // 2
    _nearby_toggle_rect = (btn_x, btn_y, btn_size, btn_size)

    _panel_rects["weight_bar"] = _weight_panel_rect

    btn_color = (80, 80, 90)
    pygame.draw.rect(surface, btn_color, (btn_x, btn_y, btn_size, btn_size), border_radius=4)
    pygame.draw.rect(surface, (160, 160, 180), (btn_x, btn_y, btn_size, btn_size), 1, border_radius=4)

    m_label = font.render("M", False, (220, 220, 240))
    mx = btn_x + (btn_size - m_label.get_width()) // 2
    my = btn_y + (btn_size - m_label.get_height()) // 2
    surface.blit(m_label, (mx, my))

    close_size = 20
    close_x = iw - close_size - 4
    close_y = panel_y
    pygame.draw.rect(surface, (80, 80, 90), (close_x, close_y, close_size, close_size), border_radius=4)
    pygame.draw.rect(surface, (160, 160, 180), (close_x, close_y, close_size, close_size), 1, border_radius=4)
    close_surf = font.render("×", False, (220, 220, 240))
    cx = close_x + (close_size - close_surf.get_width()) // 2
    cy = close_y + (close_size - close_surf.get_height()) // 2
    surface.blit(close_surf, (cx, cy))


_baseui_bar_rect = None


def _draw_baseui_bar(surface, world):
    global _baseui_bar_rect, _msg_panel_rect
    from . import message_log as msglog

    font = _get_font()
    iw = config.INTERNAL_WIDTH
    ih = config.INTERNAL_HEIGHT

    bar_h = 20
    bar_y = ih - bar_h - 4
    btn_size = 20
    btn_x = 6
    btn_y = bar_y + (bar_h - btn_size) // 2

    panel_w = iw - 8 - btn_size - 4
    panel_x = 4 + btn_size + 4

    # Base bar background
    pygame.draw.rect(surface, (30, 30, 40), (panel_x, bar_y, panel_w, bar_h), border_radius=8)
    pygame.draw.rect(surface, (80, 80, 100), (panel_x, bar_y, panel_w, bar_h), 2, border_radius=8)

    # M button
    btn_color = (80, 80, 90)
    pygame.draw.rect(surface, btn_color, (btn_x, btn_y, btn_size, btn_size), border_radius=4)
    pygame.draw.rect(surface, (160, 160, 180), (btn_x, btn_y, btn_size, btn_size), 1, border_radius=4)

    m_label = font.render("M", False, (220, 220, 240))
    mx = btn_x + (btn_size - m_label.get_width()) // 2
    my = btn_y + (btn_size - m_label.get_height()) // 2
    surface.blit(m_label, (mx, my))

    # Latest message text
    latest = msglog.get_latest()
    if latest:
        text_color = (160, 170, 200)
        clip_w = panel_w - 8
        if font.size(latest)[0] > clip_w:
            while font.size(latest + "...")[0] > clip_w and len(latest) > 3:
                latest = latest[:-1]
            latest += "..."
        text_surf = font.render(latest, False, text_color)
        text_x = panel_x + 6
        text_y = bar_y + (bar_h - text_surf.get_height()) // 2
        surface.blit(text_surf, (text_x, text_y))

    _baseui_bar_rect = (4, bar_y, iw - 30, bar_h)
    _panel_rects["baseui_bar"] = _baseui_bar_rect

    # Sub-panel (message log history)
    if _msg_panel_open:
        msg_panel_h = 130
        msg_panel_y = bar_y - msg_panel_h - 2
        msg_panel_x = panel_x
        msg_panel_w = panel_w

        _msg_panel_rect = (msg_panel_x, msg_panel_y, msg_panel_w, msg_panel_h)

        pygame.draw.rect(surface, (25, 25, 35), (msg_panel_x, msg_panel_y, msg_panel_w, msg_panel_h), border_radius=6)
        pygame.draw.rect(surface, (80, 80, 100), (msg_panel_x, msg_panel_y, msg_panel_w, msg_panel_h), 1, border_radius=6)

        msgs = msglog.get_all()
        line_h = 14
        max_text_w = msg_panel_w - 24
        msg_font = _get_font()

        # Pre-wrap all messages into lines, keep original per-msg grouping
        wrapped_groups = []
        for m in msgs:
            if msg_font.size(m)[0] <= max_text_w:
                wrapped_groups.append([m])
            else:
                words = list(m)
                lines = []
                buf = ""
                for ch in words:
                    if msg_font.size(buf + ch)[0] > max_text_w:
                        lines.append(buf)
                        buf = ch
                    else:
                        buf += ch
                if buf:
                    lines.append(buf)
                wrapped_groups.append(lines)

        # Flatten groups; between groups insert a bar placeholder
        wrapped = []
        for g in wrapped_groups:
            if wrapped:
                wrapped.append(None)
            wrapped.extend(g)

        bar_extra = 2
        content_h = len(wrapped) * line_h + (len(wrapped_groups) - 1) * bar_extra
        view_h = msg_panel_h - 8
        _msg_scrollbar.begin(content_h, view_h)

        clip_rect = pygame.Rect(msg_panel_x + 4, msg_panel_y + 4, msg_panel_w - 16, view_h)
        old_clip = surface.get_clip()
        surface.set_clip(clip_rect)

        scroll = _msg_scrollbar.scroll_y
        mc = (140, 150, 180)
        bar_color = (70, 75, 95)
        y = msg_panel_y + 4
        for line in wrapped:
            if line is None:
                bar_y = y + line_h // 2 - 6 - scroll
                if msg_panel_y + 4 <= bar_y <= msg_panel_y + 4 + view_h:
                    pygame.draw.line(surface, bar_color, (msg_panel_x + 8, bar_y), (msg_panel_x + msg_panel_w - 16, bar_y), 2)
                y += bar_extra
                continue
            draw_y = y - scroll
            if msg_panel_y + 4 <= draw_y + line_h and draw_y <= msg_panel_y + 4 + view_h:
                line_surf = msg_font.render(line, False, mc)
                surface.blit(line_surf, (msg_panel_x + 6, draw_y))
            y += line_h

        surface.set_clip(old_clip)

        # Scrollbar track
        track_x = msg_panel_x + msg_panel_w - 10
        track_y = msg_panel_y + 4
        track_w = 6
        track_h = view_h
        _msg_scrollbar.draw_track(surface, track_x, track_y, track_w, track_h)


def _draw_giant_cells(surface, world, animator, ox, oy, ts, iw, ih):
    for e in world.entities:
        if e.body_size <= config.SLOT_CAPACITY:
            continue

        if animator and not animator.is_done() and e in animator.paths:
            vx, vy = animator.get_visual_pos(e)
            dx_px = vx - e.x * ts
            dy_px = vy - e.y * ts
        else:
            dx_px, dy_px = 0, 0

        cells = world.get_giant_cells(e)
        squeezed = world._is_giant_squeezed(e)

        all_configs = world._get_giant_configs(e)

        has_superposition = len(all_configs) > 1
        ox_cell, oy_cell = 0, 0

        if has_superposition:
            avg_dx, avg_dy, count = 0, 0, 0
            for cfg in all_configs:
                for cx, cy, role in cfg:
                    if role == "overflow":
                        avg_dx += cx - e.x
                        avg_dy += cy - e.y
                        count += 1
            if count > 0:
                ox_cell = round(avg_dx / count)
                oy_cell = round(avg_dy / count)
        else:
            ox_cell = next((cx - e.x for cx, _, role in cells if role == "overflow"), 0)
            oy_cell = next((cy - e.y for _, cy, role in cells if role == "overflow"), 0)

        bias_px = ts // 4
        bias_dx = ox_cell * bias_px
        bias_dy = oy_cell * bias_px

        active_key = frozenset((cx, cy) for cx, cy, _ in cells if cx != e.x or cy != e.y)

        if has_superposition:
            for config_cells in all_configs:
                config_key = frozenset((cx, cy) for cx, cy, _ in config_cells if cx != e.x or cy != e.y)
                if config_key == active_key:
                    continue
                for cx, cy, role in config_cells:
                    if role == "main":
                        continue
                    sx = cx * ts - ox + dx_px
                    sy = cy * ts - oy + dy_px
                    if sx + ts < 0 or sx >= iw or sy + ts < 0 or sy >= ih:
                        continue
                    temp = pygame.Surface((ts, ts))
                    temp.fill((0, 0, 0))
                    pygame.draw.rect(temp, (200, 50, 50), (1, 1, ts - 2, ts - 2), 1)
                    temp.set_colorkey((0, 0, 0))
                    temp.set_alpha(80)
                    surface.blit(temp, (sx, sy))

        for cx, cy, role in cells:
            sx = cx * ts - ox + dx_px
            sy = cy * ts - oy + dy_px
            if sx + ts < 0 or sx >= iw or sy + ts < 0 or sy >= ih:
                continue

            if role == "main":
                sx += bias_dx
                sy += bias_dy

            cx_pos = sx + ts // 2
            cy_pos = sy + ts // 2

            if role == "main":
                color = config.COLOR_GIANT_SQUEEZED if squeezed else e.color
                pygame.draw.circle(surface, color, (cx_pos, cy_pos), ts // 2 - 2)
                if squeezed:
                    pygame.draw.circle(surface, (255, 100, 100), (cx_pos, cy_pos), ts // 2, 2)
                label = f"{int(e.energy)} B{e.body_size}"
                font = _get_font()
                text = font.render(label, False, (255, 255, 255))
                tw = text.get_width()
                surface.blit(text, (cx_pos - tw // 2, sy - 7))

            elif role == "overflow":
                overflow_color = config.COLOR_GIANT_SQUEEZED_OVERFLOW if squeezed else config.COLOR_GIANT_OVERFLOW
                temp = pygame.Surface((ts, ts))
                temp.fill((0, 0, 0))
                pygame.draw.circle(temp, overflow_color, (ts // 2, ts // 2), ts // 2 - 2)
                temp.set_colorkey((0, 0, 0))
                temp.set_alpha(100)
                surface.blit(temp, (sx, sy))

            else:
                fill_color = config.COLOR_GIANT_SQUEEZED_FILL if squeezed else config.COLOR_GIANT_FILL
                pygame.draw.circle(surface, fill_color, (cx_pos, cy_pos), ts // 2 - 2)

            label_text = {"main": "", "overflow": "溢出", "fill": "填充"}
            if role != "main":
                font = _get_font()
                text = font.render(label_text[role], False, (200, 200, 255))
                tw = text.get_width()
                surface.blit(text, (cx_pos - tw // 2, sy + ts // 2 + 2))

        hitzone = world.get_giant_hitzone_cells(e)
        if has_superposition:
            for hx, hy in hitzone:
                sx = hx * ts - ox + dx_px
                sy = hy * ts - oy + dy_px
                if sx + ts < 0 or sx >= iw or sy + ts < 0 or sy >= ih:
                    continue
                cx_pos = sx + ts // 2
                cy_pos = sy + ts // 2
                pygame.draw.circle(surface, (255, 60, 60), (cx_pos, cy_pos), ts // 2 - 2, 2)


def _collect_entity_groups(world, animator, ts, ox, oy):
    buckets = {}

    for e in world.entities:
        if e.body_size > config.SLOT_CAPACITY:
            continue

        if animator and not animator.is_done() and e in animator.paths:
            vx, vy = animator.get_visual_pos(e)
            sx = int(vx - ox)
            sy = int(vy - oy)
        else:
            sx = e.x * ts - ox
            sy = e.y * ts - oy

        key = (int(sx // ts), int(sy // ts))
        buckets.setdefault(key, []).append((e, sx, sy))

    return list(buckets.values())
