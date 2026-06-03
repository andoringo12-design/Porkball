import sys
import traceback
sys.path.insert(0, ".")

from game.engine import Engine


def main():
    engine = Engine()
    engine.run()
    engine.quit()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        with open("crash.log", "w", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        raise
