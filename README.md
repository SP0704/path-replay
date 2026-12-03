# Local Vector Replay

在本机把 PNG 或 JPEG 描摹成 SVG，按需输出可编辑 PPTX，或在 Adobe Illustrator 中用光标逐段描轮廓。Illustrator 回放从白板开始，全部轮廓完成后才统一上色，最后保存可编辑的 AI 文件。

核心处理无需 API Key，也不上传图片。首次安装依赖需要网络。PowerPoint 和 Illustrator 是可选的商业桌面软件。

## 快速开始

在仓库根目录打开 PowerShell。基本矢量化使用 Python 3.12。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe local_vector.py input.png out/trace
```

输出为 `out/trace/drawing.svg`。可用 Inkscape 打开并编辑节点。每个任务使用新输出目录。若轮廓出现细碎噪声，可调高 `--filter-speckle` 后对照原图。

## 导出可编辑 PowerPoint

单独安装 [PPT Master](https://github.com/hugohe3/ppt-master) 及其依赖。本项目使用其 Quick Generate 导出器，验证基线为 **6.7.2**。若已安装到默认 Codex 技能目录，可省略 `--ppt-master-scripts`。

```powershell
.\.venv\Scripts\python.exe local_vector.py examples/demo.svg out/ppt --pptx `
  --ppt-master-scripts C:/path/to/ppt-master/scripts
```

可输入位图或含独立路径的 SVG。输出中的自由曲线可单独编辑。位图中的文字随图形描摹成轮廓。当前 PPTX 命令生成静态可编辑稿。

## 在 Illustrator 中实时回放

需要 Windows 桌面 Illustrator、Windows PowerShell 5.1 和 Python Launcher。实测版本为 **Illustrator 2021（25.0）**。回放后端来自 [Cell 的 cell_su7](https://github.com/yrui-cmd/Cell/tree/d2984a3c5526119d33d5816495da2326670fd3eb/skills/cell_su7)，兼容基线为链接中的提交。请安装依赖到 Cell 启动器使用的 **同一个** `py -3` 环境。

```powershell
py -3 -m pip install -r requirements-illustrator.txt
py -3 illustrator_replay.py examples/demo.svg out/illustrator `
  --cell-scripts C:/path/to/Cell/skills/cell_su7/scripts
```

已安装 Cell 到默认 Codex 技能目录时，可省略 `--cell-scripts`。命令会新建 Illustrator 画板，使用本地 SVG 回放并生成 `drawing.ai` 和 `preview.png`。播放期间请保持新画板在前台。脚本在临时目录适配 Cell 运行时，安装的 Cell 文件保留原样。复杂图的用时会随路径数量、复杂度和 Illustrator 的重绘速度变化。

## 可选预处理

- **LaMa 修补**。在独立环境中安装 [IOPaint](https://www.iopaint.com/install) 并下载 LaMa 模型。实测 Python 3.9、IOPaint 1.6.0、PyTorch 2.5.1 CPU、torchvision 0.20.1 CPU、transformers 4.44.2、accelerate 0.34.2、NumPy 1.26.4 和 OpenCV 4.11.0.86。传入同尺寸黑白遮罩，白色表示修补区域。
- **2 倍超分**。解压 [Real-ESRGAN NCNN Vulkan Windows 便携版](https://github.com/xinntao/Real-ESRGAN/releases/tag/v0.2.5.0)，保留可执行文件旁的 `models` 目录。需要支持 Vulkan 的 GPU。超分会估补细节，科研图中的文字、标尺和几何应与原图核对。

IOPaint 的一个可复现安装方式如下。首次下载模型后，可复用同一模型目录。

```powershell
py -3.9 -m venv .venv-iopaint
.\.venv-iopaint\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.5.1 torchvision==0.20.1
.\.venv-iopaint\Scripts\python.exe -m pip install iopaint==1.6.0 transformers==4.44.2 accelerate==0.34.2 numpy==1.26.4 opencv-python==4.11.0.86
.\.venv-iopaint\Scripts\iopaint.exe download --model lama --model-dir .local-models
```

```powershell
.\.venv\Scripts\python.exe local_vector.py input.png out/full `
  --mask mask.png --iopaint ./.venv-iopaint/Scripts/iopaint.exe --model-dir .local-models `
  --upscale C:/path/to/realesrgan-ncnn-vulkan.exe
```

## 第三方组件

本仓库只包含流程代码和自绘示例。VTracer、Pillow、python-pptx、IOPaint、Real-ESRGAN、PPT Master 和 Cell 分别由各自上游分发，适用各自的许可证。用户图片、测试成品、Office 文件、模型权重与本机虚拟环境不纳入发布。

## 许可证

本项目按 [MIT](LICENSE) 许可证发布。
