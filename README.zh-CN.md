# Image Dedup Toolkit 图片查重工具

[English](README.md) · 简体中文

在本地相册中找出字节完全相同的文件，以及可能经过缩放或重新编码的图片。工具只读取图片、输出报告，不移动、删除或上传文件，也不建立图片缓存。

## 快速试用

在仓库根目录运行以下命令。需要 Python 3.10 及以上版本和兼容的 Pillow。

```sh
python -m pip install .
python -B -m examples.demo
```

检查本地图片时，把 `./photos` 换成你要扫描的文件夹。

```sh
python -B -m imgdedup ./photos
python -B -m imgdedup ./photos --json --max-distance 4
python -B -m imgdedup ./photos --exact-only
```

示例在内存中生成四张明信片。结果中，`card.png` 和 `copy.png` 完全相同，`card.png` 和缩小版 `small.png` 视觉相似。红色版本不会被列为相似图片。

## 如何看报告

- `images` 是成功解码的文件数。报告使用相对于扫描目录的路径。
- `exact` 按原始文件字节的 SHA-256 摘要分组。元数据的变化也可能改变摘要。同一文件的不同硬链接按不同路径计数。
- `similar` 从每个摘要组中选路径按字典序排在最前的文件作为代表，两两比较。工具按 EXIF 方向校正首帧，将透明区域合成到白底上。下列三项均通过才会列为相似。

| 字段 | 含义 | 默认上限 |
| --- | --- | ---: |
| `hash_distance` | 64 位水平方向差值哈希中不同的位数 | 8 |
| `mean_rgb_delta` | 8×8 色块各通道的平均绝对差，取值范围为 0 到 255 | 12 |
| `aspect_delta_pct` | 较大的宽高比除以较小的宽高比，减一后转为百分比 | 5% |

`--max-distance` 只调整哈希阈值，范围为 0 到 64。设为 0 仍可能匹配到内容不同的图片。A 与 B 相似、B 与 C 相似，无法推断 A 与 C 也相似，所以报告只列出通过检查的图片对。处理文件前请逐对核对。

`skipped` 列出跳过的路径和原因。退出码 **0** 表示完整扫描，**1** 表示部分条目跳过但仍有报告，**2** 表示参数或根目录无效。发现重复文件本身不会改变退出码。

## 范围和限制

- 递归扫描子目录和隐藏条目，按扩展名识别 PNG、JPEG（.jpg、.jpeg）、WebP、GIF、BMP、TIFF（.tif、.tiff）。忽略其他扩展名。具体解码能力取决于 Pillow。
- 根目录及其上级路径不能包含符号链接。目录内的符号链接会跳过并记录。应选择可信且扫描时保持稳定的目录。路径检查无法防止并发替换文件或目录。
- 单文件上限默认是 32 MiB 和 2400 万像素，可用 `--max-mib` 和 `--max-pixels` 调整。Pillow 可能有额外限制。两种模式都需要解码，峰值内存可能达到解码后图片大小的数倍。
- 视觉比较耗时随不同摘要数的平方增长。相似图片很多时，报告占用的内存也可能按平方增长。大目录可先用 `--exact-only` 跳过两两比较。
- 近似构图、纯色图和小字差异可能导致误判。裁剪、旋转或大幅调色可能导致漏判。视觉比较只看首帧，不进行色彩配置文件转换。

## Python 接口和测试

```python
from imgdedup import scan

report = scan("photos", max_distance=4)
for pair in report["similar"]:
    print(pair["a"], pair["b"], pair["mean_rgb_delta"])
```

处理内存中的图片时，用 `fingerprint(name, data)` 读取已编码的图片字节，再将名称互不重复的记录传给 `compare(records)`。调用方自行控制输入字节数，详见[示例](examples/demo.py)。

在仓库根目录运行 `python -B -m unittest discover -s tests -v` 可执行测试。

[MIT 许可证](LICENSE)
