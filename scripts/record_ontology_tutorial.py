"""录制并制作「本体库怎么使用」真实操作教程。

脚本完成四件事：
1. 备份当前数据库到隔离工作副本，另起一个不会被用户访问的本地 Uvicorn；
2. 用 Edge TTS 生成中文旁白（按场景缓存，时长驱动录屏节奏）；
3. 用 Playwright 在 1722×996 视口真实操作：新建空白本体库 → 建类/关系/数据属性/
   个体/公理 → 保存、浏览、搜索、画布、设置、复制、导出、预览、导入、删除 →
   打开公共 SWM 智能体 → doc-review-loop 审阅、手工批注、删除重复批注、修订、
   双检交付、打开修订副本验收；
4. 把录屏裁到时间线、混入逐场景旁白、压制成 H.264/AAC MP4 并生成封面。

录屏时仅注入可见的鼠标指针/点击涟漪和章节字幕图层（pointer-events:none），
不修改业务页面的 DOM、状态或接口；所有实体和 Skill 会话均由真实界面操作产生。

用法（需要 edge-tts、playwright、chromium；ffmpeg 可选环境变量 FFMPEG_BIN）：
    python scripts/record_ontology_tutorial.py               # 正式录制 + 成片
    python scripts/record_ontology_tutorial.py --fast        # 快速走查，不生成成片
    python scripts/record_ontology_tutorial.py --audio-only  # 只生成/更新旁白
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import edge_tts
import httpx
import numpy as np
from playwright.sync_api import Locator, Page, sync_playwright


ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "data" / "_shots" / "ontology_tutorial_build"
AUDIO_DIR = WORK / "audio"
RAW_DIR = WORK / "raw"
DOWNLOADS = WORK / "downloads"
STATIC_VIDEO_DIR = ROOT / "app" / "static" / "video"
FINAL_MP4 = STATIC_VIDEO_DIR / "ontology-tutorial.mp4"
FINAL_POSTER = STATIC_VIDEO_DIR / "ontology-tutorial-poster.jpg"

VIDEO_WIDTH, VIDEO_HEIGHT = 1722, 996
SAMPLE_RATE = 24000
VOICE = "zh-CN-XiaoxiaoNeural"
RATE = "+8%"
PRE_ROLL = 0.18  # 场景开始后旁白稍作停顿再开口
POST_ROLL = 0.55  # 旁白结束后留一点画面消化时间

CHAPTERS = [
    ("01", "建库与总览"),
    ("02", "新建概念类"),
    ("03", "关系与数据属性"),
    ("04", "个体与保存"),
    ("05", "浏览检索与画布"),
    ("06", "公理与库设置"),
    ("07", "导出预览与导入"),
    ("08", "Skill 审阅批注"),
    ("09", "修订双检与交付"),
]

# 每一场的旁白同时就是视频底部字幕；操作在 Recorder.s_* 方法中逐步完成。
SCENES: list[tuple[str, str, str, str]] = [
    ("intro", "01", "欢迎使用 SWM 本体工作台。这个视频将从空白库开始，搭建「智慧图书馆借阅本体」，并用 doc-review-loop 完成审阅、修订和双检交付。", "s_intro"),
    ("overview", "01", "界面左侧是本体库和实体浏览器，中间是可拖拽的本体网络图与构建栏，右侧是节点编辑和公理编辑。", "s_overview"),
    ("create_fill", "01", "先点击「新建本体库」，选择从空白库开始，填写名称、前缀、命名空间和这个本体库的用途说明。", "s_create_fill"),
    ("create_done", "01", "点击创建，空白本体库就绪。现在可以从新建概念类开始，也可以随时导入已有 OWL 文件。", "s_create_done"),
    ("class_root", "02", "先点击构建栏的「新建概念类」，建立最顶层的「图书馆业务实体」，写清中文标签和定义。", "s_class_root"),
    ("class_branches", "02", "切到左侧实体浏览器，选中父类再新建。依次在根类下建立「图书馆资源」「读者」和「借阅记录」三条分支。", "s_class_branches"),
    ("class_resources", "02", "继续细化：在「图书馆资源」下新建「图书」和「期刊」两个子类。新建时自动挂到当前选中的父类下面。", "s_class_resources"),
    ("class_readers", "02", "在「读者」下新建「学生读者」和「教师读者」。", "s_class_readers"),
    ("class_loans", "02", "在「借阅记录」下新建「纸质借阅」和「电子借阅」。十个概念类形成了清晰的三层结构。", "s_class_loans"),
    ("relation_loan", "03", "接下来点击「新建关系」。对象属性连接两个概念类：定义域是起点，值域是终点。先创建「借出」：从图书馆资源指向借阅记录。", "s_relation_loan"),
    ("relation_patron", "03", "再创建「借阅人」：从借阅记录指向读者；以及它的逆关系「持有借阅记录」：从读者指回借阅记录。", "s_relation_patron"),
    ("relation_inverse", "03", "在右侧属性面板，为「借阅人」选择逆属性「持有借阅记录」，把「持有借阅记录」的逆属性设为「借阅人」，再勾选函数式特征，两条关系便双向互指。", "s_relation_inverse"),
    ("data_card", "03", "然后新建数据属性，为读者添加「读者证号」，值域选字符串，并设为函数式，保证一个读者只有一个证号。", "s_data_card"),
    ("data_other", "03", "再为图书添加函数式的「ISBN」，为借阅记录添加日期类型的「应还日期」。", "s_data_other"),
    ("individual_reader", "04", "属性齐备后创建个体。先新建「读者张三」，所属概念类选择「学生读者」。", "s_individual_reader"),
    ("assert_reader", "04", "在右侧个体编辑器里添加断言：读者证号是 S2026001，并持有借阅记录 LoanZhang。", "s_assert_reader"),
    ("individual_book", "04", "再创建图书个体《本体建模导论》，类型是图书，并添加 ISBN 断言。", "s_individual_book"),
    ("individual_loan", "04", "最后创建「张三的纸质借阅记录」，类型是纸质借阅，添加借阅人读者张三和应还日期断言。", "s_individual_loan"),
    ("save_all", "04", "内容完成后，点击右上角保存，或按 Ctrl+S。状态变为已保存，统计也更新为十个概念类、三个关系、三个数据属性和三个个体。", "s_save_all"),
    ("browse_types", "05", "切到实体浏览器，四个页签分别浏览概念类、关系、数据属性和个体。点击任意实体，右侧立即打开对应编辑器。", "s_browse_types"),
    ("browse_tree", "05", "概念类以父子树展示，点箭头可以折叠或展开；在搜索框输入「读者」，可以过滤当前类型的实体。", "s_browse_tree"),
    ("graph_search", "05", "网络图搜索更快捷：按 Ctrl+K，输入「张三」，用上下键选择或直接回车，画布就会自动居中、放大并高亮该节点。", "s_graph_search"),
    ("graph_toggle", "05", "画布上方可以开关个体节点、切换全部关系标签，也可以重新布局和适配画布。", "s_graph_toggle"),
    ("graph_move", "05", "在画布上滚动滚轮可以缩放，拖拽空白处可以平移，点击适配画布或双击即可复位。", "s_graph_move"),
    ("graph_fullscreen", "05", "点击右上角全屏按钮进入沉浸式查看，再点一次即可退出。", "s_graph_fullscreen"),
    ("axiom_add", "06", "切换到右侧公理编辑，能看到由实体字段自动推导的公理。点击新建公理，为图书和期刊声明不相交，并填写说明。", "s_axiom_add"),
    ("axiom_save_source", "06", "保存后，切换公理类型会实时更新 Manchester 预览。推导公理是只读的，点击编辑来源会回到对应的实体字段。", "s_axiom_save_source"),
    ("library_settings", "06", "通过右上角更多菜单进入本体库设置，把版本更新为 1.0.0 并保存。", "s_library_settings"),
    ("library_copy", "06", "新建本体库还支持复制当前库。我们创建一个临时副本，再从左侧垃圾桶删除，原库不受影响。", "s_library_copy"),
    ("export_formats", "07", "再来看互操作。打开顶部导出菜单，依次把本体导出为 RDF/XML、Turtle 和 JSON 三种格式。", "s_export_formats"),
    ("source_preview", "07", "也可以点左下角查看 OWL 源码，查看最近保存的 RDF/XML，再切到 Turtle 预览，最后关闭弹窗。", "s_source_preview"),
    ("import_owl", "07", "把刚导出的 Turtle 文件重新导入：点击导入，选择文件，格式会自动识别，目标为创建新库，再点开始导入。", "s_import_owl"),
    ("cleanup_import", "07", "新库导入成功，说明导出与导入可以往返。刷新列表，再删除这个临时导入库；原来的借阅本体保持不变。", "s_cleanup_import"),
    ("open_agent", "08", "现在选中刚制作的智慧图书馆借阅本体，打开右下角 SWM 智能体。技能已生效，快捷问题里的「查看本体库怎么使用」就是本视频的入口。", "s_open_agent"),
    ("review_start", "08", "点击第一个快捷问题，用 doc-review-loop 审阅当前本体。技能会读取已保存快照，渲染建模审阅稿，计算就绪度，并给出预检批注。", "s_review_start"),
    ("review_inspect", "08", "左栏呈现四段闭环和评分维度，审阅前建模就绪度是 94 分；右栏的预检发现，「借出」关系还没有声明逆属性。", "s_review_inspect"),
    ("review_annotate", "08", "先体验手工批注：点击「借出」段落左侧的加号，选择补充类型，写下请为借出关系补充逆属性，并建立双向互指。", "s_review_annotate"),
    ("review_dedup", "08", "右侧已经出现我的批注。预检建议更完整，我们删除这条重复草稿，保留预检授权。", "s_review_dedup"),
    ("review_types", "08", "批注类型有问题、修改、补充和提问四种；点击整篇意见还能对全文提要求。这里取消整篇草稿。", "s_review_types"),
    ("review_run", "09", "确认批注后，点击开始逐条修订与双检。技能只会修改批注授权的内容，逐条写入台账，并通过原脚本覆盖门禁和内容四项自检。", "s_review_run"),
    ("review_done", "09", "双检通过，交付了干净的修订副本 v1。建模就绪度从 94 提升到 96，新增一个逆属性并修正一条双向引用，原库没有被覆盖。", "s_review_done"),
    ("review_evidence", "09", "中间是改动对照，新增的逆属性与修改的 inverse 字段清晰可见；右栏台账给出每条批注的 before、after 和六项通过标记。", "s_review_evidence"),
    ("review_open", "09", "还可以切回审阅稿回看只读快照，批注已冻结；再切回改动对照，点击打开修订副本。", "s_review_open"),
    ("review_verify", "09", "修订副本里已经能看到新增的逆属性，并与「借出」双向互指。你刚才完成的，就是一次从零建模到 Skill 双检交付的完整闭环。", "s_review_verify"),
]


def log(message: str) -> None:
    print(f"[tutorial] {message}", flush=True)


def find_ffmpeg() -> str:
    candidates = [
        os.environ.get("FFMPEG_BIN", ""),
        shutil.which("ffmpeg") or "",
        r"C:\Program Files\PingAnLive\tools\ffmpeg.exe",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    raise RuntimeError("找不到 ffmpeg，请设置环境变量 FFMPEG_BIN")


FFMPEG = find_ffmpeg()


def probe_duration(path: Path) -> float:
    result = subprocess.run([FFMPEG, "-hide_banner", "-i", str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", result.stderr)
    if not match:
        raise RuntimeError(f"无法读取媒体时长：{path}\n{result.stderr[-800:]}")
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


# ---------------------------------------------------------------------------
# 录屏内的演示图层：鼠标指针、点击涟漪、章节 HUD、逐场字幕
# ---------------------------------------------------------------------------
OVERLAY_JS = r"""
(() => {
  'use strict';
  // 录屏专用：全屏用页面内全屏样式展示，确保字幕 HUD 仍可见；不改变应用状态。
  try {
    Element.prototype.requestFullscreen = function () {
      return Promise.reject(new Error('tutorial recording overlay'));
    };
  } catch (error) {}

  function setup() {
    if (document.getElementById('tut-hud')) return;
    const style = document.createElement('style');
    style.id = 'tut-hud-style';
    style.textContent = `
      #tut-hud, #tut-hud * { box-sizing: border-box; }
      #tut-hud { position: fixed; inset: 0; z-index: 2147483000; pointer-events: none;
        font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", sans-serif; color: #eefbff; }
      #tut-chapter { position: absolute; top: 10px; left: 50%; transform: translateX(-50%);
        display: inline-flex; align-items: center; gap: 10px; max-width: 780px; padding: 7px 18px 7px 9px;
        border: 1px solid rgba(103,232,249,.42); border-radius: 999px;
        background: linear-gradient(135deg, rgba(7,25,45,.94), rgba(12,20,46,.94));
        box-shadow: 0 10px 30px -12px rgba(0,0,0,.9), 0 0 26px -12px rgba(34,211,238,.9), 0 1px 0 rgba(255,255,255,.06) inset;
        backdrop-filter: blur(12px); white-space: nowrap; transition: opacity .18s ease; }
      #tut-chapter__no { display: inline-grid; place-items: center; min-width: 69px; height: 27px; padding: 0 12px;
        border-radius: 999px; background: linear-gradient(135deg, #22d3ee, #38bdf8 52%, #a78bfa);
        color: #04131f; font: 700 12px/1 Consolas, "Microsoft YaHei", monospace; letter-spacing: .09em; }
      #tut-chapter__title { color: #ecfbff; font-size: 17px; font-weight: 650; line-height: 1.35; letter-spacing: .055em;
        text-shadow: 0 1px 8px rgba(0,0,0,.7); }
      #tut-caption { position: absolute; left: 50%; bottom: 12px; transform: translateX(-50%);
        width: max-content; max-width: calc(100vw - 72px); padding: 10px 26px 11px; text-align: center;
        border: 1px solid rgba(103,232,249,.26); border-radius: 15px;
        background: linear-gradient(180deg, rgba(3,13,28,.94), rgba(1,7,18,.955));
        box-shadow: 0 12px 38px -10px rgba(0,0,0,.92), 0 0 26px -16px rgba(34,211,238,.9), 0 1px 0 rgba(255,255,255,.055) inset;
        backdrop-filter: blur(14px); }
      #tut-caption__meta { display: none; margin-bottom: 1px; color: #67e8f9; font: 600 10.5px/1.4 Consolas, "Microsoft YaHei", monospace;
        letter-spacing: .115em; text-align: left; }
      #tut-caption__text { color: #f2fcff; font-size: 21px; font-weight: 520; line-height: 1.5; letter-spacing: .015em;
        text-shadow: 0 1px 6px rgba(0,0,0,.75); }
      #tut-hud.is-fullscreen #tut-chapter, #tut-hud.is-rich #tut-chapter { opacity: 0; }
      #tut-hud.is-rich #tut-caption { bottom: 10px; max-width: calc(100vw - 96px); padding: 7px 22px 9px; border-color: rgba(167,139,250,.32); }
      #tut-hud.is-rich #tut-caption__meta { display: block; }
      #tut-hud.is-rich #tut-caption__text { font-size: 19.5px; line-height: 1.42; white-space: nowrap; }
      #tut-cursor { position: fixed; left: 0; top: 0; z-index: 2147483647; width: 30px; height: 32px; pointer-events: none;
        filter: drop-shadow(0 3px 4px rgba(0,0,0,.78)) drop-shadow(0 0 6px rgba(34,211,238,.65)); will-change: transform; }
      #tut-cursor svg { display: block; width: 27px; height: 30px; }
      #tut-cursor.is-down svg path { fill: #67e8f9; }
      .tut-ripple { position: fixed; z-index: 2147483646; width: 18px; height: 18px; border: 2px solid #67e8f9; border-radius: 50%;
        pointer-events: none; transform: translate(-50%, -50%); box-shadow: 0 0 14px rgba(34,211,238,.85);
        animation: tutRipple .52s cubic-bezier(.17,.67,.32,1.2) forwards; }
      @keyframes tutRipple { 0% { opacity: .95; transform: translate(-50%, -50%) scale(.55); }
        100% { opacity: 0; transform: translate(-50%, -50%) scale(3.1); } }
    `;
    document.head.appendChild(style);

    const hud = document.createElement('div');
    hud.id = 'tut-hud';
    hud.innerHTML = `
      <div id="tut-chapter"><span id="tut-chapter__no"></span><span id="tut-chapter__title"></span></div>
      <div id="tut-caption"><div id="tut-caption__meta"></div><div id="tut-caption__text"></div></div>
      <div id="tut-cursor"><svg viewBox="0 0 27 30" aria-hidden="true"><path d="M3 2.2 22.6 13.1l-8.3 1.7-4.8 8.4L3 2.2Z" fill="#f8feff" stroke="#0e7490" stroke-width="1.6" stroke-linejoin="round"/></svg></div>
    `;
    document.body.appendChild(hud);
    const cursor = document.getElementById('tut-cursor');
    document.addEventListener('mousemove', (event) => {
      cursor.style.transform = `translate3d(${event.clientX - 3}px, ${event.clientY - 2}px, 0)`;
    }, { passive: true });
    document.addEventListener('mousedown', (event) => {
      cursor.classList.add('is-down');
      const ripple = document.createElement('span');
      ripple.className = 'tut-ripple';
      ripple.style.left = `${event.clientX}px`;
      ripple.style.top = `${event.clientY}px`;
      hud.appendChild(ripple);
      window.setTimeout(() => ripple.remove(), 620);
    }, true);
    document.addEventListener('mouseup', () => cursor.classList.remove('is-down'), true);
    window.setInterval(() => {
      const rich = !!document.querySelector('#ga-panel.is-skill-rich');
      const fullscreen = !!document.querySelector('#graph-section.is-fullscreen');
      hud.classList.toggle('is-rich', rich);
      hud.classList.toggle('is-fullscreen', fullscreen);
    }, 100);
    window.__tutorialOverlay = {
      chapter(no, title) {
        document.getElementById('tut-chapter__no').textContent = no;
        document.getElementById('tut-chapter__title').textContent = title;
        document.getElementById('tut-caption__meta').textContent = `CHAPTER ${no}  ·  ${title}`;
      },
      caption(text) { document.getElementById('tut-caption__text').textContent = text; },
    };
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', setup, { once: true });
  else setup();
})();
"""


# ---------------------------------------------------------------------------
# 旁白：Edge TTS → 24 kHz 单声道 WAV；每场单独缓存
# ---------------------------------------------------------------------------
async def _synthesize_edge(text: str, target: Path) -> None:
    last_error: Exception | None = None
    for attempt in range(1, 5):
        try:
            communicate = edge_tts.Communicate(text, VOICE, rate=RATE, volume="+0%", pitch="+0Hz")
            await communicate.save(str(target))
            if target.exists() and target.stat().st_size > 1500:
                return
        except Exception as exc:  # noqa: BLE001 - 网络重试
            last_error = exc
        await asyncio.sleep(0.8 * attempt)
    raise RuntimeError(f"Edge TTS 生成失败：{text[:28]}… ({last_error})")


def generate_narration() -> list[float]:
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = AUDIO_DIR / "manifest.json"
    manifest: dict[str, Any] = {}
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf8"))
        except Exception:  # noqa: BLE001
            manifest = {}
    pending: list[tuple[str, str, Path]] = []
    for index, (scene_id, _chapter, text, _action) in enumerate(SCENES, 1):
        key = hashlib.sha1(f"{VOICE}|{RATE}|{text}".encode("utf8")).hexdigest()
        stem = f"{index:02d}_{scene_id}"
        mp3 = AUDIO_DIR / f"{stem}.mp3"
        wav = AUDIO_DIR / f"{stem}.wav"
        entry = manifest.get(scene_id) or {}
        if entry.get("key") == key and wav.exists():
            continue
        pending.append((scene_id, key, mp3))

    async def run() -> None:
        for scene_id, key, mp3 in pending:
            text = next(item[2] for item in SCENES if item[0] == scene_id)
            log(f"TTS · {scene_id}")
            await _synthesize_edge(text, mp3)
            manifest[scene_id] = {"key": key, "voice": VOICE, "rate": RATE}

    if pending:
        asyncio.run(run())

    durations: list[float] = []
    for index, (scene_id, _chapter, _text, _action) in enumerate(SCENES, 1):
        mp3 = AUDIO_DIR / f"{index:02d}_{scene_id}.mp3"
        wav = AUDIO_DIR / f"{index:02d}_{scene_id}.wav"
        if not wav.exists() or wav.stat().st_mtime < mp3.stat().st_mtime:
            subprocess.run(
                [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(mp3), "-ar", str(SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le", str(wav)],
                check=True,
            )
        with wave.open(str(wav), "rb") as reader:
            durations.append(reader.getnframes() / float(reader.getframerate()))
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf8")
    return durations


def build_narration_track(durations: list[float], starts: list[float], t_zero: float, timeline_duration: float) -> Path:
    total_samples = int(math.ceil((timeline_duration + 0.1) * SAMPLE_RATE))
    track = np.zeros(total_samples, dtype=np.float32)
    for index, (scene_id, _chapter, _text, _action) in enumerate(SCENES, 1):
        wav_path = AUDIO_DIR / f"{index:02d}_{scene_id}.wav"
        with wave.open(str(wav_path), "rb") as reader:
            raw = reader.readframes(reader.getnframes())
        samples = np.frombuffer(raw, dtype="<i2").astype(np.float32)
        start = int(round((starts[index - 1] - t_zero + PRE_ROLL) * SAMPLE_RATE))
        if start >= total_samples:
            continue
        end = min(total_samples, start + len(samples))
        track[start:end] += samples[: end - start]
    # 每个片段两端做 8 ms 淡入淡出，避免拼接处咔哒声。
    fade = int(SAMPLE_RATE * 0.008)
    for index, (scene_id, _chapter, _text, _action) in enumerate(SCENES, 1):
        wav_path = AUDIO_DIR / f"{index:02d}_{scene_id}.wav"
        with wave.open(str(wav_path), "rb") as reader:
            count = reader.getnframes()
        start = int(round((starts[index - 1] - t_zero + PRE_ROLL) * SAMPLE_RATE))
        if fade > 0 and count > fade * 2 and start >= 0 and start + count <= total_samples:
            ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
            track[start : start + fade] *= ramp
            track[start + count - fade : start + count] *= ramp[::-1]
    output = WORK / "narration_full.wav"
    with wave.open(str(output), "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(SAMPLE_RATE)
        writer.writeframes(np.clip(track, -32768, 32767).astype("<i2").tobytes())
    return output


def backup_database(target: Path) -> None:
    """用 SQLite 备份 API 取一致快照，保留模型配置但绝不触碰用户正在使用的库。"""
    target.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(str(target) + suffix)
        if candidate.exists():
            candidate.unlink()
    source = sqlite3.connect(ROOT / "data" / "swm.db")
    destination = sqlite3.connect(target)
    try:
        source.backup(destination)
    finally:
        destination.close()
        source.close()


class IsolatedServer:
    def __init__(self, port: int = 8016) -> None:
        self.port = port
        self.base_url = f"http://127.0.0.1:{port}"
        self.process: subprocess.Popen[str] | None = None
        self.log_file: Any = None

    def __enter__(self) -> "IsolatedServer":
        backup_database(WORK / "record.db")
        env = os.environ.copy()
        env["SWM_DB_PATH"] = str(WORK / "record.db")
        env["PYTHONUTF8"] = "1"
        self.log_file = open(WORK / "record_server.log", "w", encoding="utf8")
        self.process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(self.port), "--log-level", "warning"],
            cwd=str(ROOT),
            env=env,
            stdout=self.log_file,
            stderr=subprocess.STDOUT,
            text=True,
        )
        deadline = time.time() + 35
        while time.time() < deadline:
            if self.process.poll() is not None:
                break
            try:
                response = httpx.get(f"{self.base_url}/api/ontology/list", timeout=1.5)
                if response.status_code == 200:
                    meta = httpx.get(f"{self.base_url}/api/agent/meta", params={"path": "/module/swm-ontology"}, timeout=10).json()
                    log(f"隔离服务就绪：{self.base_url} · 模型 {meta.get('mode')} / {meta.get('model', {}).get('model')}")
                    if meta.get("mode") != "model":
                        raise RuntimeError("隔离库未处于模型模式；请确认 data/swm.db 已配置 DeepSeek Harness。")
                    return self
            except (httpx.HTTPError, ValueError):
                pass
            time.sleep(0.35)
        self.__exit__(None, None, None)
        raise RuntimeError(f"隔离录屏服务启动失败，请查看 {WORK / 'record_server.log'}")

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=6)
            except subprocess.TimeoutExpired:
                self.process.kill()
        if self.log_file:
            self.log_file.close()
            self.log_file = None


class Recorder:
    """同步 Playwright 驱动；所有点击/输入都是真实浏览器事件。"""

    def __init__(self, page: Page, base_url: str, durations: list[float], fast: bool = False) -> None:
        self.page = page
        self.base_url = base_url.rstrip("/")
        self.durations = durations
        self.fast = fast
        self.scale = 0.08 if fast else 1.0
        self.pointer = (VIDEO_WIDTH * 0.48, VIDEO_HEIGHT * 0.5)
        self.starts: list[float] = []
        self.ends: list[float] = []
        self.imported_id = ""
        self.run_result: dict[str, Any] = {}
        self.final_relation_id = "isLoanOf"
        self.page.set_default_timeout(30000)

    # ---- 鼠标、键盘与等待 -------------------------------------------------
    def wait(self, ms: float) -> None:
        self.page.wait_for_timeout(max(1, int(ms * self.scale)))

    def pause(self, ms: float) -> None:
        time.sleep(max(0.001, ms / 1000.0 * self.scale))

    def locate(self, target: str | Locator) -> Locator:
        loc = target if isinstance(target, Locator) else self.page.locator(target).first
        loc.wait_for(state="visible", timeout=30000)
        return loc

    def center(self, target: str | Locator | tuple[float, float], dx: float = 0, dy: float = 0) -> tuple[float, float]:
        if isinstance(target, tuple):
            return target[0] + dx, target[1] + dy
        loc = self.locate(target)
        try:
            loc.scroll_into_view_if_needed(timeout=4000)
        except Exception:  # noqa: BLE001 - fixed 元素无需滚动
            pass
        box = loc.bounding_box()
        if not box:
            raise RuntimeError(f"元素不可见：{target}")
        return box["x"] + box["width"] / 2 + dx, box["y"] + box["height"] / 2 + dy

    def move(self, target: str | Locator | tuple[float, float], *, duration: float = 360, dx: float = 0, dy: float = 0) -> None:
        x, y = self.center(target, dx, dy)
        sx, sy = self.pointer
        # 每次 mouse.move 都是一次 CDP 往返；按约 90–100ms 一段插值，轨迹连续且不拖慢节奏。
        steps = 1 if self.fast else max(3, min(8, int(duration / 90)))
        for i in range(1, steps + 1):
            t = i / steps
            ease = 1 - (1 - t) ** 3
            self.page.mouse.move(sx + (x - sx) * ease, sy + (y - sy) * ease)
            self.pause(duration / steps)
        self.pointer = (x, y)
        self.wait(90)

    def click(
        self,
        target: str | Locator | tuple[float, float],
        *,
        duration: float = 300,
        hold: float = 70,
        settle: float = 220,
        dx: float = 0,
        dy: float = 0,
        button: str = "left",
    ) -> None:
        self.move(target, duration=duration, dx=dx, dy=dy)
        self.pause(130)
        self.page.mouse.down(button=button)
        self.pause(hold)
        self.page.mouse.up(button=button)
        self.wait(settle)

    def type(self, target: str | Locator, text: str, *, delay: float = 18, clear: bool = True) -> None:
        loc = self.locate(target)
        try:
            self.move(loc, duration=170)
        except Exception:  # noqa: BLE001
            pass
        if clear:
            loc.fill("")
            self.wait(80)
        loc.press_sequentially(text, delay=max(1, int(delay * self.scale)))
        self.wait(140)

    def select(self, target: str | Locator, value: str) -> None:
        loc = self.locate(target)
        try:
            self.move(loc, duration=240)
        except Exception:  # noqa: BLE001
            pass
        loc.select_option(value=value)
        self.wait(260)

    def key(self, key: str, delay: float = 180) -> None:
        self.page.keyboard.press(key)
        self.wait(delay)

    def wheel(self, dx: float, dy: float) -> None:
        self.page.mouse.wheel(dx, dy)
        self.wait(260)

    def drag(self, start: tuple[float, float], end: tuple[float, float], *, duration: float = 520) -> None:
        self.move(start, duration=260)
        self.pause(100)
        self.page.mouse.down()
        steps = max(6, int(duration / 22))
        for i in range(1, steps + 1):
            t = i / steps
            self.page.mouse.move(start[0] + (end[0] - start[0]) * t, start[1] + (end[1] - start[1]) * t)
            self.pause(duration / steps)
        self.page.mouse.up()
        self.pointer = end
        self.wait(250)

    def modal_open(self, title: str | None = None) -> None:
        self.page.locator("#onto-modal").wait_for(state="visible", timeout=10000)
        if title:
            self.page.wait_for_function("t => document.querySelector('#modal-title')?.textContent.includes(t)", arg=title, timeout=10000)
        self.wait(200)

    def modal_closed(self) -> None:
        self.page.locator("#onto-modal").wait_for(state="hidden", timeout=15000)
        self.wait(250)

    def api(self, method: str, path: str, **kwargs: Any) -> Any:
        response = httpx.request(method, f"{self.base_url}{path}", timeout=30, **kwargs)
        response.raise_for_status()
        return response.json()

    def review_session(self) -> dict[str, Any]:
        status = self.api("GET", "/api/ontology/review/status", params={"ontology_id": "library"})
        latest = status.get("latest") or {}
        if not latest.get("id"):
            raise RuntimeError("当前没有审阅会话")
        return self.api("GET", f"/api/ontology/review/sessions/{latest['id']}")

    # ---- 实体创建快捷操作 -------------------------------------------------
    def _new_entity(self, action: str, ident: str, label: str, comment: str, *, after: Callable[[], None] | None = None) -> None:
        self.click(f'[data-action="{action}"]', duration=300)
        self.modal_open()
        self.type("#new-entity-id", ident, delay=24)
        self.type("#new-entity-label", label, delay=24)
        self.type("#new-entity-comment", comment, delay=9)
        if after:
            after()
        self.wait(220)
        self.click('[data-modal-primary]', duration=260)
        self.modal_closed()
        self.wait(450)

    def _new_class(self, ident: str, label: str, comment: str) -> None:
        self._new_entity("new-class", ident, label, comment)

    def _select_tree(self, ident: str) -> None:
        self.click(f'#entity-tree [data-select-id="{ident}"]', duration=280, settle=320)

    def _new_class_under(self, parent_id: str, ident: str, label: str, comment: str) -> None:
        self._select_tree(parent_id)
        self._new_class(ident, label, comment)

    def _new_object_property(self, ident: str, label: str, comment: str, domain: str, range_: str) -> None:
        def fill() -> None:
            self.select("#new-entity-domain", domain)
            self.select("#new-entity-range", range_)

        self._new_entity("new-object-property", ident, label, comment, after=fill)

    def _new_data_property(self, ident: str, label: str, comment: str, domain: str, range_: str, functional: bool) -> None:
        def fill() -> None:
            self.select("#new-entity-domain", domain)
            self.select("#new-entity-range", range_)
            if functional:
                self.click("label.onto-check:has(#new-entity-functional)", duration=240, settle=180)

        self._new_entity("new-data-property", ident, label, comment, after=fill)

    def _new_individual(self, ident: str, label: str, comment: str, type_id: str) -> None:
        def fill() -> None:
            self.select("#new-entity-types", type_id)

        self._new_entity("new-individual", ident, label, comment, after=fill)

    def _add_assertion(self, index: int, prop: str, value: str) -> None:
        self.click('#entity-editor [data-action="add-assertion"]', duration=260, settle=260)
        self.wait(220)
        self.select(f'#entity-editor [data-asi-index="{index}"][data-asi-field="property"]', prop)
        self.wait(220)
        self.type(f'#entity-editor [data-asi-index="{index}"][data-asi-field="value"]', value, delay=26)
        self.wait(220)

    def _wait_saved(self) -> None:
        self.page.wait_for_function("document.querySelector('#save-state')?.dataset.state === 'saved'", timeout=20000)
        self.wait(500)

    # ======================================================================
    # 01 · 建库与总览
    # ======================================================================
    def s_intro(self) -> None:
        self.move(".studio-side", dx=-30, dy=-40, duration=700)
        self.pause(900)
        self.move(".studio-graph", dx=40, dy=20, duration=700)
        self.pause(700)
        self.move(".studio-inspector", dx=20, dy=30, duration=600)
        self.pause(800)
        self.move(".studio-current", duration=500)
        self.pause(500)

    def s_overview(self) -> None:
        self.move(".studio-side", dx=-40, dy=50, duration=520)
        self.pause(650)
        self.move(".ga-orb", duration=500)
        self.pause(420)
        self.move(".studio-build-actions", duration=520)
        self.pause(600)
        self.move(".onto-graph__stage", duration=480)
        self.pause(500)
        self.move(".studio-inspector", dx=10, dy=-60, duration=520)
        self.pause(650)

    def s_create_fill(self) -> None:
        self.click(".studio-newlib[data-action='new-ontology']", duration=380)
        self.modal_open("新建本体库")
        self.type("#new-onto-name", "智慧图书馆借阅本体", delay=28)
        self.type("#new-onto-prefix", "library", delay=30)
        self.type("#new-onto-iri", "https://ontology.kingsware.cn/library", delay=12)
        self.type("#new-onto-description", "面向高校图书馆借阅业务的示例本体，覆盖资源、读者与借阅记录。", delay=9)
        self.move(".onto-radio-cards", dx=-60, duration=300)
        self.wait(250)

    def s_create_done(self) -> None:
        self.click("[data-modal-primary]", duration=260)
        self.modal_closed()
        self.page.wait_for_function("window.SwmOntology?.current?.()?.id === 'library'", timeout=15000)
        self.page.locator("#graph-empty").wait_for(state="visible", timeout=15000)
        self.wait(520)
        self.move(".studio-topbar", dx=-80, dy=15, duration=520)
        self.pause(320)
        self.move(".studio-build-actions", dx=-20, duration=420)
        self.pause(220)
        self.move("#graph-empty", duration=420)
        self.pause(260)

    # ======================================================================
    # 02 · 新建概念类（三层十类）
    # ======================================================================
    def s_class_root(self) -> None:
        self.click(".studio-build-actions [data-action='new-class']", duration=360)
        self.modal_open("新建概念类")
        self.type("#new-entity-id", "LibraryEntity", delay=26)
        self.type("#new-entity-label", "图书馆业务实体", delay=32)
        self.type("#new-entity-comment", "图书馆借阅业务中各类概念的最高层抽象，用于统一组织资源、读者与借阅记录。", delay=10)
        self.wait(320)
        self.click("[data-modal-primary]", duration=280)
        self.modal_closed()
        self.wait(520)

    def s_class_branches(self) -> None:
        self.click("#side-tab-entities", duration=320)
        self.wait(420)
        self._new_class_under(
            "LibraryEntity", "LibraryResource", "图书馆资源",
            "图书馆收藏并提供借阅服务的各类文献资源的统称。",
        )
        self._new_class_under(
            "LibraryEntity", "Patron", "读者",
            "在图书馆注册并享有借阅权益的个人用户。",
        )
        self._new_class_under(
            "LibraryEntity", "Loan", "借阅记录",
            "记录读者借阅馆藏资源这一业务事件的核心概念。",
        )

    def s_class_resources(self) -> None:
        self._new_class_under(
            "LibraryResource", "Book", "图书",
            "以纸质或电子形式出版的整本专著或读物，是图书馆资源的一种。",
        )
        self._new_class_under(
            "LibraryResource", "Journal", "期刊",
            "按固定周期连续出版、汇集多篇论文或文章的连续出版物。",
        )

    def s_class_readers(self) -> None:
        self._new_class_under(
            "Patron", "Student", "学生读者",
            "具有在校学生身份并可在图书馆借阅资源的读者。",
        )
        self._new_class_under(
            "Patron", "Teacher", "教师读者",
            "具有教师身份并可在图书馆借阅资源的读者。",
        )

    def s_class_loans(self) -> None:
        self._new_class_under(
            "Loan", "PhysicalLoan", "纸质借阅",
            "读者到馆借出纸质馆藏并按规定期限归还的借阅记录。",
        )
        self._new_class_under(
            "Loan", "DigitalLoan", "电子借阅",
            "读者在线借阅电子图书或期刊的借阅记录，通常到期自动归还访问权限。",
        )
        self.move(".onto-graph__stage", duration=420)
        self.wait(380)

    # ======================================================================
    # 03 · 关系与数据属性
    # ======================================================================
    def s_relation_loan(self) -> None:
        self.click(".studio-build-actions [data-action='new-object-property']", duration=360)
        self.modal_open("新建对象属性")
        self.type("#new-entity-id", "hasLoan", delay=26)
        self.type("#new-entity-label", "借出", delay=32)
        self.type("#new-entity-comment", "馆藏资源被借出并形成借阅记录的关系。", delay=10)
        self.select("#new-entity-domain", "LibraryResource")
        self.select("#new-entity-range", "Loan")
        self.wait(320)
        self.click("[data-modal-primary]", duration=280)
        self.modal_closed()
        self.wait(520)

    def s_relation_patron(self) -> None:
        self._new_object_property(
            "hasPatron", "借阅人", "借阅记录所对应的借阅读者。", "Loan", "Patron",
        )
        self._new_object_property(
            "holdsLoan", "持有借阅记录", "读者名下持有的借阅记录，与“借阅人”互为逆关系。", "Patron", "Loan",
        )

    def s_relation_inverse(self) -> None:
        self._select_tree("hasPatron")
        self.wait(280)
        self.select('#entity-editor [data-field="inverse"]', "holdsLoan")
        self.click('#entity-editor [data-characteristic="Functional"]', duration=240, settle=260)
        self._select_tree("holdsLoan")
        self.wait(280)
        self.select('#entity-editor [data-field="inverse"]', "hasPatron")
        self.move(".studio-inspector", dx=-40, dy=-40, duration=360)
        self.wait(360)

    def s_data_card(self) -> None:
        self._new_data_property(
            "patronCardNo", "读者证号", "图书馆为每位注册读者分配的唯一证件编号。",
            "Patron", "xsd:string", True,
        )
        self.wait(320)

    def s_data_other(self) -> None:
        self._new_data_property(
            "isbn", "ISBN", "图书的国际标准书号，用于唯一标识一种图书的版本。",
            "Book", "xsd:string", True,
        )
        self._new_data_property(
            "dueDate", "应还日期", "借阅记录中约定的资源归还或访问权限到期日期。",
            "Loan", "xsd:date", False,
        )
        self.move(".studio-inspector", dx=-30, dy=30, duration=360)
        self.wait(260)

    # ======================================================================
    # 04 · 个体、断言与保存
    # ======================================================================
    def s_individual_reader(self) -> None:
        self._new_individual(
            "ReaderZhang", "读者张三", "示例读者：已在本馆注册的学生读者。", "Student",
        )
        self.wait(320)

    def s_assert_reader(self) -> None:
        self._add_assertion(0, "patronCardNo", "S2026001")
        self._add_assertion(1, "holdsLoan", "LoanZhang")
        self.move(".studio-inspector", dx=-30, dy=120, duration=320)
        self.wait(260)

    def s_individual_book(self) -> None:
        self._new_individual(
            "BookIntro", "示例图书《本体建模导论》", "用于演示图书概念实例的示例馆藏。", "Book",
        )
        self._add_assertion(0, "isbn", "978-7-0000-0001-1")
        self.wait(320)

    def s_individual_loan(self) -> None:
        self._new_individual(
            "LoanZhang", "张三的纸质借阅记录", "示例读者张三借阅示例图书的一条纸质借阅记录。", "PhysicalLoan",
        )
        self._add_assertion(0, "hasPatron", "ReaderZhang")
        self._add_assertion(1, "dueDate", "2027-01-15")
        self.wait(320)

    def s_save_all(self) -> None:
        self.move("#btn-save", duration=360)
        self.pause(260)
        self.click("#btn-save", duration=120, settle=200)
        self._wait_saved()
        self.wait(520)
        self.move(".studio-stats", duration=420)
        self.wait(320)

    # ======================================================================
    # 05 · 实体浏览器、检索与画布
    # ======================================================================
    def s_browse_types(self) -> None:
        self.click("#side-tab-entities", duration=300)
        self.wait(460)
        for kind in ("object_properties", "data_properties", "individuals", "classes"):
            self.click(f'[data-entity-type="{kind}"]', duration=280, settle=420)
            self.wait(380)
        self.move(".studio-inspector", dx=-10, dy=-80, duration=360)
        self.wait(280)

    def s_browse_tree(self) -> None:
        self.click("[data-entity-type='classes']", duration=240, settle=340)
        self.click('#entity-tree [data-toggle-node="LibraryResource"]', duration=300, settle=520)
        self.wait(330)
        self.click('#entity-tree [data-toggle-node="LibraryResource"]', duration=280, settle=520)
        self.wait(220)
        self.type("#entity-search", "读者", delay=100)
        self.wait(620)
        self.move("#entity-tree", dx=10, dy=35, duration=360)
        self.wait(360)
        self.page.locator("#entity-search").fill("")
        self.wait(300)

    def s_graph_search(self) -> None:
        self.key("Control+k")
        self.wait(300)
        self.type("#graph-search", "张三", delay=150, clear=True)
        self.wait(650)
        self.key("ArrowDown")
        self.wait(220)
        self.key("ArrowUp")
        self.wait(260)
        self.key("Enter")
        self.wait(1100)
        self.move(".onto-graph__stage", dx=-20, dy=20, duration=520)
        self.wait(340)

    def s_graph_toggle(self) -> None:
        self.click("label.onto-switch:has(#graph-individuals)", duration=320, settle=460)
        self.wait(480)
        self.click("label.onto-switch:has(#graph-individuals)", duration=320, settle=460)
        self.wait(360)
        self.click("label.onto-switch:has(#graph-all-labels)", duration=300, settle=540)
        self.wait(320)
        self.click('[data-graph-action="relayout"]', duration=320, settle=820)
        self.wait(420)
        self.click('[data-graph-action="fit"]', duration=300, settle=640)
        self.wait(320)

    def s_graph_move(self) -> None:
        stage = self.page.locator(".onto-graph__stage")
        box = stage.bounding_box()
        if not box:
            raise RuntimeError("网络图画布不可见")
        cx, cy = box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.5
        self.move((cx, cy), duration=300)
        self.pause(140)
        self.wheel(0, -360)
        self.wait(420)
        self.wheel(0, 180)
        self.wait(380)
        # 从画布左下空白处拖拽，真实平移视图；随后点「适配画布」复位。
        start = (box["x"] + box["width"] * 0.11, box["y"] + box["height"] * 0.80)
        self.drag(start, (start[0] + 72, start[1] - 38), duration=620)
        self.wait(300)
        self.click('[data-graph-action="fit"]', duration=400, settle=700)
        self.wait(260)

    def s_graph_fullscreen(self) -> None:
        self.click('[data-graph-action="fullscreen"]', duration=320, settle=950)
        self.wait(780)
        self.move((VIDEO_WIDTH * 0.54, VIDEO_HEIGHT * 0.57), duration=400)
        self.wait(420)
        self.click('[data-graph-action="fullscreen"]', duration=280, settle=860)
        self.wait(300)

    # ======================================================================
    # 06 · 公理、推导来源与本体库设置
    # ======================================================================
    def s_axiom_add(self) -> None:
        self.click('[data-entity-type="classes"]', duration=260, settle=320)
        self._select_tree("Book")
        self.click("#inspector-tab-axioms", duration=300, settle=460)
        self.click(".axiom-section [data-action='add-axiom']", duration=300, settle=520)
        self.wait(260)
        self.select('[data-axiom-index="0"][data-axiom-field="object"]', "Journal")
        self.type('[data-axiom-index="0"][data-axiom-field="note"]', "图书与期刊是两种不同的资源类型，互不相交。", delay=19)
        self.move(".axiom-card__statement", duration=320)
        self.wait(380)

    def s_axiom_save_source(self) -> None:
        self.click("#btn-save-node", duration=300, settle=260)
        self._wait_saved()
        self.wait(320)
        self.click(".axiom-derived__row", duration=300, settle=620)
        self.wait(320)
        self.move(".studio-inspector", dx=-20, dy=-50, duration=320)
        self.wait(300)

    def s_library_settings(self) -> None:
        self.click('[data-action="toggle-more"]', duration=300, settle=340)
        self.click('#more-menu [data-action="edit-library"]', duration=300, settle=360)
        self.modal_open("本体库设置")
        self.type("#lib-meta-version", "1.0.0", delay=48)
        self.move("#lib-meta-description", duration=260)
        self.wait(260)
        self.click("[data-modal-primary]", duration=280)
        self.modal_closed()
        self._wait_saved()
        self.wait(380)

    def s_library_copy(self) -> None:
        if self.page.locator("#side-pane-libraries").is_hidden():
            self.click("#side-tab-libraries", duration=260, settle=320)
        self.click(".studio-newlib[data-action='new-ontology']", duration=340, settle=320)
        self.modal_open("新建本体库")
        self.type("#new-onto-name", "借阅本体 · 临时副本", delay=28)
        self.type("#new-onto-prefix", "librarycopy", delay=30)
        self.click('label.onto-radio-card:has(input[name="new-onto-template"][value="copy"])', duration=340, settle=420)
        self.wait(260)
        self.click("[data-modal-primary]", duration=280)
        self.modal_closed()
        self.page.wait_for_function("window.SwmOntology?.current?.()?.id && window.SwmOntology.current().id !== 'library'", timeout=20000)
        copy_id = self.page.evaluate("window.SwmOntology.current().id")
        self.wait(520)
        self.move(".studio-topbar", dx=-50, duration=420)
        self.wait(300)
        self.click(f'[data-delete-library="{copy_id}"]', duration=380, settle=380)
        self.modal_open("删除本体库")
        self.wait(380)
        self.click("[data-modal-primary]", duration=300)
        self.modal_closed()
        self.page.wait_for_function("id => window.SwmOntology?.current?.()?.id !== id", arg=copy_id, timeout=20000)
        self.wait(720)

    # ======================================================================
    # 07 · 导出、源码预览、导入与清理
    # ======================================================================
    def _ensure_library_selected(self, library_id: str = "library") -> None:
        if self.page.evaluate("window.SwmOntology?.current?.()?.id") != library_id:
            if self.page.locator("#side-pane-libraries").is_hidden():
                self.click("#side-tab-libraries", duration=260, settle=300)
            self.click(f'.studio-lib[data-library-id="{library_id}"]', duration=320, settle=500)
            self.page.wait_for_function("id => window.SwmOntology?.current?.()?.id === id", arg=library_id, timeout=15000)
            self.wait(420)

    def _export_one(self, fmt: str, filename: str) -> None:
        with self.page.expect_download(timeout=20000) as info:
            self.click(f'#export-menu [data-export="{fmt}"]', duration=300, settle=160)
        download = info.value
        target = DOWNLOADS / filename
        download.save_as(str(target))
        self.wait(560)
        log(f"导出 {fmt} → {target.name} ({target.stat().st_size} bytes)")

    def s_export_formats(self) -> None:
        self._ensure_library_selected("library")
        if self.page.locator("#side-pane-libraries").is_hidden():
            self.click("#side-tab-libraries", duration=260, settle=320)
        self.click('.studio-actions [data-action="toggle-export"]', duration=360, settle=340)
        self._export_one("rdfxml", "library.owl")
        self.click('.studio-actions [data-action="toggle-export"]', duration=280, settle=300)
        self._export_one("turtle", "library.ttl")
        self.click('.studio-actions [data-action="toggle-export"]', duration=280, settle=300)
        self._export_one("json", "library.json")
        self.wait(420)

    def s_source_preview(self) -> None:
        self.click('#side-pane-libraries [data-action="preview"]', duration=340, settle=340)
        self.modal_open("OWL 源码预览")
        self.page.wait_for_function("document.querySelector('#preview-code')?.textContent.includes('<')", timeout=20000)
        self.wait(650)
        self.select("#preview-format", "turtle")
        self.page.wait_for_function("document.querySelector('#preview-code')?.textContent.includes('@prefix')", timeout=20000)
        self.wait(680)
        self.move("#preview-code", dx=-120, dy=80, duration=340)
        self.wait(280)
        self.click("#onto-modal .onto-modal__foot [data-close-modal]", duration=300, settle=420)
        self.modal_closed()
        self.wait(200)

    def s_import_owl(self) -> None:
        self.click('#side-pane-libraries .studio-lib-actions [data-action="import"]', duration=340, settle=420)
        self.modal_open("导入 OWL / RDF")
        self.page.locator("#import-file").set_input_files(str(DOWNLOADS / "library.ttl"))
        self.page.wait_for_function("document.querySelector('#import-content')?.value.includes('@prefix')", timeout=10000)
        self.wait(520)
        fmt = self.page.locator("#import-format").input_value()
        log(f"导入弹窗自动识别格式：{fmt}")
        self.move("#import-content", dx=-100, dy=40, duration=360)
        self.wait(300)
        self.click("[data-modal-primary]", duration=300)
        self.modal_closed()
        self.page.wait_for_function("window.SwmOntology?.current?.()?.id && window.SwmOntology.current().id !== 'library' && window.SwmOntology.current().name.includes('图书馆')", timeout=25000)
        self.imported_id = self.page.evaluate("window.SwmOntology.current().id")
        log(f"导入生成临时库：{self.imported_id}")
        self.wait(750)
        self.move(".studio-topbar", dx=-30, duration=380)
        self.wait(280)

    def s_cleanup_import(self) -> None:
        self.click('#side-pane-libraries [data-action="refresh-list"]', duration=320, settle=520)
        self.wait(420)
        self.click(f'[data-delete-library="{self.imported_id}"]', duration=360, settle=340)
        self.modal_open("删除本体库")
        self.wait(360)
        self.click("[data-modal-primary]", duration=300)
        self.modal_closed()
        self.page.wait_for_function("id => !Array.from(document.querySelectorAll('.studio-lib')).some(b => b.dataset.libraryId === id)", arg=self.imported_id, timeout=20000)
        self.wait(680)
        self.move(f'.studio-lib[data-library-id="library"]', duration=420)
        self.wait(380)

    # ======================================================================
    # 08 · 公共 SWM 智能体里的 doc-review-loop：渲染与批注
    # ======================================================================
    def s_open_agent(self) -> None:
        self._ensure_library_selected("library")
        self.click("#ga-orb", duration=430, settle=1150)
        self.page.wait_for_function("document.querySelector('#ga-root')?.classList.contains('is-open')", timeout=10000)
        self.page.wait_for_function("document.querySelectorAll('#ga-preset-list [data-ga-preset]').length >= 4", timeout=12000)
        self.wait(520)
        # 新入口与本视频对应：悬停展示提示，再切到第一个 Skill 预设。
        self.move("#ga-tutorial-open", duration=420)
        self.wait(760)
        self.move("#ga-preset-list [data-ga-preset]", duration=420)
        self.wait(420)

    def s_review_start(self) -> None:
        self.click("#ga-preset-list [data-ga-preset]", duration=320, settle=560)
        self.page.wait_for_function(
            "document.querySelector('#ga-panel')?.classList.contains('is-skill-rich') && "
            "document.querySelectorAll('#drl-overlay .drl-block').length >= 10 && "
            "document.querySelectorAll('#drl-overlay .drl-note').length >= 1",
            timeout=35000,
        )
        self.wait(650)
        session = self.review_session()
        self.session_id = session["id"]
        before = session.get("health_before", {})
        log(
            f"Skill 审阅稿已挂载：{len(session.get('blocks', []))} 段 · {len(session.get('annotations', []))} 条预检批注 · "
            f"{before.get('score')}/100 {before.get('grade')} · 会话 {self.session_id}"
        )
        self.move(".drl-steps", dx=10, dy=10, duration=420)
        self.wait(400)
        self.move(".drl-doc__heading", duration=420)
        self.wait(420)

    def s_review_inspect(self) -> None:
        session = self.review_session()
        score = session.get("health_before", {}).get("score")
        annotations = session.get("annotations") or []
        if score != 94 or len(annotations) != 1:
            raise RuntimeError(f"审阅基线不符合脚本预期：score={score} annotations={len(annotations)}")
        self.move(".drl-steps", duration=360)
        self.wait(620)
        self.move(".drl-quality__big", duration=420)
        self.wait(720)
        self.move("#drl-doc-scroll", dx=60, dy=-90, duration=420)
        self.wait(520)
        self.move(".drl-note[data-drl-note='1']", duration=460)
        self.wait(620)

    def s_review_annotate(self) -> None:
        session = self.review_session()
        block = next(
            (item for item in session.get("blocks", []) if item.get("title", "").startswith("关系") and "借出" in item.get("title", "")),
            None,
        )
        if not block:
            raise RuntimeError("未能在建模审阅稿中定位「借出」关系段落")
        self.block_id = block["id"]
        log(f"手工批注目标：{self.block_id} · {block['title']}")
        self.move(f'.drl-block[data-block="{self.block_id}"] .drl-block__content', duration=450)
        self.wait(420)
        self.click(f'.drl-block[data-block="{self.block_id}"] [data-drl-annotate-block]', duration=280, settle=420)
        self.page.locator("#drl-composer").wait_for(state="visible", timeout=8000)
        self.move(".drl-composer__types", duration=330)
        self.wait(520)
        self.click('[data-drl-type="add"]', duration=260, settle=300)
        self.wait(260)
        self.type("#drl-compose-text", "请为「借出」关系补充逆属性，并建立双向互指。", delay=44)
        self.wait(380)
        self.click("[data-drl-compose-submit]", duration=300, settle=650)
        self.page.wait_for_function("document.querySelectorAll('#drl-overlay .drl-note').length === 2", timeout=15000)
        self.wait(420)

    def s_review_dedup(self) -> None:
        self.move(".drl-note[data-drl-note='2']", duration=360)
        self.wait(520)
        self.click(".drl-note[data-drl-note='2'] [data-drl-delete-ann='2']", duration=280, settle=720)
        self.page.wait_for_function("document.querySelectorAll('#drl-overlay .drl-note').length === 1", timeout=10000)
        self.wait(360)
        self.move(".drl-note[data-drl-note='1']", duration=360)
        self.wait(360)

    def s_review_types(self) -> None:
        self.click("[data-drl-annotate-all]", duration=300, settle=360)
        self.page.locator("#drl-composer").wait_for(state="visible", timeout=8000)
        self.move(".drl-composer__types", duration=320)
        self.wait(680)
        self.click('[data-drl-type="question"]', duration=260, settle=440)
        self.wait(620)
        self.move(".drl-composer__anchor", duration=280)
        self.wait(300)
        self.click("[data-drl-close-composer]", duration=260, settle=380)
        self.page.locator("#drl-composer").wait_for(state="detached", timeout=8000)
        self.wait(260)

    # ======================================================================
    # 09 · 修订 → 双检 → 交付 → 打开修订副本验收
    # ======================================================================
    def s_review_run(self) -> None:
        session = self.review_session()
        if session.get("status") != "draft" or len(session.get("annotations", [])) != 1:
            raise RuntimeError(f"提交修订前状态异常：{session.get('status')} / {len(session.get('annotations', []))} 条")
        self.click("#drl-notes-foot [data-drl-run]", duration=340, settle=150)
        # 运行期间把指针移到右栏上方，让读者看清“正在逐条修订并执行双检”的状态。
        self.wait(650)
        self.move(".drl-notes__title", duration=360)
        self.page.locator("#drl-overlay .drl-result, #drl-overlay .drl-result--fail").first.wait_for(state="visible", timeout=240000)
        self.wait(700)
        result = self.review_session()
        self.run_result = result
        log(
            f"Skill 结果：{result.get('status')} · engine={result.get('engine')} · "
            f"{result.get('health_before', {}).get('score')} → {result.get('health_after', {}).get('score')} "
            f"({result.get('delta')}) · {((result.get('comparison') or {}).get('counts'))} · 返工 {result.get('rework_count')}"
        )
        if result.get("status") != "delivered":
            raise RuntimeError(f"doc-review-loop 未交付：{result.get('error')} · attempts={result.get('attempts')}")
        if result.get("health_before", {}).get("score") != 94 or result.get("health_after", {}).get("score") != 96:
            raise RuntimeError(f"交付评分与脚本旁白不一致：{result.get('health_before', {}).get('score')} → {result.get('health_after', {}).get('score')}")
        self.move(".drl-result__scores", duration=420)
        self.wait(520)

    def s_review_done(self) -> None:
        result = self.run_result
        if not result.get("result_ontology_id"):
            raise RuntimeError("本应交付修订副本，但结果没有 result_ontology_id")
        self.move(".drl-quality__big", duration=420)
        self.wait(700)
        self.move(".drl-result__scores", duration=360)
        self.wait(620)
        self.move(".drl-compare__counts", duration=360)
        self.wait(620)
        self.move(".drl-compare__hero", dx=80, dy=-16, duration=360)
        self.wait(520)

    def s_review_evidence(self) -> None:
        self.move(".drl-change--added", duration=420)
        self.wait(760)
        self.move(".drl-note .drl-ev--after", duration=440)
        self.wait(850)
        self.move(".drl-result__checks", duration=360)
        self.wait(650)
        self.move(".drl-change--modified", duration=420)
        self.wait(600)

    def s_review_open(self) -> None:
        self.click('[data-drl-docmode="review"]', duration=320, settle=780)
        self.wait(680)
        self.click('[data-drl-docmode="compare"]', duration=300, settle=720)
        self.wait(520)
        result_id = self.run_result["result_ontology_id"]
        self.click("[data-drl-open-result]", duration=340, settle=720)
        self.page.wait_for_function("id => window.SwmOntology?.current?.()?.id === id", arg=result_id, timeout=25000)
        self.result_id = result_id
        self.wait(750)
        self.move(".studio-topbar", dx=-35, duration=420)
        self.wait(380)

    def s_review_verify(self) -> None:
        if self.page.locator("#ga-root.is-open").count():
            self.click("#ga-close", duration=300, settle=480)
        self.page.wait_for_function("!document.querySelector('#ga-root')?.classList.contains('is-open')", timeout=8000)
        if self.page.locator("#side-pane-libraries").is_visible():
            self.click("#side-tab-entities", duration=280, settle=320)
        else:
            self.click("#side-tab-entities", duration=260, settle=300)
        self.click('[data-entity-type="object_properties"]', duration=280, settle=420)
        revised = self.api("GET", f"/api/ontology/{self.result_id}")["ontology"]
        original_ids = {"hasLoan", "hasPatron", "holdsLoan"}
        added = [item for item in revised.get("object_properties", []) if item.get("id") not in original_ids]
        if not added:
            raise RuntimeError("修订副本中没有找到新增的逆属性")
        new_relation = added[0]
        self.final_relation_id = new_relation["id"]
        log(f"修订副本新增关系：{new_relation['id']} · {new_relation.get('label')} · inverse={new_relation.get('inverse')}")
        self.click(f'#entity-tree [data-select-id="{self.final_relation_id}"]', duration=360, settle=1050)
        self.wait(450)
        self.move(".onto-graph__stage", dx=20, dy=15, duration=450)
        self.wait(780)
        self.move(".studio-inspector", dx=-30, dy=-95, duration=420)
        self.wait(520)

    # ---- 总调度：逐场更新字幕、执行操作、等待旁白结束 ----------------------
    def run(self) -> float:
        self.page.wait_for_function("window.__tutorialOverlay && window.SwmOntology && window.SwmOntologySkill", timeout=20000)
        self.page.wait_for_function("document.querySelectorAll('.studio-lib').length >= 2 && document.querySelector('#graph-loading')?.hidden", timeout=30000)
        self.wait(500)
        t_zero = time.monotonic()
        for index, (scene_id, chapter_no, narration, method_name) in enumerate(SCENES):
            start = time.monotonic()
            self.starts.append(start)
            title = next(title for no, title in CHAPTERS if no == chapter_no)
            self.page.evaluate("([no, title, text]) => { window.__tutorialOverlay.chapter(no, title); window.__tutorialOverlay.caption(text); }", [chapter_no, title, narration])
            try:
                getattr(self, method_name)()
            except Exception as exc:  # noqa: BLE001
                safe = WORK / "failures"
                safe.mkdir(parents=True, exist_ok=True)
                self.page.screenshot(path=str(safe / f"{index + 1:02d}_{scene_id}.png"), full_page=False)
                raise RuntimeError(f"场景 {index + 1:02d} {scene_id} 操作失败：{exc}") from exc
            minimum = PRE_ROLL + self.durations[index] + POST_ROLL
            if self.fast:
                minimum = max(0.15, minimum * 0.08)
            remaining = start + minimum - time.monotonic()
            if remaining > 0:
                time.sleep(remaining)
            end = time.monotonic()
            self.ends.append(end)
            log(f"{index + 1:02d}/{len(SCENES)} {scene_id:<20} {end - start:6.1f}s  (旁白 {self.durations[index]:5.1f}s)")
            if self.fast:
                snapshots = WORK / "snapshots"
                snapshots.mkdir(parents=True, exist_ok=True)
                try:
                    self.page.screenshot(path=str(snapshots / f"{index + 1:02d}_{scene_id}.jpg"), type="jpeg", quality=72)
                except Exception:  # noqa: BLE001 - 走查截图不影响主流程
                    pass
        return t_zero


def chapter_timeline(recorder: Recorder, t_zero: float) -> list[dict[str, Any]]:
    chapters: list[dict[str, Any]] = []
    for no, title in CHAPTERS:
        indices = [i for i, scene in enumerate(SCENES) if scene[1] == no]
        first = indices[0]
        chapters.append(
            {
                "no": no,
                "title": title,
                "start": round(recorder.starts[first] - t_zero, 3),
                "duration": round(recorder.ends[indices[-1]] - recorder.starts[first], 3),
                "first_scene": SCENES[first][0],
            }
        )
    return chapters


def render_video(raw: Path, narration: Path, preroll: float, duration: float) -> None:
    STATIC_VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    cmd = [
        FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
        "-ss", f"{preroll:.3f}", "-i", str(raw),
        "-i", str(narration),
        "-map", "0:v:0", "-map", "1:a:0",
        "-t", f"{duration:.3f}",
        "-c:v", "libx264", "-preset", "medium", "-crf", "21",
        "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.1",
        "-r", "25", "-g", "50",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        "-metadata", "title=本体库怎么使用 · 从空白库到 doc-review-loop 双检交付",
        "-metadata", "comment=SWM 本体工作台真实操作录屏",
        str(FINAL_MP4),
    ]
    subprocess.run(cmd, check=True)


def render_poster(t_time: float) -> None:
    subprocess.run(
        [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{t_time:.3f}", "-i", str(FINAL_MP4), "-frames:v", "1", "-q:v", "2", str(FINAL_POSTER)],
        check=True,
    )


def screenshot_video_preview(video: Path, at: float, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{at:.3f}", "-i", str(video), "-frames:v", "1", "-q:v", "3", str(target)],
        check=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="录制 SWM 本体库视频教程")
    parser.add_argument("--fast", action="store_true", help="快速走查全部界面操作，不录屏、不成片")
    parser.add_argument("--audio-only", action="store_true", help="只生成/更新旁白并输出时长")
    parser.add_argument("--url", default="", help="复用已启动的隔离服务 URL（默认自动启动 8016 隔离服务）")
    parser.add_argument("--port", type=int, default=8016)
    args = parser.parse_args()

    WORK.mkdir(parents=True, exist_ok=True)
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    durations = generate_narration()
    planned = sum(PRE_ROLL + value + POST_ROLL for value in durations)
    log(f"旁白 {len(durations)} 场，纯语音 {sum(durations):.1f}s，含停顿预计 {planned:.1f}s（约 {planned / 60:.1f} 分钟）")
    if args.audio_only:
        return 0

    # 让 page.add_init_script 中的窗口判断最少依赖一个必然存在的方法。
    server_cm: Any
    if args.url:
        server_cm = _ExistingServer(args.url)
    else:
        server_cm = IsolatedServer(args.port)
    with server_cm as server:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            if args.fast:
                context = browser.new_context(viewport={"width": VIDEO_WIDTH, "height": VIDEO_HEIGHT}, device_scale_factor=1, locale="zh-CN", accept_downloads=True)
            else:
                shutil.rmtree(RAW_DIR, ignore_errors=True)
                RAW_DIR.mkdir(parents=True, exist_ok=True)
                context = browser.new_context(
                    viewport={"width": VIDEO_WIDTH, "height": VIDEO_HEIGHT},
                    screen={"width": VIDEO_WIDTH, "height": VIDEO_HEIGHT},
                    device_scale_factor=1,
                    locale="zh-CN",
                    accept_downloads=True,
                    record_video_dir=str(RAW_DIR),
                    record_video_size={"width": VIDEO_WIDTH, "height": VIDEO_HEIGHT},
                )
            page = context.new_page()
            page_errors: list[str] = []
            page.on("pageerror", lambda exc: page_errors.append(str(exc)))
            page.add_init_script(OVERLAY_JS)
            log("打开隔离工作台…")
            page.goto(server.base_url + "/module/swm-ontology", wait_until="networkidle")
            page.wait_for_function("window.__tutorialOverlay && window.SwmOntology?.current?.()?.id", timeout=30000)
            page.wait_for_timeout(1350)
            recorder = Recorder(page, server.base_url, durations, fast=args.fast)
            t_zero = recorder.run()
            t_end = recorder.ends[-1]
            timeline_duration = t_end - t_zero
            log(f"走查完成：时间线 {timeline_duration:.1f}s，页面脚本错误 {len(page_errors)} 条")
            if page_errors:
                log("PAGE ERRORS: " + " | ".join(page_errors[:4]))
            if args.fast:
                log("快速走查通过；未生成录屏/成片。")
                browser.close()
                return 0
            page.screenshot(path=str(WORK / "timeline_last_frame.png"))
            context.close()
            videos = sorted(RAW_DIR.glob("*.webm"), key=lambda item: item.stat().st_mtime)
            if not videos:
                raise RuntimeError("Playwright 没有产出录屏文件")
            raw_video = WORK / "raw_recording.webm"
            if raw_video.exists():
                raw_video.unlink()
            shutil.copy2(videos[-1], raw_video)
            browser.close()

    raw_duration = probe_duration(raw_video)
    preroll = max(0.0, raw_duration - timeline_duration)
    log(f"原始录屏 {raw_duration:.3f}s · 操作时间线 {timeline_duration:.3f}s · 裁剪前置偏移 {preroll:.3f}s")
    narration = build_narration_track(durations, recorder.starts, t_zero, timeline_duration)
    log("ffmpeg 压制 H.264/AAC 成片中…")
    render_video(raw_video, narration, preroll, timeline_duration)
    chapters = chapter_timeline(recorder, t_zero)
    by_id = {scene[0]: i for i, scene in enumerate(SCENES)}
    poster_offset = recorder.starts[by_id["review_done"]] - t_zero + 3.1
    render_poster(poster_offset)
    timeline = {
        "video": {k: v for k, v in ({"width": VIDEO_WIDTH, "height": VIDEO_HEIGHT, "duration": round(timeline_duration, 3), "rawDuration": raw_duration, "preroll": round(preroll, 3)}).items()},
        "output": str(FINAL_MP4),
        "poster": str(FINAL_POSTER),
        "posterOffset": round(poster_offset, 3),
        "chapters": chapters,
        "scenes": [
            {
                "id": scene[0], "chapter": scene[1], "caption": scene[2],
                "start": round(recorder.starts[i] - t_zero, 3),
                "end": round(recorder.ends[i] - t_zero, 3),
                "narration": round(durations[i], 3),
            }
            for i, scene in enumerate(SCENES)
        ],
        "review": {
            "session": recorder.session_id,
            "status": recorder.run_result.get("status"),
            "engine": recorder.run_result.get("engine"),
            "scoreBefore": recorder.run_result.get("health_before", {}).get("score"),
            "scoreAfter": recorder.run_result.get("health_after", {}).get("score"),
            "delta": recorder.run_result.get("delta"),
            "resultOntologyId": recorder.run_result.get("result_ontology_id"),
            "counts": (recorder.run_result.get("comparison") or {}).get("counts"),
            "checks": {key: value.get("status") for key, value in (recorder.run_result.get("checks") or {}).items()},
            "newRelationId": recorder.final_relation_id,
        },
    }
    (WORK / "timeline.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf8")
    log(f"成片：{FINAL_MP4}（{FINAL_MP4.stat().st_size / 1024 / 1024:.1f} MB）")
    log(f"封面：{FINAL_POSTER}（{FINAL_POSTER.stat().st_size / 1024:.1f} KB）")
    for chapter in chapters:
        start = chapter["start"]
        log(f"  {chapter['no']} {chapter['title']}  {int(start // 60):02d}:{int(start % 60):02d}")
        screenshot_video_preview(FINAL_MP4, start + min(2.0, chapter["duration"] / 2), WORK / f"preview_chapter_{chapter['no']}.jpg")
    return 0


class _ExistingServer:
    def __init__(self, url: str) -> None:
        self.base_url = url.rstrip("/")

    def __enter__(self) -> "_ExistingServer":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        return None


if __name__ == "__main__":
    raise SystemExit(main())
