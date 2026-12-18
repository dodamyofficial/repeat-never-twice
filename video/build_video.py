#!/usr/bin/env python3
"""Build the 1080p demo video for Repeat Never Twice.

Inputs:  video/scenes.json, video/audio/sNN.mp3 (TTS), video/captures/*.png (live site),
         video/bgm.mp3 (generated instrumental)
Outputs: video/repeat-never-twice-1080p.mp4  and  video/poster.png

Timeline: every scene clip has length d_i = voice_i + 0.75 s and is joined to the next
with a 0.4 s crossfade.  Narration segments ([0.35 s silence] + voice) concatenate to
exactly the same cadence.  The BGM is trimmed from the START so that the track's own
ending (final chord + reverb tail) lands at the end of the video.
"""
from __future__ import annotations

import base64
import json
import shutil
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
VID = ROOT / "video"
FRAMES = VID / "frames"
CLIPS = VID / "clips"
CAPTURES = VID / "captures"
AUDIO = VID / "audio"
OUT = VID / "repeat-never-twice-1080p.mp4"
POSTER = VID / "poster.png"
EXE = "/workspace/.cache/ms-playwright/chromium_headless_shell-1259/chrome-headless-shell-linux64/chrome-headless-shell"

LEAD = 0.35      # silence before a voice clip
TAIL = 0.40      # extra time after the voice (LEAD + TAIL = d_i - voice_i = 0.75)
XFADE = 0.40

CSS_BASE = """
*{box-sizing:border-box}
html,body{margin:0;padding:0;background:#080d1a}
body{width:1920px;height:1080px;overflow:hidden;
 font-family:"Pretendard","Noto Sans KR","Liberation Sans",sans-serif;color:#e8eefc}
.scene{position:relative;width:1920px;height:1080px;overflow:hidden;
 background:radial-gradient(1100px 700px at 18% -12%, #162746 0%, transparent 62%), #080d1a;}
.eyebrow{color:#3ee0b0;font-size:26px;font-weight:800;letter-spacing:.14em;text-transform:uppercase}
.cap{position:absolute;left:0;right:0;bottom:0;padding:120px 96px 54px;
 background:linear-gradient(180deg, rgba(5,9,20,0) 0%, rgba(5,9,20,.86) 46%, rgba(5,9,20,.97) 100%);}
.cap .bar{width:8px;height:56px;background:#3ee0b0;border-radius:4px;display:inline-block;vertical-align:middle;margin-right:26px}
.cap .txt{font-size:40px;font-weight:700;line-height:1.3;letter-spacing:-.01em;display:inline-block;vertical-align:middle;max-width:1560px}
.chip{position:absolute;left:64px;top:44px;background:rgba(17,26,48,.92);border:1px solid #22314f;border-radius:999px;
 padding:12px 24px;font-size:22px;font-weight:700;color:#9db9ff;letter-spacing:.02em}
.chip b{color:#3ee0b0}
.shot{position:absolute;inset:0;background-size:1920px 1080px;background-position:top left;background-repeat:no-repeat}
.dim{position:absolute;inset:0;background:linear-gradient(180deg, rgba(6,10,22,.55) 0%, rgba(6,10,22,0) 14%, rgba(6,10,22,0) 66%, rgba(5,9,20,.9) 100%)}
"""


def run(cmd: list[str], **kw) -> None:
    subprocess.run(cmd, check=True, **kw)


def probe_duration(path: Path) -> float:
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                   "-of", "csv=p=0", str(path)]).decode().strip()
    return float(out)


def data_uri(path: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


def site_scene_html(img: Path, caption: str, chip: str) -> str:
    return f"""<!doctype html><meta charset=utf-8><style>{CSS_BASE}</style>
<div class="scene">
  <div class="shot" style="background-image:url('{data_uri(img)}')"></div>
  <div class="dim"></div>
  <div class="chip">{chip}</div>
  <div class="cap"><span class="bar"></span><span class="txt">{caption}</span></div>
</div>"""


def title_html(caption: str) -> str:
    return f"""<!doctype html><meta charset=utf-8><style>{CSS_BASE}
.t-wrap{{position:absolute;left:110px;top:190px;width:1700px}}
.t-title{{font-size:150px;font-weight:900;letter-spacing:-.035em;line-height:1.02}}
.t-title em{{font-style:normal;background:linear-gradient(90deg,#3ee0b0,#5b8cff);-webkit-background-clip:text;background-clip:text;color:transparent}}
.t-sub{{margin-top:34px;font-size:54px;font-weight:600;color:#c4d1ea;line-height:1.3}}
.t-meta{{margin-top:44px;font-size:28px;color:#8ea0c0}}
.t-url{{margin-top:14px;font-size:30px;color:#3ee0b0;font-family:ui-monospace,Menlo,monospace}}
.t-orb{{position:absolute;right:-140px;top:60px;width:900px;opacity:.55}}
</style>
<div class="scene">
  <svg class="t-orb" viewBox="0 0 600 600" fill="none">
    <circle cx="300" cy="300" r="250" stroke="#22314f" stroke-dasharray="6 10" stroke-width="2"/>
    <circle cx="300" cy="300" r="170" stroke="#2b4470" stroke-dasharray="4 8" stroke-width="2"/>
    <circle cx="300" cy="300" r="96" fill="#111b33" stroke="#3ee0b0" stroke-width="3"/>
    <circle cx="300" cy="50" r="34" fill="#13203c" stroke="#5b8cff" stroke-width="3"/>
    <circle cx="550" cy="300" r="34" fill="#1a1a3a" stroke="#b388ff" stroke-width="3"/>
    <circle cx="300" cy="550" r="34" fill="#122a22" stroke="#3ee0b0" stroke-width="3"/>
    <circle cx="50" cy="300" r="34" fill="#2a2212" stroke="#ffb648" stroke-width="3"/>
  </svg>
  <div class="t-wrap">
    <div class="eyebrow">ContextCon · Theme 02 — Never Solve It Twice</div>
    <div class="t-title" style="margin-top:26px">Repeat<br><em>Never Twice</em></div>
    <div class="t-sub">A three-agent support team that shares<br>one governed memory in the Meko Context Engine.</div>
    <div class="t-meta">Meko datapack: contextcon-support-memory · 40 synthetic Korean tickets · 12 recurring root causes</div>
    <div class="t-url">repeat-never-twice.dodamy-official.workers.dev</div>
  </div>
  <div class="cap"><span class="bar"></span><span class="txt">{caption}</span></div>
</div>"""


def statement_html(headline: str, sub: str, caption: str, accent: str = "#3ee0b0") -> str:
    return f"""<!doctype html><meta charset=utf-8><style>{CSS_BASE}
.s-wrap{{position:absolute;left:110px;top:250px;width:1660px}}
.s-h{{font-size:112px;font-weight:900;letter-spacing:-.03em;line-height:1.08}}
.s-h span{{color:{accent}}}
.s-sub{{margin-top:40px;font-size:46px;color:#c4d1ea;font-weight:500;line-height:1.4}}
.s-code{{margin-top:34px;font-family:ui-monospace,Menlo,monospace;font-size:32px;color:#9db9ff;background:#0e1830;border:1px solid #22314f;border-radius:14px;padding:20px 28px;display:inline-block}}
</style>
<div class="scene">
  <div class="s-wrap">
    <div class="eyebrow">ContextCon · Repeat Never Twice</div>
    <div class="s-h" style="margin-top:30px">{headline}</div>
    <div class="s-sub">{sub}</div>
  </div>
  <div class="cap"><span class="bar"></span><span class="txt">{caption}</span></div>
</div>"""


def flow_html(caption: str) -> str:
    steps = [
        ("TRIAGE", "classify · root cause", "#5b8cff"),
        ("CONTEXT_SEARCH", "Meko: memory + KB + conversations", "#3ee0b0"),
        ("SPECIALIST", "reuse the approved card", "#b388ff"),
        ("QA", "every key point cited", "#3ee0b0"),
        ("HUMAN GATE", "approve → memory_promote", "#ffb648"),
    ]
    cards = []
    for i, (name, sub, col) in enumerate(steps):
        cards.append(f"""<div class="f-card" style="border-color:{col}">
          <div class="f-n" style="color:{col}">{i+1}</div>
          <div class="f-name">{name}</div><div class="f-sub">{sub}</div></div>""")
        if i < len(steps) - 1:
            cards.append('<div class="f-arrow">→</div>')
    return f"""<!doctype html><meta charset=utf-8><style>{CSS_BASE}
.f-row{{position:absolute;left:60px;right:60px;top:330px;display:flex;align-items:stretch;justify-content:space-between;gap:8px}}
.f-card{{flex:1;background:#111a30;border:2px solid #22314f;border-radius:20px;padding:28px 22px;text-align:center}}
.f-n{{font-size:26px;font-weight:900;opacity:.9}}
.f-name{{font-size:31px;font-weight:900;letter-spacing:.02em;margin-top:12px;color:#e8eefc}}
.f-sub{{font-size:22px;color:#8ea0c0;margin-top:12px;line-height:1.3}}
.f-arrow{{align-self:center;font-size:44px;color:#5f7196;font-weight:900}}
.f-back{{position:absolute;left:60px;right:60px;top:610px;background:#0f2a24;border:1px solid #1e6150;border-radius:16px;padding:22px 30px;font-size:30px;color:#c9f5e7;text-align:center}}
.f-back b{{color:#fff}}
</style>
<div class="scene">
  <div class="chip"><b>HOW IT WORKS</b> · one Meko datapack · three agents · one gate</div>
  <div class="f-row">{''.join(cards)}</div>
  <div class="f-back">Approved card lives in Meko → the <b>next ticket with the same root cause</b> is answered in one <span style="font-family:ui-monospace,Menlo,monospace">context_search</span> — no human touch.</div>
  <div class="cap"><span class="bar"></span><span class="txt">{caption}</span></div>
</div>"""


def findings_html(caption: str) -> str:
    return f"""<!doctype html><meta charset=utf-8><style>{CSS_BASE}
.fd-grid{{position:absolute;left:90px;right:90px;top:200px;display:grid;grid-template-columns:1fr 1fr;gap:36px}}
.fd-card{{background:#111a30;border:1px solid #22314f;border-radius:22px;padding:40px 42px}}
.fd-num{{font-size:24px;font-weight:900;letter-spacing:.14em;color:#3ee0b0}}
.fd-h{{font-size:46px;font-weight:800;margin-top:16px;line-height:1.2;letter-spacing:-.01em}}
.fd-p{{font-size:28px;color:#c4d1ea;margin-top:18px;line-height:1.45}}
.fd-p code{{font-family:ui-monospace,Menlo,monospace;color:#9db9ff;background:#0e1830;border:1px solid #22314f;border-radius:6px;padding:2px 8px;font-size:.9em}}
.fd-k{{margin-top:22px;display:flex;gap:12px;flex-wrap:wrap}}
.fd-k span{{background:#0e1830;border:1px solid #22314f;border-radius:999px;padding:8px 18px;font-size:24px;color:#9fd9c8}}
</style>
<div class="scene">
  <div class="chip"><b>TWO FINDINGS</b> that shaped the build</div>
  <div class="fd-grid">
    <div class="fd-card">
      <div class="fd-num">FINDING 01</div>
      <div class="fd-h">A Korean ticket does not retrieve the English handbook</div>
      <div class="fd-p">context_search cuts knowledge results past cosine distance 0.6. Korean queries score 0.79+ against the English handbook — so approved resolution cards are written <b>in Korean</b> and filed as KB documents (distance 0.22–0.49).</div>
      <div class="fd-k"><span>Korean query → English doc: no hit</span><span>Korean card: 0.22–0.49 ✓</span></div>
    </div>
    <div class="fd-card">
      <div class="fd-num">FINDING 02</div>
      <div class="fd-h">Promoted memories are keyword-only on Meko Cloud</div>
      <div class="fd-p">After <code>memory_promote</code> the vector distance is ≈1.0 for every query (yugabyte/meko #548) — <code>context_search</code> never returns it. Workaround: each approved card is <b>also filed as a KB document</b>, while <code>memory_promote</code> keeps it in Collective Memory.</div>
      <div class="fd-k"><span>memory_add → memory_promote</span><span>+ KB document upload</span></div>
    </div>
  </div>
  <div class="cap"><span class="bar"></span><span class="txt">{caption}</span></div>
</div>"""


def outro_html() -> str:
    return f"""<!doctype html><meta charset=utf-8><style>{CSS_BASE}
.o-wrap{{position:absolute;left:110px;top:230px;width:1700px}}
.o-h{{font-size:128px;font-weight:900;letter-spacing:-.03em;line-height:1.08}}
.o-h em{{font-style:normal;background:linear-gradient(90deg,#3ee0b0,#5b8cff);-webkit-background-clip:text;background-clip:text;color:transparent}}
.o-l{{margin-top:60px;font-size:32px;color:#c4d1ea;line-height:1.7}}
.o-l b{{color:#3ee0b0;font-family:ui-monospace,Menlo,monospace;font-weight:700}}
.o-foot{{position:absolute;left:110px;bottom:70px;font-size:26px;color:#5f7196}}
</style>
<div class="scene">
  <div class="o-wrap">
    <div class="eyebrow">Repeat Never Twice · ContextCon 2027 · Theme 02</div>
    <div class="o-h" style="margin-top:30px">Fix it once.<br><em>Every agent knows it today.</em></div>
    <div class="o-l">Live dashboard &nbsp;<b>repeat-never-twice.dodamy-official.workers.dev</b><br>
      Source &nbsp;<b>dashboard → “Source ⬇” (zip)</b><br>
      Meko datapack &nbsp;<b>contextcon-support-memory</b></div>
  </div>
  <div class="o-foot">All tickets and customers are synthetic · MIT licence</div>
</div>"""


def build_frames(scenes: list[dict]) -> None:
    FRAMES.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=EXE, args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
        for s in scenes:
            kind = s["kind"]
            if kind == "title":
                html = title_html(s["caption"])
            elif kind == "statement":
                key = s["id"]
                if key == "s02":
                    html = statement_html("The same ticket comes back —<br><span>and every new session starts from zero.</span>",
                                          "Support teams solve the same problem again and again. The fix lives in one conversation. The next agent works it out from scratch — time, tokens, customer patience.",
                                          s["caption"])
                elif key == "s03":
                    html = statement_html("One Meko datapack.<br><span>Three agents. One gate.</span>",
                                          "triage · specialist · QA — and one rule: only a fix a human approves becomes shared memory.",
                                          s["caption"])
                else:
                    html = statement_html("Reproducible for free.<br><span>Every number is in the repo.</span>",
                                          "One command seeds the datapack, one runs the benchmark, 24 offline tests pass — and a response cache protects the free-tier Meko quota.",
                                          s["caption"])
            elif kind == "flow":
                html = flow_html(s["caption"])
            elif kind == "findings":
                html = findings_html(s["caption"])
            elif kind == "outro":
                html = outro_html()
            elif kind.startswith("site-"):
                img = {
                    "site-hero": CAPTURES / "site_hero.png",
                    "site-bench": CAPTURES / "site_bench.png",
                    "site-trace": CAPTURES / "site_trace_memory.png",
                    "site-baseline": CAPTURES / "site_trace_baseline.png",
                    "site-seed": CAPTURES / "site_trace_first.png",
                    "site-approval": CAPTURES / "site_approval.png",
                    "site-meko": CAPTURES / "site_meko.png",
                }[kind]
                chip = {
                    "site-hero": "<b>LIVE DASHBOARD</b> · hero + measured result",
                    "site-bench": "<b>BENCHMARK</b> · 5 arms × 12 repeat tickets",
                    "site-trace": "<b>DECISION TRACE</b> · T-030 · With Memory",
                    "site-baseline": "<b>DECISION TRACE</b> · T-030 · Baseline (no Meko)",
                    "site-seed": "<b>FIRST-TIME TRACE</b> · T-002 · day 0 → human review",
                    "site-approval": "<b>HUMAN APPROVAL GATE</b> · 12 approved → 12 promoted",
                    "site-meko": "<b>MEKO DATAPACK</b> · collective memory · knowledge · artifacts",
                }[kind]
                html = site_scene_html(img, s["caption"], chip)
            else:
                raise ValueError(kind)
            pg.set_content(html)
            pg.wait_for_timeout(120)
            pg.screenshot(path=str(FRAMES / f"{s['id']}.png"))
        b.close()


def build_clips(scenes: list[dict], durations: dict[str, float]) -> list[Path]:
    CLIPS.mkdir(parents=True, exist_ok=True)
    clips = []
    for s in scenes:
        frame = FRAMES / f"{s['id']}.png"
        clip = CLIPS / f"{s['id']}.mp4"
        d = durations[s["id"]]
        # slow zoom (title/outro stay static)
        if s["kind"] in ("title", "outro", "flow", "findings"):
            vf = (f"scale=1920:1080,fps=30,format=yuv420p,fade=t=in:st=0:d=0.3,"
                  f"fade=t=out:st={max(0, d-0.3):.2f}:d=0.3")
        else:
            vf = ("scale=2880:1620,zoompan=z='min(1+0.00030*on,1.07)':x='iw/2-(iw/zoom/2)':"
                  "y='ih/2-(ih/zoom/2)':d=1:s=1920x1080:fps=30,format=yuv420p")
        run(["ffmpeg", "-y", "-loop", "1", "-framerate", "30", "-t", f"{d:.3f}", "-i", str(frame),
             "-vf", vf, "-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
             "-pix_fmt", "yuv420p", "-t", f"{d:.3f}", str(clip)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        clips.append(clip)
    return clips


def compose_video(scenes: list[dict], clips: list[Path], durations: dict[str, float]) -> None:
    """Chain the clips two at a time (14-way xfade in one filter graph runs out of memory)."""
    cur = clips[0]
    acc = probe_duration(cur)
    for i in range(1, len(clips)):
        out = CLIPS / f"merge_{i:02d}.mp4"
        offset = acc - XFADE
        filt = f"[0:v][1:v]xfade=transition=fade:duration={XFADE}:offset={offset:.3f}[v]"
        p = subprocess.run(["ffmpeg", "-y", "-i", str(cur), "-i", str(clips[i]),
                            "-filter_complex", filt, "-map", "[v]",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
                            "-pix_fmt", "yuv420p", "-r", "30", str(out)],
                           capture_output=True, text=True)
        if p.returncode != 0:
            print("merge failed at", i, p.stderr[-800:])
            raise SystemExit(1)
        cur = out
        acc = probe_duration(cur)
    shutil.copyfile(cur, VID / "video_only.mp4")
    print(f"video length: {acc:.2f}s")
    (VID / "timeline.json").write_text(json.dumps({"total": acc, "durations": durations}, indent=2))


def compose_audio(scenes: list[dict], total_video: float) -> None:
    # 1. narration: [LEAD silence] + voice per scene, concatenated (exactly d_i - XFADE per scene)
    seg_dir = VID / "segments"
    seg_dir.mkdir(exist_ok=True)
    segs = []
    for i, s in enumerate(scenes):
        voice = AUDIO / f"{s['id']}.mp3"
        vdur = probe_duration(voice)
        seg = seg_dir / f"{s['id']}.wav"
        # per-scene narration slot: LEAD silence + voice + fill to (d_i - XFADE) for i < last, d_last for last
        d = vdur + (LEAD + TAIL)
        slot = d - XFADE if i < len(scenes) - 1 else d
        pad = max(0.0, slot - LEAD - vdur)
        run(["ffmpeg", "-y", "-i", str(voice), "-af",
             f"adelay={int(LEAD*1000)}|{int(LEAD*1000)},apad=pad_dur={pad:.3f},atrim=0:{slot:.3f}",
             "-ar", "48000", "-ac", "2", str(seg)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        segs.append(seg)
    lst = VID / "segments.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in segs))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
         "-c:a", "pcm_s16le", str(VID / "narration.wav")],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # 2. BGM: trim the START so the track's own ending lands at the end of the video
    bgm = VID / "bgm.mp3"
    bgm_dur = probe_duration(bgm)
    trim_start = max(0.0, bgm_dur - total_video)
    run(["ffmpeg", "-y", "-ss", f"{trim_start:.3f}", "-i", str(bgm), "-t", f"{total_video:.3f}",
         "-af", f"afade=t=in:st=0:d=1.2,volume=0.16",
         "-ar", "48000", "-ac", "2", str(VID / "bgm_cut.wav")],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # 3. mix narration + bgm
    run(["ffmpeg", "-y", "-i", str(VID / "narration.wav"), "-i", str(VID / "bgm_cut.wav"),
         "-filter_complex", "[0:a]volume=1.0[n];[1:a]volume=1.0[b];[n][b]amix=inputs=2:duration=first:normalize=0[a]",
         "-map", "[a]", "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(VID / "mix.wav")],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def mux(total_video: float) -> None:
    run(["ffmpeg", "-y", "-i", str(VID / "video_only.mp4"), "-i", str(VID / "mix.wav"),
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
         str(OUT)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    shutil.copyfile(FRAMES / "s01.png", POSTER)
    print("wrote", OUT, probe_duration(OUT), "s")


def main() -> None:
    scenes = json.loads((VID / "scenes.json").read_text(encoding="utf-8"))
    durations = {s["id"]: probe_duration(AUDIO / f"{s['id']}.mp3") + LEAD + TAIL for s in scenes}
    print("scenes:", len(scenes), "estimated total:",
          sum(durations.values()) - XFADE * (len(scenes) - 1))
    build_frames(scenes)
    clips = build_clips(scenes, durations)
    compose_video(scenes, clips, durations)
    total = json.loads((VID / "timeline.json").read_text())["total"]
    compose_audio(scenes, total)
    mux(total)


if __name__ == "__main__":
    main()
