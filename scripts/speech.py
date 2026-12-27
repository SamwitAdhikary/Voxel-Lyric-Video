# SPDX-License-Identifier: GPL-3.0-or-later
"""Lyric tools, started by vlv.py:  speech.py transcribe|align <project> <models> [language]"""
import json, os, re, sys, unicodedata
import numpy as np, soundfile as sf
for s in (sys.stdout, sys.stderr): s.reconfigure(encoding='utf-8', errors='replace')
cmd, P, M = sys.argv[1:4]; lang = sys.argv[4] if len(sys.argv) > 4 else 'hi'; SR = 16000; TH = max(1, min(8, (os.cpu_count() or 4)//2))
path = lambda n: os.path.join(P, n)

def to16(x, r):
    import subprocess, imageio_ffmpeg
    q = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-v', 'error', '-f', 'f32le', '-ar', str(r), '-ac', '1', '-i', '-', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-'], input=x.astype('<f4').tobytes(), capture_output=True, check=True)
    return np.frombuffer(q.stdout, '<f4').copy()
def audio():
    """-> full mix and isolated vocals, both 16 kHz mono"""
    x, r = sf.read(path('clip.wav'), dtype='float32', always_2d=True); mix = to16(x.mean(1), r); v = path('vocals.wav')
    if not os.path.exists(v) or os.path.getmtime(v) < os.path.getmtime(path('clip.wav')):
        import sherpa_onnx as so; print('Isolating the vocals...', flush=True)
        c = so.OfflineSourceSeparationConfig(model=so.OfflineSourceSeparationModelConfig(uvr=so.OfflineSourceSeparationUvrModelConfig(model=os.path.join(M, 'separate.onnx')), num_threads=TH))
        o = so.OfflineSourceSeparation(c).process(sample_rate=r, samples=np.ascontiguousarray(x.T)); sf.write(v, to16(np.array(o.stems[0].data).mean(0), o.sample_rate), SR)
    return mix, sf.read(v, dtype='float32')[0]
def cuts(x, lo, hi):
    """Split points at quiet moments, every lo..hi seconds"""
    h = SR//10; e = np.array([np.sqrt((x[i:i+3*h]**2).mean()) for i in range(0, max(1, len(x)-h), h)]); D = len(x)/SR; c = [0.0]
    while D-c[-1] > hi: a, b = int((c[-1]+lo)*10), int((c[-1]+hi)*10); c.append((a+int(np.argmin(e[a:b])))/10+.15)
    return c+[D]
def stamp(t): return f'{int(t//60)}:{t%60:04.1f}'

def transcribe():
    import sherpa_onnx as so
    if os.path.exists(path('lyrics.txt')): sys.exit('ERROR: lyrics.txt already exists. Rename or delete it to transcribe again.')
    mix, voc = audio(); w = os.path.join(M, 'whisper', 'turbo-'); r = so.OfflineRecognizer.from_whisper(w+'encoder.int8.onnx', w+'decoder.int8.onnx', w+'tokens.txt', language=lang, num_threads=TH)
    def hear(x):
        if np.sqrt((x**2).mean()) < .004: return ''
        s = r.create_stream(); s.accept_waveform(SR, x); r.decode_stream(s); t = s.result.text.strip(); q = t.split()
        return '' if len(q) > 5 and len(set(q)) <= len(q)//4 else t      # the same word over and over = no real singing
    out = ['# Lyrics heard by Whisper. CHECK EVERY WORD: singing is often misheard.', '# One line per phrase. Fix spelling, delete words that are not sung, add missing ones, keep the order.',
           '# Lines starting with # are ignored. "also heard" is a second guess from the isolated vocals.', '']; c = cuts(voc, 6, 16)
    for a, b in zip(c, c[1:]):
        i, j = int(a*SR), int(b*SR); t, v = hear(mix[i:j]), hear(voc[i:j]); print(f'[{stamp(a)}] {t or "(no words)"}', flush=True)
        if t or v: out.append(f'[{stamp(a)}] {t or v}')
        if v and t and v != t: out.append('#    also heard: '+v)
    open(path('lyrics.txt'), 'w', encoding='utf-8').write('\n'.join(out)+'\n'); print('Wrote', path('lyrics.txt'))

def align():
    import onnxruntime as ort
    lines = [re.sub(r'^\s*\[[\d:.]+\]\s*', '', l).strip() for l in open(path('lyrics.txt'), encoding='utf-8-sig') if not l.lstrip().startswith('#')]; W = []; show = []
    for n, l in enumerate(x for x in lines if x):          # "sung words | words shown on screen" lets the screen use another script
        a, bar, b = l.partition('|'); a, b = a.split(), b.split() if bar else a.split()
        if len(a) != len(b): sys.exit(f'ERROR: both sides of | need the same number of words ({len(a)} and {len(b)}): {l}')
        W += [(w, n) for w in a]; show += b
    if not W: sys.exit('ERROR: lyrics.txt has no words')
    ids = {}
    for l in open(os.path.join(M, 'align', 'tokens.txt'), encoding='utf-8'): a, b = l.rstrip('\n').rsplit(' ', 1); ids[a] = int(b)
    def norm(t): return [c for c in unicodedata.normalize('NFD', t.lower()).replace('\u093c', '').replace('\u0901', '\u0902') if c in ids and not c.isspace() and unicodedata.category(c)[0] in 'LMN']
    toks = []; own = []; BL = 0; bad = [w for w, _ in W if not norm(w)]
    if bad: sys.exit('ERROR: these words cannot be timed, write them in letters: '+' '.join(bad))
    for i, (w, _) in enumerate(W):
        if i: toks.append(ids[' ']); own.append(-1)
        for c in norm(w): toks.append(ids[c]); own.append(i)
    o = ort.SessionOptions(); o.intra_op_num_threads = TH; m = ort.InferenceSession(os.path.join(M, 'align', 'model.int8.onnx'), o, providers=['CPUExecutionProvider']); mix, voc = audio(); D = len(mix)/SR
    def times(x):
        E = []; c = cuts(voc, 12, 22)
        for a, b in zip(c, c[1:]):
            a0, b0 = max(0, a-1), min(D, b+1); y = x[int(a0*SR):int(b0*SR)]; y = (y-y.mean())/(y.std()+1e-5); L = m.run(None, {'x': y[None].astype('f')})[0][0]; L = L-np.logaddexp.reduce(L, axis=1, keepdims=True)
            t = a0+np.arange(len(L))*(b0-a0)/len(L); k = (t >= a)&(t < b); E += list(zip(t[k], L[k]))
        t = np.array([q[0] for q in E]); L = np.array([q[1] for q in E]); S = [BL]
        for k in toks: S += [k, BL]
        S = np.array(S); N = len(S); T = len(L); d = np.full(N, -1e9); d[0] = L[0, BL]; d[1] = L[0, S[1]]; B = np.zeros((T, N), np.int8); skip = np.zeros(N, bool); skip[3::2] = S[3::2] != S[1:-2:2]
        for i in range(1, T):
            c = np.stack([d, np.r_[-1e9, d[:-1]], np.where(skip, np.r_[-1e9, -1e9, d[:-2]], -1e9)]); B[i] = c.argmax(0); d = c.max(0)+L[i, S]
        n = N-1 if d[-1] > d[-2] else N-2; first = {}; last = {}
        for i in range(T-1, -1, -1):
            if n % 2: first[own[n//2]] = t[i]; last.setdefault(own[n//2], t[i])
            n -= int(B[i, n])
        return first, last
    print('Timing the words...', flush=True); f1, l1 = times(voc); f2, _ = times(mix); out = []; warn = 0
    for i, (w, n) in enumerate(W):
        s = f1[i]; d = abs(s-f2[i]); out.append(dict(i=i, text=show[i], sung=w, line=n, start=round(float(s), 2), end=round(float(l1[i]), 2))); flag = d > .3; warn += flag
        print(f'{i:3d}  {s:6.2f}s  line {n}  {show[i]}'+(f'   CHECK BY EAR: second estimate {f2[i]:.2f}s' if flag else ''))
    json.dump(dict(seconds=round(D, 3), words=out), open(path('words.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1); print(f'Wrote words.json with {len(W)} words. {warn} uncertain. To fix a time, edit "start" in words.json (seconds from the start of the clip).')
{'transcribe': transcribe, 'align': align}[cmd]()
