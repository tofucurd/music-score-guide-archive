# 贝多芬第五交响曲

威廉 富特文格勒指挥柏林爱乐乐团，1954 年 5 月 23 日，柏林泰坦尼亚宫。音源为 Audite 21.403 收录的 RIAS 录音，见[发行资料](https://audite.de/media/file/00/06/86/Press-kit-Furtwaengler-LP-Box-audite-87101.pdf)。

这里保存曲谱同步定稿的乐谱、演奏时钟、排版、章节和重建代码。录音需自行准备。只看双层导航或重建两种封面，无需录音。

## 重建

在仓库根目录运行。使用 Python 3.14、Node.js 22 或更新版本、Chromium、FFmpeg 和 FFprobe。浏览器不在默认位置时设置环境变量 `SCORE_SYNC_CHROME`。完整视频使用 NVIDIA NVENC 编码，要求支持 HEVC 4:4:4 10 位。恢复数据和导出封面不需要 NVENC。

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python archive.py show-inputs beethoven5
python archive.py restore beethoven5
python archive.py covers beethoven5
```

将对应发行的四轨 48 kHz、24 位、双声道 FLAC 按乐章命名为 `RIAS1954-m1.flac` 至 `RIAS1954-m4.flac`，放在下方命令所指的外部目录或其 `materials/audio/` 子目录。先对每轨解码为交错、有符号小端 32 位 PCM，核对采样数和 SHA-256，修改标签不会影响校验。发行版和轨道切点必须匹配[音源清单](sources.json)。

```bash
python archive.py prepare-audio beethoven5 --sources /path/to/recordings
python archive.py render beethoven5 --workers 5
```

工作区为 `workspaces/beethoven5/`。恢复时会保留本地改动，遇到内容冲突则停止。成片写到工作区的 `output/贝多芬第五交响曲.mov`，封面写到 `output/covers/`，包含 16:9 和 4:3 的 SVG、PNG 和 JPEG。渲染可用 1 至 7 路，默认 1 路。中断后按相同命令续跑，只有输入和视频指纹同时吻合的分块才会复用。

## 定稿中的时间与画面

- 第一、第二乐章各有独立的录音时钟。第三、第四乐章共用一套 23 行总谱，录音原样连续拼接。第四乐章起奏比第四轨文件起点晚 23,088 个采样，章节从实际起奏标记切换，画面连续滚动。
- 片头从同一录音取 2.65 秒底噪，声部先纵向展开，首个起音位于 2.74 秒。谱面按实际记谱范围收紧行距，限制最大谱表高度并协调声部名。双簧管华彩维持景别和其他声部的可见度。
- [双层导航表](navigation/双层导航.csv)保留 19 个上层段落、86 个下层段落。曲式分界与不同分析的取舍见[第一、第二乐章](research/form-12.md)和[第三、第四乐章](research/form-34.md)。[章节](navigation/chapters.json)以音频采样为准。
- [定稿记录](delivery-record.json)保留 3840×2160、60 帧每秒、124,648 帧的分块计划。前 173 块各 12 秒，最后一块 88 帧。音频只编码一次，使用 24 位 ALAC，分块不补音频静默。

## 复现范围

[冻结快照清单](inventory.json)覆盖已经用于制作的谱面、几何、对齐点、声部标识和结构数据。外部 MusicXML 链接仅用于说明来源，无需下载或重新刻谱。渲染代码随本项目固定，通用工具见 [score-sync-video v1.3.0](https://github.com/tofucurd/score-sync-video/releases/tag/v1.3.0)。

在独立工作区验证过快照恢复、两种封面导出和无损母带的 PCM 指纹。174 个分块重建的逐帧播放状态均与定稿渲染输入一致。此次归档没有重新编码全片。浏览器、字体渲染器、编码器与显卡驱动的差异可能改变输出文件的字节。
