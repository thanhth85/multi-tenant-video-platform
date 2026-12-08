"""Create tiny, reproducible 30-FPS H.264 Baseline fixtures. Not a scale result."""
from pathlib import Path
import subprocess
root=Path(__file__).resolve().parents[2]/'videos';root.mkdir(exist_ok=True)
for n in range(1,5):
    target=root/f'sample{n}.mp4'
    subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-f','lavfi',
        '-i',f'testsrc2=size=640x360:rate=30,format=yuv420p','-t','10',
        '-c:v','libx264','-profile:v','baseline','-preset','veryfast','-pix_fmt','yuv420p',
        '-g','30','-bf','0',str(target)],check=True)
    print(target)
