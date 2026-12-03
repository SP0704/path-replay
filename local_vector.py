"""Trace a local raster image to SVG and optionally export native PowerPoint shapes."""

import argparse
from collections import Counter
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

from PIL import Image
import vtracer


def repair(image, mask, output, executable, model_dir):
    result = output / "repaired.png"
    with tempfile.TemporaryDirectory(prefix="local-inpaint-") as temporary:
        subprocess.run([str(executable), "run", "--model", "lama", "--device", "cpu",
                        "--image", str(image), "--mask", str(mask), "--output", temporary,
                        "--model-dir", str(model_dir)], check=True)
        shutil.copyfile(Path(temporary) / f"{image.stem}.png", result)
    return result


def upscale(image, output, executable):
    result = output / "upscaled.png"
    with tempfile.TemporaryDirectory(prefix="local-upscale-") as temporary:
        rgb_input = Path(temporary) / "rgb.png"
        with Image.open(image) as bitmap:
            width, height = bitmap.size
            alpha = bitmap.convert("RGBA").getchannel("A") if bitmap.has_transparency_data else None
            bitmap.convert("RGB").save(rgb_input)
        run = subprocess.run([str(executable), "-i", str(rgb_input), "-o", str(result),
                              "-m", str(executable.parent / "models"), "-n", "realesr-animevideov3",
                              "-s", "2", "-t", "64", "-j", "1:1:1"],
                             check=True, capture_output=True, text=True)
    if "failed" in run.stderr.lower():
        raise RuntimeError(run.stderr)
    with Image.open(result) as bitmap:
        if bitmap.size != (2 * width, 2 * height):
            raise RuntimeError("Upscaling did not produce a valid 2x image")
        if alpha is not None:
            restored = bitmap.convert("RGBA")
            restored.putalpha(alpha.resize(bitmap.size, Image.Resampling.LANCZOS))
            restored.save(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="Raster image or an existing SVG")
    parser.add_argument("output", type=Path, help="New output directory")
    parser.add_argument("--pptx", action="store_true")
    parser.add_argument("--mask", type=Path, help="Run LaMa repair with this white-on-black mask")
    parser.add_argument("--iopaint", type=Path, help="Path to iopaint.exe")
    parser.add_argument("--model-dir", type=Path, help="IOPaint model cache directory")
    parser.add_argument("--upscale", type=Path, metavar="REALESRGAN_EXE", help="Run local Real-ESRGAN at 2x")
    parser.add_argument("--ppt-master-scripts", type=Path,
                        default=Path.home() / ".codex/skills/ppt-master/scripts")
    parser.add_argument("--filter-speckle", type=int, default=4)
    args = parser.parse_args()
    image = args.image.resolve(strict=True)
    is_svg = image.suffix.lower() == ".svg"
    if is_svg and (args.mask or args.upscale):
        parser.error("Masking and upscaling require a raster input")
    output = args.output.resolve()
    scripts = args.ppt_master_scripts.resolve()
    if args.pptx and not all((scripts / name).is_file()
                            for name in ("svg_to_pptx.py", "svg_quality_checker.py")):
        parser.error("PPTX export requires the PPT Master scripts directory")
    if args.mask and not (args.iopaint and args.model_dir):
        parser.error("--mask requires --iopaint and --model-dir")
    if args.upscale and not args.upscale.is_file():
        parser.error("--upscale must point to the Real-ESRGAN executable")
    output.mkdir(parents=True)
    svg = output / "drawing.svg"
    if is_svg:
        shutil.copyfile(image, svg)
        root = ET.parse(svg).getroot()
    else:
        if args.mask:
            image = repair(image, args.mask.resolve(strict=True), output,
                           args.iopaint.resolve(strict=True), args.model_dir.resolve())
        if args.upscale:
            image = upscale(image, output, args.upscale.resolve(strict=True))
        with Image.open(image) as bitmap:
            width, height = bitmap.size
        settings = vtracer.Config(filter_speckle=args.filter_speckle)
        vtracer.convert_file(str(image), str(svg), settings)
        tree = ET.parse(svg)
        root = tree.getroot()
        root.set("viewBox", f"0 0 {width} {height}")
        ET.register_namespace("", "http://www.w3.org/2000/svg")
        tree.write(svg, encoding="utf-8", xml_declaration=True)
    paths = sum(node.tag.endswith("}path") for node in root.iter())
    if not paths:
        raise RuntimeError("Tracing produced no paths")
    print(f"SVG: {svg} ({paths} paths)", flush=True)
    if not args.pptx:
        return
    from pptx import Presentation

    with tempfile.TemporaryDirectory(prefix="local-ppt-") as temporary:
        project = Path(temporary)
        pages = project / "svg_output"
        pages.mkdir()
        (pages / "01_drawing.svg").write_bytes(svg.read_bytes())
        subprocess.run([sys.executable, str(scripts / "svg_quality_checker.py"), str(project),
                        "--quick-generate", "--canonical-authoring", "--stage", "final", "--json"],
                       check=True, stdout=subprocess.DEVNULL)
        pptx = output / "drawing.pptx"
        subprocess.run([sys.executable, str(scripts / "svg_to_pptx.py"), str(project),
                        "--quick-generate", "--no-notes", "-o", str(pptx)], check=True)
    deck = Presentation(pptx)
    shapes = Counter(shape.shape_type.name for shape in deck.slides[0].shapes)
    if len(deck.slides) != 1 or shapes["PICTURE"] or not shapes["FREEFORM"]:
        raise RuntimeError(f"Expected one slide of native shapes, found {shapes}")
    print(f"PPTX: {pptx} ({shapes['FREEFORM']} editable freeforms)")


if __name__ == "__main__":
    main()
