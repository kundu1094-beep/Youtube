"""Reads 1-script.md aloud into voice/1.mp3 ... 8.mp3 (Kokoro, af_heart, the channel voice, free, Apache 2.0).

Needs: pip install kokoro-onnx soundfile, plus kokoro-v1.0.onnx (as kokoro.onnx) and
voices-v1.0.bin (as voices.bin) from the kokoro-onnx GitHub releases, in the current folder.
"""
from pathlib import Path
import re, numpy as np
from kokoro_onnx import Kokoro
k=Kokoro('kokoro.onnx','voices.bin')
FIX={'Malagrida':'mˌæləɡɹˈiːdə','Pombal':'pɒmbˈæl','Candide':'kɒndˈiːd','Rousseau':'ɹuːsˈəʊ','Kant':'kˈænt','Voltaire':'vɒltˈeə'}
US={'Pombal':'pɑːmbˈɑːl','Candide':'kɑːndˈiːd','Rousseau':'ɹuːsˈoʊ','Kant':'kˈɑːnt','Voltaire':'voʊltˈɛɹ'}
YEARS={'1755':'seventeen fifty-five','1756':'seventeen fifty-six','1761':'seventeen sixty-one','November 1st':'November the first'}
def phon(t,lang):
    for a,b in YEARS.items(): t=t.replace(a,b)
    ph=k.tokenizer.phonemize(t,lang)
    f=dict(FIX,**(US if lang=='en-us' else {}))
    for w,good in f.items():
        if w in t:
            bad=k.tokenizer.phonemize(w,lang).strip()
            n=ph.count(bad)
            if n!=t.count(w): print('CHECK',lang,w,bad,'|',ph)
            ph=ph.replace(bad,good)
    return ph
def say(t,voice,lang,speed=.92):
    return k.create(phon(t,lang),voice=voice,speed=speed,lang=lang,is_phonemes=True)
import soundfile as sf
P=str(Path(__file__).parent)
body=open(P+'/1-script.md').read().split('---',1)[1]
tot=0
for part in re.split(r'^### ',body,flags=re.M)[1:]:
    n=int(part.split('.')[0]); paras=[l.strip() for l in part.splitlines()[1:] if l.strip() and not l.startswith('`')]
    o=[]
    for p in paras:
        a,sr=say(p.replace('"',''),'af_heart','en-us'); o+=[a,np.zeros(int(sr*.55),dtype=a.dtype)]
    a=np.concatenate(o[:-1]); sf.write(f'{P}/voice/{n}.mp3',a,sr); tot+=len(a)/sr
    print(n,len(paras),'paras',round(len(a)/sr,1),'s')
print('total',round(tot,1))
