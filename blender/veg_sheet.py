""".venv/bin/python blender/veg_sheet.py out.jpg cols plik1.png[=podpis] ..."""
import sys
from PIL import Image, ImageDraw
out,cols=sys.argv[1],int(sys.argv[2]); items=[a.split('=') if '=' in a else (a,'') for a in sys.argv[3:]]
ims=[Image.open(p).convert('RGB') for p,_ in items]
w,h=ims[0].size; rows=(len(ims)+cols-1)//cols
S=Image.new('RGB',(cols*w,rows*h))
for i,(im,(p,l)) in enumerate(zip(ims,items)):
    S.paste(im,((i%cols)*w,(i//cols)*h)); d=ImageDraw.Draw(S); d.rectangle([(i%cols)*w,(i//cols)*h,(i%cols)*w+8*len(l)+10,(i//cols)*h+18],fill=(0,0,0))
    d.text(((i%cols)*w+5,(i//cols)*h+4),l,fill=(255,255,255))
S.save(out,quality=86)
