"""Record and caption five live dashboard interactions in a disposable browser workspace."""

import argparse
import json
import re
import subprocess
from pathlib import Path

import imageio_ffmpeg
from playwright.sync_api import expect, sync_playwright

from domproof import rail

OUT = Path(".domproof/live-demo")
SIZE = {"width": 1440, "height": 810}
SCENES = [
    ("TRAIN LOOKUP", "Identify train 12002 on Indian Railways without signing in."),
    ("SOURCE CHECK", "Compare the exact number and name on the railway website."),
    ("CHANGED INPUT", "Ask for train 12951 in plain English and check the new result."),
    ("PYPI", "Look up the published version of the requests package."),
    ("GITHUB", "Search public Python repositories for railway timetables."),
]


def capture(url):
    OUT.mkdir(parents=True, exist_ok=True)
    results = []
    state = None
    with sync_playwright() as pw, pw.chromium.launch(channel="chrome") as b:
        for i in range(5):
            ctx = b.new_context(
                viewport=SIZE, record_video_dir=OUT, record_video_size=SIZE, storage_state=state
            )
            p = ctx.new_page()
            p.set_default_timeout(30000)
            if i != 1:
                p.goto(url)
                p.get_by_text("API connected").wait_for()

            def wait(ms=700, p=p):
                p.wait_for_timeout(ms)

            def click(name, exact=True, p=p):
                btn = p.get_by_role("button", name=name, exact=exact).first
                btn.hover()
                wait(320)
                btn.click()

            def status(name, p=p):
                expect(p.locator("dialog .badge")).to_have_text(name, timeout=45000)

            if i == 1:

                def guard(route):
                    req = route.request
                    if (
                        req.method == "GET"
                        and req.url.startswith(rail.ORIGIN + "/")
                        and req.resource_type
                        in {"document", "stylesheet", "script", "xhr", "fetch"}
                    ):
                        return route.continue_()
                    return route.abort()

                p.route("**/*", guard)
                p.goto(rail.URL, wait_until="domcontentloaded")
                field = p.get_by_placeholder(rail.LABEL, exact=True)
                wait(850)
                field.fill("12002")
                field.press("ArrowRight")
                label = results[0]["result"][0]["name"]
                p.locator("ul.ui-autocomplete:visible li").get_by_text(label, exact=True).wait_for()
                wait(3000)
                p.screenshot(path=OUT / "source.png")
                results.append({"source": p.url, "confirmed": label})
            else:
                wait()
                if i == 2:
                    p.get_by_label("Natural language request").press_sequentially(
                        "Find train 12951", delay=90
                    )
                    click("Run")
                else:
                    click(
                        {0: "Indian Railways", 3: "PyPI package", 4: "GitHub repositories"}[i],
                        False,
                    )
                    field = p.locator("input[name=query]")
                    field.fill("")
                    field.press_sequentially(
                        {0: "12002", 3: "requests", 4: "railway timetable language:Python"}[i],
                        delay=55,
                    )
                    if i == 4:
                        p.locator("select[name=limit]").select_option("2")
                    wait(950)
                    click("Start run")
                status("Completed")
                wait(2400)
                run = p.request.get(url + "/api/runs").json()[0]
                assert run["result"] and run["site"] in {"rail", "github", "pypi"}
                results.append(
                    {
                        k: run[k]
                        for k in (
                            "site",
                            "version",
                            "created",
                            "id",
                            "state",
                            "result",
                            "cloud_calls",
                        )
                    }
                )
            print(results[-1], flush=True)
            state = ctx.storage_state()
            video = p.video
            ctx.close()
            video.save_as(OUT / f"{i}.webm")
            video.delete()
    (OUT / "checks.json").write_text(json.dumps(results, indent=2) + "\n")


def render(out):
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    for i, (title, caption) in enumerate(SCENES):
        src = OUT / f"{i}.webm"
        info = subprocess.run(
            [ff, "-i", str(src)], capture_output=True, text=True, check=False
        ).stderr
        duration = float(re.search(r"Duration: 00:00:([\d.]+)", info)[1])
        sub = OUT / f"{i}.ass"
        sub.write_text(f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1440
PlayResY: 900
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Section,DejaVu Sans,21,&H00C7E688,&H00000000,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,4,30,0,0,1
Style: Copy,DejaVu Sans,27,&H00FFFFFF,&H00000000,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,4,30,0,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:12.00,Section,,0,0,0,,{{\\pos(32,855)}}0{i + 1}   /   {title}
Dialogue: 0,0:00:00.00,0:00:12.00,Copy,,0,0,0,,{{\\pos(410,855)}}{caption}
""")
        vf = f"setpts={11.85 / duration}*(PTS-STARTPTS),fps=25,tpad=stop_mode=clone:stop_duration=1,pad=1440:900:0:0:0x101f2d,drawbox=0:810:{288 * (i + 1)}:4:0x88e6c7:t=fill,ass={sub}"
        subprocess.run(
            [
                ff,
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(src),
                "-vf",
                vf,
                "-frames:v",
                "300",
                "-an",
                "-c:v",
                "libx264",
                "-threads",
                "2",
                "-preset",
                "veryfast",
                "-crf",
                "17",
                "-pix_fmt",
                "yuv420p",
                str(OUT / f"{i}.mp4"),
            ],
            check=True,
        )
    clips = OUT / "clips.txt"
    clips.write_text("".join(f"file '{i}.mp4'\n" for i in range(5)))
    subprocess.run(
        [
            ff,
            "-loglevel",
            "error",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(clips),
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            str(out),
        ],
        check=True,
    )


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--url", default="http://127.0.0.1:8097")
    args.add_argument("--render-only", action="store_true")
    args.add_argument("--out", type=Path, default=Path("demo.mp4"))
    config = args.parse_args()
    if not config.render_only:
        capture(config.url)
    render(config.out)
