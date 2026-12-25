# VoCut · 让讲稿变成可以翻的画面

把讲稿和选好的配图交给 Codex，拿回一份**能滚动阅读、能逐幕演示的网页**，再加一份可以继续改的稿子。适合视频随笔、知识解说和评论创作者试讲、看分镜、跟合作者对稿。

![VoCut 封面，谁敲响了石钟山？](examples/cover.png)

## 先看两份作品

点击下表里的网页，在 GitHub 文件页点 **Download raw file**。下载后用浏览器打开，不用连网，也不用安装播放器。

| 作品 | 可以试什么 | 可编辑稿 |
| --- | --- | --- |
| [谁敲响了石钟山？](examples/stone-bell.html) | 从一次敲石讲到一夜听水。看同一篇文章怎样排出对照、原话和两处并存的声音 | [五幕讲稿](skills/vocut/assets/stone-bell.md) |
| [评论何时换画面？](examples/visual-essay.html) | 看一篇剪辑手记怎样引用上面的画面。点图，再点「原始尺寸」看细节 | [四幕讲稿](examples/visual-essay.md)和[配图](examples/media) |

从封面往下滚，或用「目录」跳到任意一幕。点「演示」后，用屏幕底部的箭头或键盘左右键翻页。按 Esc 回到当前段落。长段落仍可上下滚动。

## 在 Codex 里安装

把这句话发给 Codex 即可。

```text
请用 $skill-installer 安装 https://github.com/akiliu38843-home/vocut-skill/tree/main/skills/vocut
```

安装完成后，在下一次对话里输入 `$vocut`。如果列表里还没有，重启 Codex。也可以[下载仓库 ZIP](https://github.com/akiliu38843-home/vocut-skill/archive/refs/heads/main.zip)，解压后把 **skills/vocut 整个文件夹** 放到 `~/.codex/skills/`，自定义过 `CODEX_HOME` 则放到它的 `skills/` 下。已有同名文件夹时先备份自己的修改。

## 用自己的稿子试一次

把素材放进当前项目，或者在对话里贴出讲稿。比如这样说。

```text
$vocut 用「讲稿.md」和「配图」文件夹做一份滚动随笔。
保留我的观点和反例，把两种说法并排放，引用旁边写出处。
给我能双击打开的网页和可继续改的稿子。
```

手头没稿也可以说「$vocut 用自带的石钟山示例做一份给我试讲」。想改某一幕，直接说「第二幕换成我刚放进配图目录的照片，保留原来的讲述，另存一版」。

**分享时只发 HTML 文件。** 文字、样式和图片已经装在里面。图片按原文件嵌入，可能带拍摄位置等信息，分享前请确认图片和图注都能公开。继续改稿时留好原稿和配图目录。

![同一座山，两种听法的对照页](examples/media/compare.png)

## 不用 Codex 也能排版

需要 Python 3.9 或更高版本。下载并解压仓库后，在仓库目录打开终端，运行下列任意一条。Windows 可把 `python3` 换成 `py -3`。

```sh
# 先做一份无图示例
python3 skills/vocut/scripts/vocut.py skills/vocut/assets/stone-bell.md -o output/demo.html

# 演示如何把截图一起装进网页
python3 skills/vocut/scripts/vocut.py examples/visual-essay.md --images examples/media -o output/photos.html

# 换成自己的稿件
python3 skills/vocut/scripts/vocut.py "讲稿.md" -o "作品.html"
```

命令行按已有段落排版。纯文本用空行分幕，首句放大。想亲自安排画面，用 `#` 写标题、`##` 分幕，每幕放正文和可选的画面提示。支持的是 [Markdown 子集](skills/vocut/references/manuscript.md)，表格和常规 Markdown 图片不会自动转换。

```text
# 谁敲响了石钟山？
白天，童子举斧，石头响了。

## 同一座山，两种听法
@对照 岸上的童子 | 举斧敲石 | 舟中的父子 | 乘舟听水
@出处 苏轼《石钟山记》第二段 | https://zh.wikisource.org/wiki/石鐘山記

月亮升起来，父子俩坐船靠近崖壁。这一次，没人动手。
```

| 遇到的情况 | 怎么办 |
| --- | --- |
| 想先检查再生成 | 加 `--check`。它检查稿件结构和图片文件头，不会核实史实或检测所有图片损坏 |
| 想保留上一版 | 用 `-o` 指定新名字。确认要覆盖已生成的网页时才加 `--force` |
| 找不到配图 | 用 `--images` 指向允许分享的目录，`@图` 和 `@封面` 里只写相对路径。支持 PNG、JPEG、WebP |
| 需要英文按钮 | 加 `--lang en`，正文语言保持原样 |

## 使用边界

- 分幕、提炼观点和校对用的是你当前的 Codex 模型，使用它需要相应的账号与服务。独立脚本只用 Python 标准库，生成和播放都无需额外的模型、密钥、网络字体或第三方服务。点开外部出处需要联网。
- 成品请用近年的 Chrome、Edge、Safari 或 Firefox 打开。聊天软件的文件预览可能禁用交互，请先保存到设备。本项目的自动浏览器检查使用 Chromium。
- 这一版交付 HTML 与讲稿。若需要自动配音、剪视频、生成 MP4 或 PPTX，请另行处理。原 [VoCut 视频工程](https://github.com/anzy-renlab-ai/vocut) 与这个 Skill 可独立使用。

## 验证与来源

`python3 -m unittest discover -s tests` 会在临时目录复制 Skill，重建两个示例，检查文件覆盖、输入报错和配图边界。可选浏览器回归需要 Node.js、Playwright 和 Chromium。安装后运行 `node tests/browser.cjs` 和 `node tests/browser.cjs examples/visual-essay.html`。可通过 `VOCUT_CHROME` 指向本地 Chrome，通过 `VOCUT_SHOTS` 指定截图目录。使用默认命名时，两个示例的截图请放到不同目录。

沿用 [VoCut 的排版与动效规范](https://github.com/anzy-renlab-ai/vocut/blob/237d9a72f8507f80a60f18d5c5895d64de464469/docs/research/methodology/00-design-charter.md)。第一份示例是对苏轼[《石钟山记》](https://zh.wikisource.org/wiki/石鐘山記)的个人解读，所引原句见原文第二段。封面版画由内置矢量图绘制，第二份示例使用第一份作品的实际截图。

[MIT 许可证](LICENSE)
