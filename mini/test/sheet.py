import sys, glob, os
from PIL import Image, ImageDraw
src=sys.argv[1]; dst=sys.argv[2]; names=sorted(glob.glob(src+'/*.raw'), key=lambda p:int(os.path.basename(p).split('_')[0]))
if len(sys.argv)>3: names=[n for n in names if any(k in n for k in sys.argv[3:])]
Z=4; cols=2; pad=18
rows=(len(names)+cols-1)//cols
sheet=Image.new('RGB',(cols*(128*Z+10)+10, rows*(64*Z+pad+8)+8),(25,25,28)); d=ImageDraw.Draw(sheet)
for i,n in enumerate(names):
    raw=open(n,'rb').read(); im=Image.frombuffer('RGBA',(128,64),raw,'raw','BGRA',0,1).convert('RGB')
    # the panel gamma makes dim values darker; show roughly what the eye sees
    im=im.resize((128*Z,64*Z),Image.NEAREST)
    x=10+(i%cols)*(128*Z+10); y=8+(i//cols)*(64*Z+pad+8)
    d.text((x,y),os.path.basename(n)[:-4],fill=(200,200,200)); sheet.paste(im,(x,y+pad-4))
sheet.save(dst); print(dst, sheet.size)
