# 曲谱同步最终工程存档

保存九个已经交付项目的最终工程状态。只收录实际采用的代码、冻结曲谱几何、录音时间映射、声部与材料配置、唱词排版和封面配方；不收录废弃方案、预览、渲染分块或最终媒体。

| 项目 | 录音 | 归档状态 |
|---|---|---|
| [贝多芬第三交响曲《英雄》](projects/beethoven3/README.md) | Wilhelm Furtwängler / Wiener Philharmoniker，1944 年 12 月，Pristine PASC488 | 四乐章定稿，双层导航、终乐章逐音染色与两种封面。已核对全片画面状态、无损音轨和封面 |
| [贝多芬第五交响曲](projects/beethoven5/README.md) | Wilhelm Furtwängler / Berliner Philharmoniker，1954-05-23，RIAS | 四乐章定稿，三四乐章连续滚动，含双层导航、按谱面收紧行距和两种封面。已核对逐帧状态和音频采样 |
| [贝多芬第七交响曲](projects/beethoven7/README.md) | Teodor Currentzis / musicAeterna，2021 | 最终同步修订10；正式快照齐备，未重新执行复现 |
| [贝多芬第九交响曲](projects/beethoven9/README.md) | Klaus Tennstedt / London Philharmonic Orchestra & Choir，1992-10-08 | production04，25 Mbps上限；含最终谱号标签、唱词与最新封面姓名，未重新执行复现 |
| [马勒第九交响曲](projects/mahler9/README.md) | Bruno Walter / Columbia Symphony Orchestra | 最终源码与可恢复数据；**最终配色映射存在已知缺口，不能完整精确复现** |
| [马九第四乐章导赏版](projects/mahler9-mvt4-illustration/README.md) | Bruno Walter / Columbia Symphony Orchestra | production-04；最终导赏、连线、标签、染色、对照谱例及双比例封面配置，未执行重建测试 |
| [贝多芬大赋格 Op.133](projects/beethoven-grosse-fuge/README.md) | Hollywood String Quartet，1957 / PACM082 | 最终长连线修订04、封面04；完整冻结帧与染色/对齐配置，未执行重建测试 |
| [贝多芬第九交响曲第一乐章速度移植](projects/recording-transplant/beethoven9-m1/README.md) | 声音来自滕斯泰特 1992，时间参考为富特文格勒 1942，Pristine PASC 250 | 共同粗钟＋02（学习型声学匹配＋全曲单调解码）。含一次变速、全曲速度图和双人肖像封面配方 |
| [贝多芬第九交响曲第四乐章速度移植](projects/recording-transplant/beethoven9-m4/README.md) | 滕斯泰特 1992 的录音，富特文格勒 1942 的演绎提供时间参考 | 15 全乐章多尺度声学对齐＋谱面音序复核＋乐句脉动约束（Rubber Band R3）＋打击乐分声部调整。含全曲速度图、双层导航与两种画幅的定稿封面配方 |

未完成的马勒第二交响曲不在本仓库。

## 素材与结果的边界

音频仅保留公开音乐标签、文件 SHA-256、采样规格、裁切配方和样本章节。录音、原始PDF、成片、PNG/JPG封面、缓存及私有机器配置不随仓库分发。使用者需要自行持有 `sources.json` 指定的相同录音。各项目所需的轨道切点和校验方式见项目说明。贝三、贝五采用解码后的 PCM 指纹，不依赖标签和封面。

大体积的最终曲谱数据采用标准 gzip 保存，恢复时解压到独立的 `workspaces/`。这些是冻结的制作输入，不是播放用的媒体产物。恢复后直接使用已校准的时钟和原生谱面；不要重新对齐或重新刻谱覆盖它们。

[贝三](projects/beethoven3/README.md)和[贝五](projects/beethoven5/README.md)分别记录了独立重建检查的范围。早期曲谱同步项目归档时只做文件选择、压缩、静态依赖梳理和隐私检查，**没有执行恢复、对齐、渲染或端到端复现测试**。贝七、贝九的快照齐备不等于本次已验证可运行；新加入的第四乐章导赏版也只做归档与隐私检查，未测试重建。具体限制见各项目说明。即使画面、时钟和PCM相同，不同编解码器、GPU驱动或字体版本也可能产生不同的压缩文件哈希。

## 将来使用

两个速度移植工程使用各自的定稿时钟与音频处理配方。外部录音指纹、依赖与重建命令见[第一乐章](projects/recording-transplant/beethoven9-m1/README.md)和[第四乐章](projects/recording-transplant/beethoven9-m4/README.md)。

需要 Python 3.14、Node.js、FFmpeg/FFprobe、Chromium和 `requirements.txt` 中的依赖。项目的原工具版本写在对应环境记录中；`SCORE_SYNC_CHROME` 可指定浏览器。贝三、贝五、贝九、马九第四乐章导赏版及大赋格正式编码需要支持 HEVC 10bit 4:4:4 的 NVIDIA NVENC，不能静默改成420。

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt

python archive.py show-inputs beethoven3
python archive.py restore beethoven3
python projects/beethoven3/check_materials.py
python projects/beethoven3/check_frames.py
python archive.py covers beethoven3
python archive.py prepare-audio beethoven3 --sources /path/to/recordings
python archive.py render beethoven3 --workers 7

python archive.py show-inputs beethoven5
python archive.py restore beethoven5
python archive.py covers beethoven5
python archive.py prepare-audio beethoven5 --sources /path/to/recordings
python archive.py render beethoven5 --workers 5

python archive.py show-inputs beethoven7
python archive.py restore beethoven7
python archive.py prepare-audio beethoven7 --sources /path/to/external-source-root
python archive.py render beethoven7
python archive.py covers beethoven7

python archive.py show-inputs beethoven9
python archive.py restore beethoven9
python archive.py prepare-audio beethoven9 --sources /path/to/external-source-root
python archive.py render beethoven9
python archive.py covers beethoven9

python archive.py restore mahler9-mvt4-illustration
python archive.py prepare-audio mahler9-mvt4-illustration --sources /path/to/external-source-root
python archive.py render mahler9-mvt4-illustration --workers 5
python archive.py covers mahler9-mvt4-illustration

python archive.py restore beethoven-grosse-fuge
python archive.py prepare-audio beethoven-grosse-fuge --sources /path/to/external-source-root
python archive.py render beethoven-grosse-fuge --workers 5
python archive.py covers beethoven-grosse-fuge
```

`--sources` 所指目录应包含清单中以 `materials/` 开头的相对路径。例如贝九的第一轨位于该目录下的 `materials/audio/m1.flac`。音频准备只解码和应用既定裁切，保留冻结谱面与时钟；输出位于 `workspaces/<project>/output/`。封面只需恢复快照，不必先准备音频。

公共入口以全量重渲替代旧项目的增量分块拼接，避免依赖未分发的历史chunks。早期项目未执行全量重渲。原马九全曲项目因明确缺失最终映射，公共入口拒绝直接渲染；其原最终代码、恢复入口和缺口文件见项目目录。大赋格额外保存已交付的绝对帧状态与2.2秒底噪前导配方，完整重渲197个五秒任务；本次同样只整理、不测试重建。

## 目录

- `projects/`：九个最终工程的精简快照与外部素材清单。
- `vendor/score-sync-video/`：冻结的公共逐帧、导航、音频封装与封面代码，以及带OFL许可的思源宋体；不包含旧实验或对齐候选缓存。
- `archive.py`：显式恢复、音频准备、渲染和封面入口，导入时不会自动渲染。
- `MANIFEST.sha256`：本次公开归档文件指纹，不是端到端复现结果。
- `PRIVACY.md`：公开范围和隐私处理说明。

通用算法及远端队列另维护在 [score-sync-video](https://github.com/tofucurd/score-sync-video)。本仓库固定工程快照，不随skill升级自动重算时间映射。

代码与原创文档采用MIT；字体、刻谱字形及源谱数据保留各自许可，见 [第三方说明](THIRD_PARTY_NOTICES.md)。
