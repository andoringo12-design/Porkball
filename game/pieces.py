from .entity import Piece
from .behavior import PlayerBehavior, RedSlimeBehavior, GreenSlimeBehavior
from .item import make_item, make_anatomy_part
import config


PIECE_TEMPLATES = {
    "Player": {
        "body_size": 3,
        "speed": config.PLAYER_SPEED,
        "color": config.COLOR_PLAYER,
        "max_wounds": 3,
        "mind": 5,
        "physique": 5,
        "strength": 5,
        "faction": "玩家",
        "behavior_cls": PlayerBehavior,
    },
    "RedSlime": {
        "body_size": 2,
        "speed": config.MONSTER_SPEED,
        "color": config.COLOR_MONSTER,
        "max_wounds": 1,
        "mind": 1,
        "physique": 3,
        "strength": 2,
        "faction": "中立",
        "behavior_cls": RedSlimeBehavior,
    },
    "GreenSlime": {
        "body_size": 1,
        "speed": config.GREEN_SPEED,
        "color": config.COLOR_GREEN,
        "max_wounds": 1,
        "mind": 1,
        "physique": 2,
        "strength": 1,
        "faction": "敌对",
        "behavior_cls": GreenSlimeBehavior,
    },
}


def spawn_piece(world, template_name, x, y):
    tpl = PIECE_TEMPLATES[template_name]
    piece = Piece(
        x, y,
        speed=tpl["speed"],
        name=template_name,
        color=tpl["color"],
        body_size=tpl["body_size"],
        max_wounds=tpl["max_wounds"],
        mind=tpl["mind"],
        physique=tpl["physique"],
        strength=tpl["strength"],
    )
    piece.behavior = tpl["behavior_cls"]()
    piece.faction = tpl["faction"]
    piece.anatomy.append(make_anatomy_part("操作肢体", "血肉", 0.2))
    piece.anatomy.append(make_anatomy_part("消化系统", "血肉", 0.2))
    piece.anatomy.append(make_anatomy_part("脑组织", "脂肪", 0.05))
    for p in piece.anatomy:
        if p["shape"] in ("消化系统", "脑组织"):
            p["_hidden"] = True
    piece._scale_anatomy()
    world.entities.append(piece)
    return piece
