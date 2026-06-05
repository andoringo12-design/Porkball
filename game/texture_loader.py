import os
import pygame
from .shapes import SHAPES
from .materials import MATERIALS

_TEXTURE_DIR = os.path.join(os.path.dirname(__file__), "..", "assets", "textures")
_CACHE = {}

_SHAPE_TO_FILE = {
    "锭形": "shape/brick.png",
    "剑型": "shape/sword.png",
    "棍型": "shape/stick.png",
    "板形": "shape/board.png",
    "骨头": "shape/bone.png",
    "碎屑": "shape/scrap.png",
    "操作肢体": "anatomy/manipulator.png",
    "头颅": "anatomy/head.png",
    "躯干": "anatomy/torso.png",
    "移动肢体": "anatomy/locomotive.png",
    "消化系统": "anatomy/digestive.png",
    "脑组织": "anatomy/brain.png",
    "层型": "shape/coating.png",
    "环形": "shape/ring.png",
    "恒古法": "skill/eternal_law.png",
    "孤手法": "skill/solitary_hand.png",
    "钝剑": "shape/sword.png",
    "断剑": "shape/broken_sword.png",
    "缺口砖": "shape/chipped_brick.png",
    "缺口环": "shape/chipped_ring.png",
    "碎片": "shape/shard.png",
    "断骨": "shape/broken_bone.png",
    "操作残肢": "anatomy/manipulator.png",
    "移动残肢": "shape/scrap.png",
    "破损头颅": "shape/scrap.png",
    "破损躯干": "shape/scrap.png",
    "碎渣": "shape/scrap.png",
    "尖头鞋": "shape/shoe.png",
    "手套": "shape/glove.png",
    "球体": "shape/sphere.png",
}

_OVERLAY_FILES = {
    "剑柄": "coating/sword_handle.png",
    "断剑零件": "coating/broken_sword_part.png",
    "锭形镀层": "coating/brick_coating.png",
    "缺口砖镀层": "coating/chipped_brick_coating.png",
    "棍型镀层": "coating/stick_coating.png",
    "操作肢体镀层": "coating/manipulator_coating.png",
    "头颅镀层": "coating/head_coating.png",
    "躯干镀层": "coating/torso_coating.png",
    "移动肢体镀层": "coating/locomotive_coating.png",
    "尖头鞋镀层": "coating/shoe_coating.png",
    "手套镀层": "coating/glove_coating.png",
}

_MISSING_TEXTURE = None
_PLACEHOLDER_TEXTURE = None

_DEFAULT_COLOR = (255, 0, 255)


def _hex_to_rgb(hex_color):
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))


def _load_raw(shape_name, material_name=None):
    global _MISSING_TEXTURE
    filename = _SHAPE_TO_FILE.get(shape_name)
    if filename is None:
        return _get_missing()
    base_path = os.path.join(_TEXTURE_DIR, filename)
    if material_name and "柔软" in MATERIALS.get(material_name, {}).get("tags", {}):
        root, ext = os.path.splitext(base_path)
        soft_path = root + "_soft" + ext
        if os.path.exists(soft_path):
            return pygame.image.load(soft_path).convert_alpha()
    if not os.path.exists(base_path):
        return _get_missing()
    surf = pygame.image.load(base_path).convert_alpha()
    return surf


def _get_missing():
    global _MISSING_TEXTURE
    if _MISSING_TEXTURE is None:
        path = os.path.join(_TEXTURE_DIR, "missing.png")
        if os.path.exists(path):
            _MISSING_TEXTURE = pygame.image.load(path).convert_alpha()
        else:
            _MISSING_TEXTURE = pygame.Surface((32, 32), pygame.SRCALPHA)
            _MISSING_TEXTURE.fill((255, 0, 255))
    return _MISSING_TEXTURE


def _apply_color_blend(texture, color_rgb):
    w, h = texture.get_size()
    result = pygame.Surface((w, h), pygame.SRCALPHA)
    color_surf = pygame.Surface((w, h), pygame.SRCALPHA)
    color_surf.fill((*color_rgb, 255))
    result.blit(texture, (0, 0))
    result.blit(color_surf, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    return result


def _apply_color_metal(texture, color_rgb):
    w, h = texture.get_size()
    shaded = pygame.Surface((w, h), pygame.SRCALPHA)
    color_surf = pygame.Surface((w, h), pygame.SRCALPHA)
    color_surf.fill((*color_rgb, 255))
    shaded.blit(texture, (0, 0))
    shaded.blit(color_surf, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)

    result = pygame.Surface((w, h), pygame.SRCALPHA)
    pixels = pygame.PixelArray(texture)
    shaded_pixels = pygame.PixelArray(shaded)
    result_pixels = pygame.PixelArray(result)
    for y in range(h):
        for x in range(w):
            r, g, b, a = texture.unmap_rgb(pixels[x][y])
            sr, sg, sb, sa = texture.unmap_rgb(shaded_pixels[x][y])
            if a == 0:
                result_pixels[x][y] = (0, 0, 0, 0)
                continue
            l = (max(r, g, b) + min(r, g, b)) / 2.0 / 255.0
            if l >= 0.5:
                alpha = (1.0 - l) / 0.5
            else:
                alpha = 1.0
            nr = int(r + (sr - r) * alpha)
            ng = int(g + (sg - g) * alpha)
            nb = int(b + (sb - b) * alpha)
            result_pixels[x][y] = (nr, ng, nb, a)
    del pixels, shaded_pixels, result_pixels
    return result


def _apply_color_glossy(texture, color_rgb):
    w, h = texture.get_size()
    shaded = pygame.Surface((w, h), pygame.SRCALPHA)
    color_surf = pygame.Surface((w, h), pygame.SRCALPHA)
    color_surf.fill((*color_rgb, 255))
    shaded.blit(texture, (0, 0))
    shaded.blit(color_surf, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)

    result = pygame.Surface((w, h), pygame.SRCALPHA)
    pixels = pygame.PixelArray(texture)
    shaded_pixels = pygame.PixelArray(shaded)
    result_pixels = pygame.PixelArray(result)
    for y in range(h):
        for x in range(w):
            r, g, b, a = texture.unmap_rgb(pixels[x][y])
            sr, sg, sb, sa = texture.unmap_rgb(shaded_pixels[x][y])
            if a == 0:
                result_pixels[x][y] = (0, 0, 0, 0)
                continue
            l = (max(r, g, b) + min(r, g, b)) / 2.0 / 255.0
            alpha = 0.9 - l * 0.8
            nr = int(r + (sr - r) * alpha)
            ng = int(g + (sg - g) * alpha)
            nb = int(b + (sb - b) * alpha)
            result_pixels[x][y] = (nr, ng, nb, a)
    del pixels, shaded_pixels, result_pixels
    return result


def get_texture(shape_name, material_name=None):
    key = (shape_name, material_name or "")
    if key in _CACHE:
        return _CACHE[key]

    texture = _load_raw(shape_name, material_name)

    if material_name and material_name in MATERIALS:
        mat = MATERIALS[material_name]
        color_hex = mat.get("color")
        if color_hex:
            color_rgb = _hex_to_rgb(color_hex)
            if "金属" in mat.get("tags", {}):
                texture = _apply_color_metal(texture, color_rgb)
            elif "光泽" in mat.get("tags", {}):
                texture = _apply_color_glossy(texture, color_rgb)
            else:
                texture = _apply_color_blend(texture, color_rgb)
        else:
            texture = _apply_color_blend(texture, _DEFAULT_COLOR)
    else:
        texture = _apply_color_blend(texture, _DEFAULT_COLOR)

    _CACHE[key] = texture
    return texture


def strip_outline(surf):
    surf = surf.copy()
    w, h = surf.get_size()
    px = pygame.PixelArray(surf)
    for y in range(h):
        for x in range(w):
            r, g, b, a = surf.unmap_rgb(px[x][y])
            if a > 0 and r < 20 and g < 20 and b < 20:
                px[x][y] = (0, 0, 0, 0)
    del px
    return surf


def add_outline(surf):
    surf = surf.copy()
    w, h = surf.get_size()
    px = pygame.PixelArray(surf)
    mark = []
    for y in range(h):
        for x in range(w):
            r, g, b, a = surf.unmap_rgb(px[x][y])
            if a > 0:
                continue
            for dx, dy in [(0, -1), (-1, 0), (1, 0), (0, 1)]:
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h:
                    nr, ng, nb, na = surf.unmap_rgb(px[nx][ny])
                    if na > 0:
                        mark.append((x, y))
                        break
    del px
    for x, y in mark:
        surf.set_at((x, y), (0, 0, 0, 255))
    return surf


def solidify(surf):
    surf = surf.copy()
    w, h = surf.get_size()
    px = pygame.PixelArray(surf)
    for y in range(h):
        for x in range(w):
            r, g, b, a = surf.unmap_rgb(px[x][y])
            if a > 0:
                px[x][y] = (r, g, b, 255)
    del px
    return surf


def _extract_palette(surf):
    w, h = surf.get_size()
    px = pygame.PixelArray(surf)
    palette = set()
    for y in range(h):
        for x in range(w):
            r, g, b, a = surf.unmap_rgb(px[x][y])
            if a == 0:
                continue
            if r < 20 and g < 20 and b < 20:
                continue
            palette.add((r, g, b))
    del px
    return list(palette)


def quantize_to_palette(surf, palette):
    surf = surf.copy()
    w, h = surf.get_size()
    px = pygame.PixelArray(surf)
    for y in range(h):
        for x in range(w):
            r, g, b, a = surf.unmap_rgb(px[x][y])
            if a == 0:
                continue
            if r < 20 and g < 20 and b < 20:
                continue
            best = min(palette, key=lambda c: (c[0]-r)**2 + (c[1]-g)**2 + (c[2]-b)**2)
            px[x][y] = (*best, a)
    del px
    return surf


def get_placeholder_texture():
    global _PLACEHOLDER_TEXTURE
    if _PLACEHOLDER_TEXTURE is None:
        path = os.path.join(_TEXTURE_DIR, "placeholder.png")
        if os.path.exists(path):
            _PLACEHOLDER_TEXTURE = pygame.image.load(path).convert_alpha()
        else:
            _PLACEHOLDER_TEXTURE = _get_missing()
    return _PLACEHOLDER_TEXTURE


def _load_overlay_raw(overlay_name):
    filename = _OVERLAY_FILES.get(overlay_name)
    if filename is None:
        return _get_missing()
    path = os.path.join(_TEXTURE_DIR, filename)
    if not os.path.exists(path):
        return _get_missing()
    return pygame.image.load(path).convert_alpha()


def _color_texture(texture, material_name):
    if material_name and material_name in MATERIALS:
        mat = MATERIALS[material_name]
        color_hex = mat.get("color")
        if color_hex:
            color_rgb = _hex_to_rgb(color_hex)
            if "金属" in mat.get("tags", {}):
                return _apply_color_metal(texture, color_rgb)
            elif "光泽" in mat.get("tags", {}):
                return _apply_color_glossy(texture, color_rgb)
            else:
                return _apply_color_blend(texture, color_rgb)
        else:
            return _apply_color_blend(texture, _DEFAULT_COLOR)
    else:
        return _apply_color_blend(texture, _DEFAULT_COLOR)


def get_item_texture(item):
    handle_item = item.get("零件") if item.get("零件") is not None else None
    coating_item = item.get("镀层") if item.get("镀层") is not None else None
    key = (item["shape"], item["material"],
           str(handle_item["material"]) if handle_item else "",
           str(coating_item["material"]) if coating_item else "")
    if key in _CACHE:
        return _CACHE[key]

    texture = get_texture(item["shape"], item["material"])
    texture = texture.copy()

    if handle_item:
        if item["shape"] == "剑型":
            raw = _load_overlay_raw("剑柄")
            colored = _color_texture(raw, handle_item["material"])
            texture.blit(colored, (0, 0))
        elif item["shape"] == "钝剑":
            raw = _load_overlay_raw("剑柄")
            colored = _color_texture(raw, handle_item["material"])
            texture.blit(colored, (0, 0))
        elif item["shape"] == "断剑":
            raw = _load_overlay_raw("断剑零件")
            colored = _color_texture(raw, handle_item["material"])
            texture.blit(colored, (0, 0))

    if coating_item:
        overlay_key = f"{item['shape']}镀层"
        raw = _load_overlay_raw(overlay_key)
        colored = _color_texture(raw, coating_item["material"])
        texture.blit(colored, (0, 0))

    _CACHE[key] = texture
    return texture
