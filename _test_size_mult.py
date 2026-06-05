from game.shapes import SHAPES

missing = []
for sk, sv in SHAPES.items():
    for sn, sd in sv.get("slots", {}).items():
        if sn.startswith("骨") or sn == "镀层":
            if sd.get("size_mult") != 0:
                missing.append((sk, sn))

if missing:
    for sk, sn in missing:
        print(f"MISSING size_mult=0: {sk}.{sn}")
    print(f"\n{len(missing)} slots missing size_mult=0")
else:
    print(f"All bone/coating slots have size_mult=0")
    print("OK")
