"""Generate the original SDM application icon used by packaging."""

from pathlib import Path

from PIL import Image, ImageDraw


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    output = root / "assets" / "icons" / "sdm.ico"
    output.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGBA", (256, 256), "#5B5FEF")
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((8, 8, 248, 248), radius=56, fill="#5B5FEF")
    draw.polygon([(78, 45), (178, 45), (178, 135), (220, 135), (128, 224), (36, 135), (78, 135)], fill="white")
    image.save(output, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


if __name__ == "__main__":
    main()
