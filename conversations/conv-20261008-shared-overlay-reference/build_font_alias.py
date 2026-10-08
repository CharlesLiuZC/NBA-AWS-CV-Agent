"""Build a task-local Noto font alias matching the renderer's requested family."""

from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont


SOURCE = Path(r"C:\Windows\Fonts\NotoSansSC-VF.ttf")
TARGET = Path(__file__).resolve().parent / "fonts" / "NotoSansCJKSC-Alias.ttf"


def main() -> None:
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    font = instantiateVariableFont(TTFont(SOURCE), {"wght": 700}, inplace=True)
    names = font["name"]
    names.names = [record for record in names.names if record.nameID not in {1, 2, 3, 4, 6, 16, 17, 25}]
    values = {
        1: "Noto Sans CJK SC",
        2: "Bold",
        3: "Noto Sans CJK SC Bold task-local",
        4: "Noto Sans CJK SC Bold",
        6: "NotoSansCJKSC-Bold",
        16: "Noto Sans CJK SC",
        17: "Bold",
    }
    for name_id, value in values.items():
        names.setName(value, name_id, 3, 1, 0x409)
        names.setName(value, name_id, 3, 10, 0x409)
        names.setName(value, name_id, 1, 0, 0)
    font.save(TARGET)
    print(TARGET)


if __name__ == "__main__":
    main()
