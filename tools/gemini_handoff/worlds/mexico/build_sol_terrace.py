"""Build the Estadio del Sol terrace and resurface the existing playing mesh."""
import argparse
from collections import defaultdict
from io import BytesIO
import json
import math
from pathlib import Path
import random
import struct

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def encode_image(image, kind, **options):
    output = BytesIO()
    image.save(output, kind, **options)
    return output.getvalue()


def glb(doc, binary):
    doc['buffers'] = [{'byteLength': len(binary)}]
    text = json.dumps(doc, separators=(',', ':')).encode()
    text += b' ' * (-len(text) % 4)
    binary += bytes(-len(binary) % 4)
    return (struct.pack('<4sII', b'glTF', 2, 28+len(text)+len(binary)) +
            struct.pack('<I4s', len(text), b'JSON') + text +
            struct.pack('<I4s', len(binary), b'BIN\0') + binary)


def turf(source):
    data = source.read_bytes()
    length, = struct.unpack_from('<I', data, 12)
    doc = json.loads(data[20:20+length]); raw = data[28+length:]
    rng = np.random.default_rng(26)
    grain = rng.normal(0, 4, (256,256,1))
    image = Image.fromarray(np.clip(np.array([67,123,84])+grain,0,255).astype('uint8'))
    grass = encode_image(image, 'JPEG', quality=83)
    binary = bytearray(); image_view = doc['images'][0]['bufferView']
    for index, view in enumerate(doc['bufferViews']):
        offset = view.get('byteOffset', 0); size = view['byteLength']
        content = grass if index == image_view else raw[offset:offset+size]
        binary.extend(bytes(-len(binary)%4)); view.update(byteOffset=len(binary),byteLength=len(content)); binary.extend(content)
    for i, factor in [(1,[.86,.91,.88,1]),(2,[1,1,1,1])]:
        doc['materials'][i]['pbrMetallicRoughness']['baseColorFactor'] = factor
    return glb(doc,bytes(binary))


def banner():
    image=Image.new('RGB',(1536,160),'#073e3d'); pen=ImageDraw.Draw(image)
    yellow='#ffbd53'; ivory='#fff1d5'; red='#dc513e'; mint='#6cccb0'
    for x in range(-60,1600,64):
        pen.line([(x,146),(x+16,130),(x+32,146),(x+48,130),(x+64,146)],fill=mint,width=3)
    for x in (74,1458):
        for k in range(16):
            a=k*math.pi/8
            points=[(x+rad*math.cos(a+da),70+rad*math.sin(a+da)) for da,rad in [(-.11,32),(0,57),(.11,32)]]
            pen.polygon(points,fill=yellow if k%2==0 else red)
        pen.ellipse((x-25,45,x+25,95),outline=ivory,width=7)
    font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial Black.ttf',83)
    pen.text((768,64),'MÉXICO   /   ESTADIO DEL SOL',font=font,anchor='mm',fill=ivory,stroke_width=0)
    pen.rectangle((0,151,512,159),fill=mint);pen.rectangle((512,151,1024,159),fill=ivory);pen.rectangle((1024,151,1536,159),fill=red)
    return image


def terrace():
    # A single joined mesh uses two materials per instance. Raked tiers face +Z.
    pos=[]; normals=[]; colors=[]; uvs=[]; faces=defaultdict(list)
    def quad(points, rgb, text=False):
        start=len(pos); v=np.asarray(points,dtype=float); n=np.cross(v[1]-v[0],v[2]-v[0]); n/=max(np.linalg.norm(n),1e-8)
        pos.extend(points);normals.extend([n]*4)
        color=[round((int(rgb[i:i+2],16)/255)**2.2*255) for i in (0,2,4)]+[255]
        colors.extend([color]*4);uvs.extend([(0,1),(1,1),(1,0),(0,0)]);faces[int(text)].extend(start+i for i in (0,1,2,0,2,3))
    def box(x,y,z,w,h,d,color):
        a,b=x-w/2,x+w/2;c,e=y,y+h;f,g=z-d/2,z+d/2
        quad([(a,c,g),(b,c,g),(b,e,g),(a,e,g)],color);quad([(b,c,f),(a,c,f),(a,e,f),(b,e,f)],color)
        quad([(a,e,g),(b,e,g),(b,e,f),(a,e,f)],color);quad([(a,c,f),(a,c,g),(a,e,g),(a,e,f)],color);quad([(b,c,g),(b,c,f),(b,e,f),(b,e,g)],color)
    jade='125c55'; dark='173e42'; warm='d78b54'; cream='f5e4bd'; red='bc4c3a'; rng=random.Random(26)
    for row in range(8):
        z=-(row+.5)*1.37;y=.62+row*.78
        box(0,0,z,65,y,1.37,jade if row%2 else dark)
        for aisle in (-27,-13.5,0,13.5,27):box(aisle,y,z,1.25,.045,1.36,'f4c989')
        for col in range(76):
            x=(col-37.5)*.84
            if min(abs(x-a) for a in (-27,-13.5,0,13.5,27))<.85:continue
            # Jersey outlines, hair and faces read separately at pitch level.
            x+=rng.uniform(-.09,.09);height=rng.uniform(.47,.71);z1=z+rng.uniform(-.09,.09)
            shirt=rng.choice(['16896e','f8e3b5','da513c','0d6657','eca841','4a91af'])
            quad([(x-.23,y,z1),(x+.23,y,z1),(x+.32,y+height*.76,z1),(x+.13,y+height,z1)],shirt)
            quad([(x-.23,y,z1),(x+.13,y+height,z1),(x-.14,y+height,z1),(x-.3,y+height*.74,z1)],shirt)
            skin=rng.choice(['9b654d','cca37b','bb8259','e3b885']);box(x,y+height,z1,.24,.24,.19,skin);box(x,y+height+.19,z1-.02,.25,.083,.21,'573c35')
    box(0,0,.18,65,.71,.4,'e7b065'); box(0,6.65,-11.2,65,.42,.55,'dead66')
    for x in (-29,-22,-15,-8,-1,6,13,20,27):
        box(x,0,-11.55,.39,10.3,.5,jade)
    # Scalloped canvas roof panels, lifted ribs, and deep contrasting fascia.
    for i in range(10):
        left=-32.5+6.5*i
        for k in range(6):
            t=k/6;u=(k+1)/6
            x0=left+6.5*t;x1=left+6.5*u
            h0=9.35+.83*math.sin(math.pi*t);h1=9.35+.83*math.sin(math.pi*u)
            z0=-3.1-.9*math.sin(math.pi*t);z1=-3.1-.9*math.sin(math.pi*u)
            quad([(x0,h0,z0),(x1,h1,z1),(x1,h1+.48,-12.7),(x0,h0+.48,-12.7)], cream if i%2==0 else 'ead3a3')
            quad([(x0,h0-.54,z0),(x1,h1-.54,z1),(x1,h1,z1),(x0,h0,z0)],jade if i%2==0 else warm)
        box(left,9.33,-7.8,.12,.13,9.8,'cd8a52')
    for x in (-23.5,0,23.5):
        box(x,6.15,-10.65,.12,5.4,.12,dark)
        for i,color in enumerate((jade,cream,red)):
            a=x+.06+i*.64;b=a+.65;yy=11.48+.1*math.sin(i); zz=-10.62+.13*i
            quad([(a,yy-1.08,zz),(b,yy-1.04,zz+.1),(b,yy,zz+.1),(a,yy+.05,zz)],color)
    # Pitch-facing fascia and two tunnel-side supporter banners share one atlas.
    for x in (-21.5,0,21.5):
        quad([(x-9,.17,.41),(x+9,.17,.41),(x+9,1.57,.41),(x-9,1.57,.41)],'ffffff',True)
    panel=banner(); doc={'asset':{'version':'2.0','generator':'Mexico Estadio del Sol'},'scenes':[{'nodes':[0]}],'scene':0,'nodes':[{'name':'Tribuna del Sol','mesh':0}],'meshes':[{'primitives':[]}],'bufferViews':[],'accessors':[]};buf=bytearray()
    def view(data,target=None):
        buf.extend(bytes(-len(buf)%4));v={'buffer':0,'byteOffset':len(buf),'byteLength':len(data)}
        if target:v['target']=target
        doc['bufferViews'].append(v);buf.extend(data);return len(doc['bufferViews'])-1
    def accessor(items,dtype,component,shape,target):
        arr=np.array(items,dtype=dtype);a={'bufferView':view(arr.tobytes(),target),'componentType':component,'count':len(arr),'type':shape}
        if items is pos:a.update(min=arr.min(axis=0).tolist(),max=arr.max(axis=0).tolist())
        if items is colors:a['normalized']=True
        doc['accessors'].append(a);return len(doc['accessors'])-1
    attrs={'POSITION':accessor(pos,'<f4',5126,'VEC3',34962),'NORMAL':accessor(normals,'<f4',5126,'VEC3',34962),'COLOR_0':accessor(colors,'u1',5121,'VEC4',34962),'TEXCOORD_0':accessor(uvs,'<f4',5126,'VEC2',34962)}
    for i in (0,1):doc['meshes'][0]['primitives'].append({'attributes':attrs,'indices':accessor(faces[i],'<u2',5123,'SCALAR',34963),'material':i})
    assert len(pos)<65536
    doc['images']=[{'bufferView':view(encode_image(panel,'PNG',optimize=True)),'mimeType':'image/png'}];doc['textures']=[{'source':0}];doc['materials']=[{'name':'Terrace enamel and canvas','doubleSided':True,'pbrMetallicRoughness':{'metallicFactor':0,'roughnessFactor':.91}},{'name':'Woven supporter banner','doubleSided':True,'pbrMetallicRoughness':{'baseColorTexture':{'index':0},'metallicFactor':0,'roughnessFactor':.93}}]
    return glb(doc,bytes(buf))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('pitch',type=Path);p.add_argument('output',type=Path);args=p.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    (args.output/'tribuna.glb').write_bytes(terrace());(args.output/'pitch.glb').write_bytes(turf(args.pitch))
