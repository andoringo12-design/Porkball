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
    head = make_anatomy_part("头颅", "血肉", 0.2)
    brain = make_anatomy_part("脑组织", "脂肪", 0.05)
    brain["_hidden"] = True
    head.setdefault("器官", []).append(brain)
    piece.anatomy.append(head)
    torso = make_anatomy_part("躯干", "血肉", 0.4)
    gut = make_anatomy_part("消化系统", "血肉", 0.2)
    gut["_hidden"] = True
    torso.setdefault("器官", []).append(gut)
    piece.anatomy.append(torso)
    piece.anatomy.append(make_anatomy_part("操作肢体", "血肉", 0.2))
    piece.anatomy.append(make_anatomy_part("操作肢体", "血肉", 0.2))
    piece.anatomy.append(make_anatomy_part("移动肢体", "血肉", 0.3))
    piece.anatomy.append(make_anatomy_part("移动肢体", "血肉", 0.3))
    piece._scale_anatomy()
    world.entities.append(piece)
    return piece
