# amazon-listing-kit

[English](README.md) · [中文](README.zh-CN.md)

<p align="center">
  <img src="docs/assets/hero.jpg" alt="晨光里，亚麻桌面上的日出釉马克杯" width="880">
</p>

检查并修复亚马逊主图，再以程序化方式渲染一整套 Listing 图片。它同时是一份 [Agent Skill](https://agentskills.io) 和一个 [MCP](https://modelcontextprotocol.io) 服务。不需要生成式模型的 API key，没有数据库，也不计费。

- **检查器** — 六条亚马逊主图规则：分辨率、正方形比例、格式 / 10 MB、纯白 **RGB 255, 255, 255**、商品占画面 **85%**，以及边缘。
- **修复器** — 把浅色或偏白的背景换成 RGB 255，重排到 2000×2000 画布，并返回一份新的检查报告。
- **Studio**（可选扩展）— 检查原图，用本地 ONNX 模型抠出商品，再合成主图、信息图、尺寸图、细节图、角度图、开箱图和对比图。生活场景图不在范围内。

## 视觉展示

日出釉马克杯就是下方[示例](#example)里的那件商品。这些画面对应一套 Listing 要排的图片位。主图是 2,000×2,000 的 JPEG，背景为 **RGB 255, 255, 255**，商品占画面 **88%** —— 这正是 `check_main_image` 要过的线，也是修复器瞄准的填充率。信息图复用了示例里的事实（釉色、容量、包装内容，以及实测尺寸）。生活场景只作参照：Studio 会跳过这一格，因为它需要生成式模型。

<table>
  <tr>
    <td align="center" width="33%">
      <img src="docs/assets/showcase-main.jpg" alt="主图：日出釉马克杯居中置于纯白背景" width="260"><br>
      <b>主图</b><br>RGB 255 · 2,000 px · 88% 填充
    </td>
    <td align="center" width="33%">
      <img src="docs/assets/showcase-portrait.jpg" alt="同一只日出釉马克杯的竖幅画面" width="220"><br>
      <b>竖幅</b><br>偏高的副图画幅
    </td>
    <td align="center" width="33%">
      <img src="docs/assets/showcase-infographic.jpg" alt="列出日出釉马克杯事实的信息图" width="260"><br>
      <b>信息图</b><br>用你提供的事实，不编文案
    </td>
  </tr>
  <tr>
    <td align="center">
      <img src="docs/assets/showcase-detail.jpg" alt="日出釉面与杯口的特写" width="260"><br>
      <b>细节</b><br>釉面与杯口
    </td>
    <td align="center">
      <img src="docs/assets/showcase-lifestyle.jpg" alt="木桌上盛着咖啡的日出釉马克杯" width="260"><br>
      <b>生活场景</b><br>仅作参照，不会被渲染
    </td>
    <td align="center">
      <img src="docs/assets/showcase-fit.jpg" alt="填充示意：虚线为画面的 85%，杯子为 88%" width="260"><br>
      <b>填充</b><br>虚线是画面的 85%
    </td>
  </tr>
</table>

## Skill

[`skills/amazon-listing-kit/SKILL.md`](skills/amazon-listing-kit/SKILL.md) 写给执行任务的 agent：收录与事实提取（这样排版槽位不会被凭空编造）、四个站点的合规矩阵、诊断 → 抠图 → 修复 → 渲染 → 上传前检查这五步流程，以及排错手册。逐槽位的文案预算和买家异议版式在 [`skills/amazon-listing-kit/references/amazon-slot-playbook.md`](skills/amazon-listing-kit/references/amazon-slot-playbook.md)，按需加载。

```bash
npx skills add blockCloth/amazon-listing-kit
```

## 安装

### MCP 服务（检查器 + 修复器）

```bash
uvx --from git+https://github.com/blockCloth/amazon-listing-kit amazon-listing-kit
```

### 带上 Studio 扩展（抠图 + 渲染 Listing 套图）

```bash
uvx --from 'amazon-listing-kit[studio] @ git+https://github.com/blockCloth/amazon-listing-kit' amazon-listing-kit
```

也可以从本地检出安装：

```bash
pip install -e .
pip install -e '.[studio]'   # 抠图 + Listing 套图
```

需要 Python 3.10 及以上。基础依赖是 `fastmcp`、`pillow` 和 `pydantic`。`[studio]` 扩展额外加入 `numpy` 和 `onnxruntime`。

把服务加到 MCP 客户端（Claude Desktop、Cursor 等）：

```json
{
  "mcpServers": {
    "amazon-listing-kit": {
      "command": "uvx",
      "args": [
        "--from",
        "amazon-listing-kit[studio] @ git+https://github.com/blockCloth/amazon-listing-kit",
        "amazon-listing-kit"
      ]
    }
  }
}
```

如果只需要 `check_main_image` 和 `fix_main_image`，从 `--from` 参数里去掉 `[studio]` 扩展。

## MCP 工具

| 工具 | 扩展 | 作用 |
|---|---|---|
| `check_main_image(image_path, platform="amazon")` | 基础 | 六项亚马逊主图检查报告（`pass` / `warn` / `fail`）。 |
| `fix_main_image(image_path, output_path, size=2000, target_fill=0.88)` | 基础 | 把背景刷白，重排到正方形画布，再检查一次。 |
| `inspect_and_cutout(image_path, output_path=None, model="isnet")` | `[studio]` | 检查分辨率 / 模糊 / 裁切，并用 ISNet 或 BiRefNet 写出 RGBA 抠图。 |
| `render_listing_set(cutout_path, output_dir, product_name, prefix="ASIN", slots=None, facts=None, platform="amazon")` | `[studio]` | 把 Listing 套图渲染成 `{prefix}.{code}.jpg`（或该平台的命名方式）。不需要 LLM key。 |

未安装扩展就调用 Studio 工具时，会抛出 `ImportError`，并提示安装 `amazon-listing-kit[studio]`。

第一次运行 `inspect_and_cutout` 会把 Apache-2.0 的 ISNet（约 180 MB）或 MIT 的 BiRefNet（约 220 MB）下载到 `~/.cache/amazon-listing-kit/models/`。用 `AMAZON_LISTING_KIT_MODEL_DIR` 可以改缓存目录，用 `AMAZON_LISTING_KIT_AUTO_DOWNLOAD=0` 可以关掉自动下载。

<a id="example"></a>

## 示例

```python
from amazon_listing_kit.check import check_main_image
from amazon_listing_kit.fix import fix_main_image

report = check_main_image("mug.jpg")
print(report["status"], report["checks"])

fixed = fix_main_image("mug.jpg", "mug.MAIN.jpg", size=2000)
print(fixed["check"]["status"], fixed["output_path"])
```

Studio（需要 `amazon-listing-kit[studio]`）：

```python
from amazon_listing_kit.studio.listing import inspect_and_cutout, render_listing_set

cut = inspect_and_cutout("mug.jpg", "mug-cutout.png", model="isnet")
result = render_listing_set(
    cut["output_path"],
    "out/",
    product_name="Sunrise Mug",
    prefix="B0EXAMPLE",
    facts={
        "sellingPoints": [
            {"title": "Hand-glazed ceramic", "detail": "Unique glaze on every mug"},
            {"title": "12 oz capacity", "detail": "Comfortable everyday size"},
        ],
        "dimensions": {"width": 4.7, "height": 3.3, "length": 3.5, "unit": "in"},
        "inBox": [{"label": "Ceramic mug", "quantity": 1}],
        "comparison": {
            "rows": [
                {"feature": "Hand-glazed finish", "ours": True, "others": False},
            ]
        },
    },
)
print(result["files"])
```

`render_listing_set` 也可以直接接收现成的 RGBA 抠图，所以手里已经有透明 PNG 时可以跳过 ONNX。

## 平台

亚马逊文件名为 `{prefix}.{code}.jpg`（MAIN、PT01、PT03、PT04、PT05、PT07、PT08）。Shopify 使用 `{prefix}-{index}.jpg`，画布 2048×2048。Etsy 使用 2000×2500（4:5）画布。eBay 使用 1600×1600，上限 12 MB。

## 字体

排版使用随包附带的 Inter Variable（SIL Open Font License）。首次排中日韩文字时，会从官方 `notofonts/noto-cjk` 仓库下载 Noto Sans SC 到 `~/.cache/amazon-listing-kit/fonts/`。详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## 许可证

[MIT](LICENSE)。
