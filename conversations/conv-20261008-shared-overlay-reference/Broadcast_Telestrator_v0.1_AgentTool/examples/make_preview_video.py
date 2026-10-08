"""Four-phase illustrative freeze preview; video is NOT a tracked match replay."""
from pathlib import Path
import subprocess

out=Path(__file__).resolve().parent
stages=[('spatial',0.8),('highlight',0.9),('paths',1.1),('explain',1.8)]
manifest=out/'preview_sequence.ffconcat'
lines=['ffconcat version 1.0']
for name,duration in stages:
    lines+= [f"file '{(out/f'illustrative_{name}.png').as_posix()}'",f"duration {duration}"]
lines+=[f"file '{(out/'illustrative_explain.png').as_posix()}'"]
manifest.write_text('\n'.join(lines)+'\n',encoding='utf8')
subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-safe','0','-f','concat','-i',str(manifest),'-vf','fps=24,format=yuv420p','-c:v','libx264','-crf','20','-movflags','+faststart',str(out/'illustrative_freeze_preview.mp4')],check=True)
print(out/'illustrative_freeze_preview.mp4')
