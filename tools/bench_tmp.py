import sys,time,pathlib,os
sys.path[:0]=["src"]
import av
from PIL import Image, ImageChops
from random import Random
from srstudio.graphics2 import wall_video as v, video_export as e
r=Random(1); base=Image.frombytes("RGB",(480,270),bytes(r.randrange(256) for _ in range(480*270*3))).resize((3840,2160),Image.Resampling.BICUBIC)
frames=[ImageChops.offset(base,i*6,0) for i in range(8)]
print("cpus",os.cpu_count())
t=time.time()
for i in range(40): av.VideoFrame.from_image(frames[i%8]).reformat(format="yuv420p")
print("converter",round((time.time()-t)/40*1000),"ms")
for kind in ("SLICE","FRAME","AUTO"):
    for preset in ("veryfast","superfast","ultrafast"):
        w=e.Mp4Writer(pathlib.Path("a.mp4"),(3840,2160)); w._stream.thread_type=kind; w._stream.options={"preset":preset,"crf":"20","profile":"high"}
        t=time.time()
        for i in range(60): w.write(frames[i%8])
        w.close(); print(kind,preset,w._stream.codec_context.thread_count,round((time.time()-t)/60*1000),"ms",os.path.getsize("a.mp4")//1000,"KB")
