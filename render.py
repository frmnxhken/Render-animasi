"""python render.py [video.html] [hasil.mp4]
Audio diambil langsung dari HTML (data:audio base64)."""
import os, re, sys, base64, pathlib, subprocess
from multiprocessing import Pool
from playwright.sync_api import sync_playwright

HTML = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else 'video.html').resolve()
OUT = sys.argv[2] if len(sys.argv) > 2 else 'hasil.mp4'
ARGS = ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']


def buka(p):
    b = p.chromium.launch(args=ARGS)
    pg = b.new_page()
    pg.goto(HTML.as_uri())
    pg.evaluate("document.fonts.load('800 60px Poppins')")
    return b, pg


def render(job):
    k, K, total = job
    with sync_playwright() as p:
        b, pg = buka(p)
        a, z = total * k // K, total * (k + 1) // K
        ff = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'image2pipe', '-framerate', '30', '-i', '-',
                               '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21', '-pix_fmt', 'yuv420p',
                               f'part-{k:02}.mp4'], stdin=subprocess.PIPE)
        for i in range(a, z):
            url = pg.evaluate(f"frame({i / 30});o.toDataURL('image/jpeg',.92)")
            ff.stdin.write(base64.b64decode(url.split(',')[1]))
            if (i - a) % 100 == 0:
                print(f'bagian {k}: {i - a}/{z - a}', flush=True)
        ff.stdin.close()
        assert ff.wait() == 0
        b.close()


if __name__ == '__main__':
    m = re.search(r'data:audio/[\w-]+;base64,([A-Za-z0-9+/=]+)', HTML.read_text(encoding='utf-8'))
    if not m:
        sys.exit('Audio tidak ditemukan di HTML')
    pathlib.Path('audio.bin').write_bytes(base64.b64decode(m.group(1)))
    with sync_playwright() as p:
        b, pg = buka(p)
        total = int(pg.evaluate('DUR') * 30)
        b.close()
    K = max(2, os.cpu_count() or 2)
    with Pool(K) as pool:
        pool.map(render, [(k, K, total) for k in range(K)])
    pathlib.Path('list.txt').write_text(''.join(f"file 'part-{k:02}.mp4'\n" for k in range(K)))
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', 'list.txt', '-i', 'audio.bin',
                    '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', '-shortest', OUT],
                   check=True)
    print('Selesai:', OUT)
