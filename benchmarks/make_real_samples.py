"""Writes the real sample files. Every byte comes from software this project did not write."""
import io, gzip, os, random, struct, sys, datetime
from pathlib import Path
R=random.Random(20261227); out=Path('/out')
def put(fmt,i,data):
    d=out/fmt/'samples'; d.mkdir(parents=True,exist_ok=True); (d/f'sample_{i:02d}.bin').write_bytes(data)
words=lambda n:' '.join(R.choice('delta river stone ledger amber cable north orbit paper quartz signal tower'.split()) for _ in range(n))
from PIL import Image
def img(mode,w,h):
    im=Image.new(mode,(w,h)); bands=len(im.getbands())
    im.putdata([tuple(R.randrange(256) for _ in range(bands)) if bands>1 else R.randrange(256) for _ in range(w*h)]); return im
def save(im,f,**k):
    b=io.BytesIO(); im.save(b,f,**k); return b.getvalue()
for i in range(8):
    w,h=R.randrange(3,10),R.randrange(3,10)
    put('bmp',i,save(img('RGB',w,h),'BMP'))
    put('png',i,save(img('L',w,h),'PNG'))
    put('tga',i,save(img('RGB',w,h),'TGA'))
    b=io.BytesIO()
    with gzip.GzipFile(filename='',mode='wb',fileobj=b,mtime=R.randrange(10**9,2*10**9)) as g: g.write(words(R.randrange(8,60)).encode())
    put('gzip',i,b.getvalue())
import bson
for i in range(8):
    put('bson',i,bson.encode({'name':words(R.randrange(1,6)),'count':R.randrange(10**6),'ratio':R.random(),'ok':R.random()<.5}))
import dbf
for i in range(8):
    p=f'/tmp/t{i}.dbf'; t=dbf.Table(p,'name C(12); qty N(6,0)',codepage='cp437'); t.open(dbf.READ_WRITE)
    for _ in range(R.randrange(2,9)): t.append((words(1),R.randrange(99999)))
    t.close(); put('dbf',i,open(p,'rb').read())
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization as S
import base64
for i in range(8):
    k=rsa.generate_private_key(65537,[1024,2048][i%2]).public_key().public_bytes(S.Encoding.OpenSSH,S.PublicFormat.OpenSSH)
    put('ssh_public_key',i,base64.b64decode(k.split()[1]))
import soundfile, numpy as np
for i in range(8):
    n=R.randrange(20,160); b=io.BytesIO(); soundfile.write(b,np.array([R.uniform(-.9,.9) for _ in range(n)]),R.choice([8000,16000,44100]),format='AU',subtype='PCM_16'); put('au',i,b.getvalue())
import subprocess
for i in range(8):
    d=Path(f'/tmp/c{i}'); d.mkdir(); names=[]
    for j in range(R.randrange(1,4)):
        n=f'{R.choice(["log","data","note"])}{j}.txt'; (d/n).write_text(words(R.randrange(1,8))); os.utime(d/n,(1.7e9+i*1000+j,)*2); names.append(n)
    put('cpio_old_le',i,subprocess.run(['cpio','-o','-H','bin','--quiet'],input='\n'.join(names).encode(),cwd=d,capture_output=True,check=True).stdout)
import dpkt
for i in range(8):
    b=io.BytesIO(); w=dpkt.pcap.Writer(b,linktype=101)
    for j in range(R.randrange(1,5)):
        u=dpkt.udp.UDP(sport=R.randrange(1024,60000),dport=53,data=words(R.randrange(1,5)).encode()); u.ulen=len(u)
        ip=dpkt.ip.IP(src=bytes([10,0,0,R.randrange(1,250)]),dst=b'\x0a\0\0\1',p=17,data=u,id=R.randrange(65536)); ip.len=len(ip); w.writepkt(bytes(ip),ts=1.7e9+R.random()*1000)
    put('pcap',i,b.getvalue())
for p in sorted(out.iterdir()): print(p.name,[f.stat().st_size for f in sorted((p/'samples').iterdir())])
import importlib.metadata as m; print({k:m.version(k) for k in ('pillow','pymongo','dbf','cryptography','soundfile','dpkt')},sys.version)
