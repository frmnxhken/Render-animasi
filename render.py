"""
Mode test:
  python3 render.py test psikologi-diskon-3d.html 1,5,9
Mode full (otomatis pakai audio base64 di dalam HTML):
  python3 render.py full psikologi-diskon-3d.html keluaran.mp4 [fps]
"""
import base64
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time
from playwright.sync_api import sync_playwright

mode = sys.argv[1]
html_path = pathlib.Path(sys.argv[2]).resolve()
html_uri = html_path.as_uri()


def extract_embedded_audio(html_file: pathlib.Path, tmp_dir: str):
    content = html_file.read_text(encoding="utf-8", errors="ignore")
    m = re.search(r'src="data:audio/([^;]+);base64,([^"]+)"', content)
    if not m:
        return None
    fmt, b64 = m.group(1), m.group(2)
    ext = {"mpeg": "mp3", "mp4": "m4a", "wav": "wav", "ogg": "ogg"}.get(fmt, "mp3")
    out_audio = os.path.join(tmp_dir, f"embedded.{ext}")
    with open(out_audio, "wb") as f:
        f.write(base64.b64decode(b64))
    return out_audio


with sync_playwright() as p:
    browser = p.chromium.launch(
        args=[
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--use-angle=swiftshader",
            "--enable-unsafe-swiftshader",
            "--ignore-gpu-blocklist",
        ]
    )
    page = browser.new_page(viewport={"width": 1080, "height": 1920})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(html_uri, wait_until="networkidle")
    page.evaluate(
        "async () => { await document.fonts.load('800 54px Poppins'); await document.fonts.ready; }"
    )
    if errors:
        browser.close()
        sys.exit("\n".join(errors))

    def shot(t: float) -> bytes:
        data_url = page.evaluate(f"frame({t:.4f});o.toDataURL('image/jpeg', 0.90)")
        return base64.b64decode(data_url.split(",", 1)[1])

    if mode == "test":
        ts = [float(x) for x in sys.argv[3].split(",")]
        for i, t in enumerate(ts):
            with open(f"f{i:02d}.jpg", "wb") as f:
                f.write(shot(t))
        rows = (len(ts) + 4) // 5
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", "f%02d.jpg",
                "-vf", f"scale=360:-1,tile=5x{rows}",
                "-frames:v", "1", "sheet.jpg",
            ],
            check=True,
        )
        print("sheet.jpg selesai", flush=True)
    else:
        out_mp4 = sys.argv[3]
        fps = int(sys.argv[4]) if len(sys.argv) > 4 else 30
        dur = float(page.evaluate("DUR"))
        total_frames = int(dur * fps)

        with tempfile.TemporaryDirectory() as tmp_dir:
            audio = extract_embedded_audio(html_path, tmp_dir)
            if not audio:
                browser.close()
                sys.exit("Audio base64 tidak ditemukan di dalam file HTML.")

            tmp_mp4 = os.path.join(tmp_dir, "tmp.mp4")
            ff = subprocess.Popen(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-f", "image2pipe", "-framerate", str(fps), "-i", "-",
                    "-i", audio,
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                    "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "160k",
                    "-shortest", tmp_mp4,
                ],
                stdin=subprocess.PIPE,
            )
            t0 = time.time()
            for n in range(total_frames):
                ff.stdin.write(shot(n / fps))
                if n > 0 and n % 150 == 0:
                    pct = n / total_frames * 100
                    print(f"Progress: {n}/{total_frames} ({pct:.1f}%) - {time.time()-t0:.1f}s", flush=True)
            ff.stdin.close()
            assert ff.wait() == 0, "FFmpeg gagal"
            os.replace(tmp_mp4, out_mp4)
            print(f"Selesai: {out_mp4} ({total_frames} frame @ {fps}fps dalam {time.time()-t0:.1f}s)", flush=True)

    browser.close()
