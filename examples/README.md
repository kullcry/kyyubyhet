# 四份科研汇报成稿

建议先点表中题目在线查看 PDF，再根据需要取可编辑 PPTX。样例保留制作时的学术内容、校徽和引用，汇报人姓名已移除。引用图表和数据前请回查原始论文。新报告按自己的身份和课题填写封面。

| PDF 预览 | 页数 | 可以参考的组织方式 |
| --- | ---: | --- |
| [负极材料](preview/负极材料.pdf) | 15 | 多种材料分组比较，再从一种材料深入到界面问题 |
| [正极材料](preview/正极材料.pdf) | 21 | 按材料体系梳理结构、性能和改性策略 |
| [锂负极](preview/锂负极.pdf) | 16 | 连续多页讲一个机制，按原图和对照实验推进 |
| [电解液溶剂化结构与金属锂沉积](preview/电解液溶剂化结构与金属锂沉积.pdf) | 19 | 从文献证据过渡到研究问题和实验设计 |

## 获取可编辑的 PPTX

[下载汇报取稿页](https://github.com/kullcry/kyyubyhet/raw/refs/heads/main/examples/download.html)

1. 把上方的 `download.html` 保存到电脑，用浏览器打开。若看到代码，点 GitHub 文件页的 **Download raw file** 保存后打开。
2. 选择需要的汇报，点击 **下载 PPTX**。页面只从本仓库读取所选汇报，按顺序合并并做 SHA-256 校验，通过后保存一个完整的 PPTX。
3. 如果网络无法读取 GitHub 的原始文件，在[仓库首页](https://github.com/kullcry/kyyubyhet)选择 **Code → Download ZIP**。解压后打开 `examples/download.html`，展开“离线还原”，全选 `examples/parts` 中的文件，再点对应的下载按钮。所选文件留在本机。

因上传通道的单次大小限制，四份 PPTX 在 [parts](parts/) 中按原始字节分段存放。单个分段不能直接演示。对应顺序和完整文件校验值见 [index.json](index.json)。有文件访问能力的助手也可以按清单直接拼接，校验通过后再用作风格参考。PDF 是预览，字体或间距可能与 PowerPoint 略有差异。
