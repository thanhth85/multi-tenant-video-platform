"""Check whether a fixture can be sent by FFmpeg without re-encoding."""
import json
import subprocess


def compatible(path):
    try:
        out = subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
            '-show_entries','stream=codec_name,pix_fmt,profile','-of','json',str(path)], timeout=8)
        stream = json.loads(out)['streams'][0]
        return (stream.get('codec_name') == 'h264' and stream.get('pix_fmt') == 'yuv420p'
                and stream.get('profile') in ('Constrained Baseline','Baseline','Main'))
    except (OSError, ValueError, IndexError, KeyError, subprocess.SubprocessError):
        return False
