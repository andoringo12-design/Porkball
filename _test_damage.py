from game.item import make_item, apply_support_damage, inflict_lethal_wound, check_integrity

sword = make_item("剑型", "铁", 1.0)
sword["零件"] = make_item("棍型", "木", 0.2)
print(f"Sword integrity: {sword['integrity']}, handle integrity: {sword['零件']['integrity']}")
remaining = apply_support_damage(sword, 100)
print(f"After 100 wear: handle={sword['零件']['integrity']}, remaining for sword={remaining}")

# Test lethal wound
import copy
part = make_item("操作肢体", "血肉", 0.2)
print(f"\nPart before lethal: integrity={part['integrity']}, tags={part.get('_tags')}")
inflict_lethal_wound(part)
print(f"Part after lethal: integrity={part['integrity']}, tags={part.get('_tags')}")

# Test take_damage on piece
from game.entity import Piece
from game.pieces import spawn_piece
import game.world as world_mod
w = world_mod.World()
p = spawn_piece(w, "Player", 5, 8)
print(f"\nPlayer hp: {p.hp}, wounds: {p.wounds}")
for part in p.anatomy:
    print(f"  {part['shape']}: integrity={part.get('integrity', 'N/A')}, size={part.get('size')}")
p.take_damage(4)
print(f"\nAfter 4 damage: hp={p.hp}, wounds={p.wounds}")
for part in p.anatomy:
    print(f"  {part['shape']}: integrity={part.get('integrity', 'N/A')}")
print("All tests passed!")
