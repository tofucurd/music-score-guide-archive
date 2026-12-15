# 贝多芬第三交响曲《英雄》

富特文格勒指挥维也纳爱乐乐团，1944 年 12 月 19 至 20 日录于维也纳。采用 [Pristine Audio PASC488](https://www.pristineclassical.com/products/pasc488) 第 2 至 5 轨的乌拉尼亚版修复录音。

本目录保存四个乐章的曲谱同步定稿。没有录音也能查阅导航、核对终乐章的每一处染色、重算全片画面状态并生成两种比例的封面。要重建有声影片，请自行准备同版录音。

## 阅读定稿

- [曲式与演出路线](research/form.md)说明原谱条目、传统小节号和实奏次序怎样对应，并列出曲式划分依据及不同解读。[演出小节](navigation/演出小节.csv)包含 2,092 个小节或拆分片段。[双层导航](navigation/双层导航.csv)列出 19 个上层段落与 96 个下层段落的起止位置。
- [来源记录](sources.json)固定了 OpenScore Orchestra 的四份谱源及录音的采样指纹。[版本处理](research/edition.json)记录反复路线与接续处的调整。[工程配置](project.json)和[快照清单](inventory.json)可直接恢复已采用的谱面、时钟、乐器名称、声部进退及字形位置。
- [终乐章对照表](materials/终乐章对照.csv)把 [Richard Atkinson 的分析视频](https://www.youtube.com/watch?v=8vZ1I122JNo)中的材料关系对应到本录音。303 条标注沿实际反复路线展开为 320 次出现。仅第四乐章采用这套材料标色，色值由本项目另定。见[逐音绑定](materials/终乐章逐音绑定.csv)和[颜色与起止范围](materials/cue-book.json)。
- [定稿记录](delivery-record.json)保存音轨、章节、画幅、帧数、分块与文件指纹。[章节时间](navigation/chapters.json)与[B站章节](navigation/B站章节.txt)可直接查阅。

## 从仓库根目录重建

使用 Python 3.14 和仓库根目录的依赖。生成封面还需 Node.js 22 或更新版本、Chromium 和 FFmpeg。可用 `SCORE_SYNC_CHROME` 指定浏览器。Linux 下请给 Chromium 选择可写且足够短的临时目录，避免超出 Unix 套接字路径长度。

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python archive.py show-inputs beethoven3
python archive.py restore beethoven3
python projects/beethoven3/check_materials.py
python projects/beethoven3/check_frames.py
python archive.py covers beethoven3
```

恢复操作只写入 `workspaces/beethoven3/`，遇到已改动的同名输入会停下。两种画幅都取第一乐章开头 12 小节，显示第一小提琴、中提琴和大提琴。左端括号和组内小节线按可见行重排，末尾保留完整的连线。输出的 SVG、PNG 与 JPG 位于 `workspaces/beethoven3/output/covers/`。

将四个原始 FLAC 文件依次命名为 `PASC488-m1.flac`、`PASC488-m2.flac`、`PASC488-m3.flac`、`PASC488-m4.flac`。放在传给 `--sources` 的目录或其 `materials/audio/` 子目录。每轨以 44,100 Hz、双声道、16 位小端交错 PCM 核对，文件标签和嵌入封面不影响匹配。

```sh
python archive.py prepare-audio beethoven3 --sources /path/to/recordings
python archive.py render beethoven3 --workers 7
```

渲染沿用 HEVC NVENC 4:4:4 10 位，需支持该格式的 NVIDIA 硬件和 FFmpeg。FFprobe 缺少 HEVC 解码器时，可用 `pip install av==17.1.0` 安装制作时使用的 PyAV 检查像素格式。可按显存和内存把并发数调至 1 至 7。全片分 636 个任务，通常每段 300 帧，末段 34 帧。中断后重跑会复用输入和输出指纹都相符的已完成片段。

输出为 `workspaces/beethoven3/output/贝多芬第三交响曲《英雄》.mov`。全片 3840×2160、60 帧每秒，共 190,534 帧。音轨只在开头补 98,490 个静音采样，以便声部纵向展开。四乐章原音依次连接，不在乐章间补空白。整轨 ALAC 解码后每声道 140,041,902 个采样。

## 可复核的范围

[染色检查](check_materials.py)从标注、事件与已保存的曲线端点重新计算 10 类材料的分配，核对 5,835 个有音高记号、441 个休止符、626 个区间和 1,188 条连线端点记录。19 条跨材料边界的连线按区间分色。复核针对制作数据的一致性，音乐分析的依据见上方曲式说明和对照表。

[逐帧检查](check_frames.py)按定稿分块逐一计算画面状态，对照[生产指纹](verification.json)。归档发布前在独立目录恢复了 45 份输入。全部 190,534 帧的状态、终乐章三项静态图层及无损音轨均匹配，两个画幅的 PNG 与定稿逐字节一致。另试编码了终乐章 60 帧，并核对成片章节。本次未重编码整部影片。不同驱动、字体和编码器版本可能改变媒体文件的字节。

[归档引擎](engine/)固定本期制作逻辑。其通用封面修复已纳入 [score-sync-video v1.3.1](https://github.com/tofucurd/score-sync-video/tree/v1.3.1)。重建本期无需另装该技能，也无需重新刻谱、重新对齐或下载参考片。
