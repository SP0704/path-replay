"""Replay a local SVG in a new Illustrator document, then fill and export it."""

import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile


def prepare_runtime(source, target):
    import fontTools

    shutil.copytree(source, target, dirs_exist_ok=True)
    font_tools = Path(fontTools.__file__).parent
    shutil.copytree(font_tools, target / "fontTools", dirs_exist_ok=True)
    launcher = target / "run_cell_lct.ps1"
    code = launcher.read_text(encoding="utf-8-sig")
    if "Illustrator.Application.30" not in code:
        raise RuntimeError("Unsupported Cell launcher revision. See README.")
    code = code.replace("Illustrator.Application.30", "Illustrator.Application")
    code = code.replace("[version]'30.0'", "[version]'25.0'").replace("Illustrator 2026 or newer", "Illustrator 2021 or newer")
    launcher.write_text(code, encoding="utf-8-sig")

    runtime = target / "cell_lct_trace.jsx"
    code = runtime.read_text(encoding="utf-8-sig")
    first = code.index("    var workers = [];")
    last = code.index("    if (created + skipped !== entries.length", first)
    code = code[:first] + FAST_PLAYBACK + code[last:]
    code = code.replace('"workers=" + maximumActive, "limit_cm_s=" + speed, "peak_cm_s=" + peakSpeed.toFixed(5),',
                        '"workers=" + maximumActive, "outline_ms=" + outlineMs, "color_ms=" + colorMs, "contours=" + completedContours,')
    runtime.write_text(code, encoding="utf-8")
    return launcher


FAST_PLAYBACK = r"""
    var workers = [], tasks = [], totalContours = 0, completedContours = 0;
    var ink = preview.groupItems.add();
    for (var e = 0; e < entries.length; e += 1) {
      if (entries[e].complete) continue;
      for (var c = 0; c < entries[e].outlines.length; c += 1) {
        tasks.push(entries[e].outlines[c]);
        totalContours += 1;
      }
    }
    for (var w = 0; w < WORKER_COUNT; w += 1) {
      var worker = setupCursor(preview, w);
      worker.task = null;
      workers.push(worker);
    }
    var inkColor = runtime.rgbColor([36, 40, 44]);
    var outlineStart = new Date().getTime(), next = 0;
    while (completedContours < totalContours) {
      if (stopFile.exists) throw new Error("TRACE_CANCELLED");
      var active = 0;
      for (var w = 0; w < workers.length; w += 1) {
        var worker = workers[w];
        if (worker.task === null) {
          if (next === tasks.length) {
            hide(worker);
            continue;
          }
          var outline = tasks[next++];
          var total = outline.distances[outline.distances.length - 1];
          var stroke = ink.pathItems.add();
          stroke.filled = false;
          stroke.stroked = true;
          stroke.strokeColor = inkColor;
          stroke.strokeWidth = 0.45;
          worker.task = {outline: outline, total: total, stroke: stroke, frame: 0,
                         frames: Math.max(2, Math.min(10, Math.ceil(total / 65)))};
          cursorAt(worker, map(outline.points[0]));
        } else {
          var task = worker.task, path = task.outline;
          var target = task.total * (++task.frame / task.frames);
          var low = 0, high = path.distances.length - 1;
          while (high - low > 1) {
            var middle = Math.floor((low + high) / 2);
            if (path.distances[middle] <= target) low = middle;
            else high = middle;
          }
          var span = path.distances[high] - path.distances[low];
          var fraction = span > 0 ? Math.max(0, Math.min(1, (target - path.distances[low]) / span)) : 0;
          var a = path.points[low], b = path.points[high];
          var tip = map([a[0] + (b[0]-a[0])*fraction, a[1] + (b[1]-a[1])*fraction]);
          var points = [], stride = Math.max(1, Math.ceil((low + 1) / 200));
          for (var p = 0; p <= low; p += stride) points.push(map(path.points[p]));
          points.push(tip);
          task.stroke.setEntirePath(points);
          cursorAt(worker, tip);
          if (task.frame === task.frames) {
            worker.task = null;
            completedContours += 1;
          }
        }
        active += 1;
      }
      maximumActive = Math.max(maximumActive, active);
      app.redraw();
      frameCount += 1;
    }
    for (var w = 0; w < workers.length; w += 1) hide(workers[w]);
    app.redraw();
    var outlineMs = new Date().getTime() - outlineStart;
    $.sleep(400);
    var colorStart = new Date().getTime();
    for (var i = 0; i < entries.length; i += 1) {
      if (!entries[i].complete) finishArtwork(entries[i]);
    }
    preview.remove();
    preview = null;
    app.redraw();
    var colorMs = new Date().getTime() - colorStart;
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("svg", type=Path)
    parser.add_argument("output", type=Path, help="New output directory")
    parser.add_argument("--cell-scripts", type=Path,
                        default=Path.home() / ".codex/skills/cell_su7/scripts")
    args = parser.parse_args()
    svg = args.svg.resolve(strict=True)
    if svg.suffix.lower() != ".svg":
        parser.error("Expected an SVG input")
    if not (args.cell_scripts / "run_cell_lct.ps1").is_file():
        parser.error("Provide the Cell cell_su7 scripts directory")
    if args.output.exists():
        parser.error("Choose a new output directory")

    import xml.etree.ElementTree as ET
    import win32com.client

    root = ET.parse(svg).getroot()
    if not root.tag.endswith("}svg") or not root.get("viewBox"):
        parser.error("Expected a namespaced SVG with a viewBox")
    _, _, width, height = map(float, root.get("viewBox").replace(",", " ").split())
    if not (width > 0 and height > 0):
        parser.error("The SVG viewBox must have positive dimensions")
    scale = min(1323 / width, 1000 / height)
    output = args.output.resolve()
    output.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="illustrator-fast-trace-") as temporary:
        workspace = Path(temporary)
        launcher = prepare_runtime(args.cell_scripts.resolve(), workspace / "scripts")
        app = win32com.client.Dispatch("Illustrator.Application")
        app.DoJavaScript(
            f"app.documents.add(DocumentColorSpace.RGB, {width * scale:.6f}, {height * scale:.6f}).name"
        )
        shell = win32com.client.Dispatch("WScript.Shell")
        shell.AppActivate("Adobe Illustrator")
        subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                        "-File", str(launcher), "-InputSvg", str(svg),
                        "-WorkDir", str(output / "work"), "-OutputAi", str(output / "drawing.ai"),
                        "-OutputPng", str(output / "preview.png"), "-Mode", "Trace",
                        "-MaxWidthFraction", "0.97", "-MaxHeightFraction", "0.97"],
                       check=True)


if __name__ == "__main__":
    main()
