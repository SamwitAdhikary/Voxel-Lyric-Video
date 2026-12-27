#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Voxel lyric video toolkit. Run:  python vlv.py <command> -h
status -> setup -> doctor -> new -> transcribe -> (person corrects lyrics.txt) -> align -> (write scene.py) -> check -> preview -> render -> export"""
import argparse, hashlib, json, math, os, re, shutil, subprocess, sys, tarfile, time, urllib.request
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception: pass
HERE = os.path.dirname(os.path.abspath(__file__)); WIN = os.name == 'nt'
HOME = os.environ.get('VLV_HOME') or os.path.join(os.path.expanduser('~'), '.voxel-lyric-video')
VENV = os.path.join(HOME, 'venv'); MODELS = os.path.join(HOME, 'models')
PY = os.path.join(VENV, 'Scripts', 'python.exe') if WIN else os.path.join(VENV, 'bin', 'python')
PACK = ['bpy==5.3.1', 'numpy==2.5.5', 'pillow==13.0.0', 'uharfbuzz==0.57.0', 'imageio-ffmpeg==0.8.2']
SPEECH = ['sherpa-onnx==2.0.4', 'onnxruntime==1.32.0', 'soundfile==0.14.0']
REL = 'https://github.com/k2-fsa/sherpa-onnx/releases/download/'
OMNI = 'sherpa-onnx-omnilingual-asr-1600-languages-300M-ctc-int8-2025-11-12'
MODEL = [  # url, sha256, file, wanted members
    (REL+'asr-models/sherpa-onnx-whisper-turbo.tar.bz2', 'b11acbbcd660b44a8e0df33724feb5aaa709cf65668f2823d59f656312544f22', ['turbo-encoder.int8.onnx', 'turbo-decoder.int8.onnx', 'turbo-tokens.txt'], 'whisper'),
    (REL+f'asr-models/{OMNI}.tar.bz2', 'cdcd0559c7c73efed54209a926e321afc914d046c5fdbf3665f00dc78180e5ed', ['model.int8.onnx', 'tokens.txt'], 'align'),
    (REL+'source-separation-models/UVR_MDXNET_9482.onnx', '9d78f8566fa8198065214ab628be1de966a500c57786695aa4b13e2b27a7727d', None, 'separate.onnx')]
ENV = dict(os.environ, PYTHONUTF8='1')

def die(m): print('ERROR: '+m); sys.exit(1)
def sh(c, **k):
    r = subprocess.run(c, env=ENV, **k)
    if r.returncode: die('command failed: '+' '.join(map(str, c[:4])))
    return r

# ---------------------------------------------------------------- setup
def download(url, dst, sha):
    for attempt in range(4):
        have = os.path.getsize(dst) if os.path.exists(dst) else 0
        try:
            q = urllib.request.Request(url, headers={'User-Agent': 'voxel-lyric-video', **({'Range': f'bytes={have}-'} if have else {})})
            with urllib.request.urlopen(q, timeout=60) as r:
                add = have and r.status == 206; total = int(r.headers.get('Content-Length', 0))+(have if add else 0); done = have if add else 0; last = 0
                with open(dst, 'ab' if add else 'wb') as f:
                    while True:
                        b = r.read(1 << 20)
                        if not b: break
                        f.write(b); done += len(b)
                        if time.time()-last > 5: last = time.time(); print(f'  {done>>20} / {total>>20} MB', flush=True)
        except urllib.error.HTTPError as e:
            if e.code != 416: print('  retrying:', e); time.sleep(3); continue
        except Exception as e: print('  retrying:', e); time.sleep(3); continue
        h = hashlib.sha256()
        with open(dst, 'rb') as f:
            for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
        if h.hexdigest() == sha: return
        print('  file was damaged, downloading again'); os.remove(dst)
    die('could not download '+url+' (check the internet connection and run setup again)')

def status(a):
    """Look only: installs and changes nothing. Standard library only, so it works before setup."""
    import platform; print('System:', platform.system(), platform.release(), '| Python', platform.python_version(), '| CPU cores', os.cpu_count())
    d = HOME
    while not os.path.isdir(d): d = os.path.dirname(d)
    free = shutil.disk_usage(d).free >> 30; lib = False
    if os.path.exists(PY): lib = subprocess.run([PY, '-c', 'import importlib.util as u,sys;sys.exit(any(u.find_spec(m) is None for m in ("bpy","PIL","uharfbuzz","imageio_ffmpeg","sherpa_onnx","onnxruntime","soundfile")))'], env=ENV).returncode == 0
    need = 0 if lib else 450; print('Blender, Python 3.13, FFmpeg and libraries:', 'installed' if lib else 'MISSING, about 450 MB to download')
    for (_, _, want, name), mb, what in zip(MODEL, (538, 279, 28), ('Whisper (lyrics)', 'Word timing', 'Vocal separation')):
        p = os.path.join(MODELS, name); ok = os.path.isfile(p) if want is None else all(os.path.exists(os.path.join(p, w)) for w in want); need += 0 if ok else mb; print(f'{what} model:', 'installed' if ok else f'MISSING, {mb} MB to download')
    smi = shutil.which('nvidia-smi'); g = ''
    if smi:
        try: g = subprocess.run([smi, '--query-gpu=name,driver_version,memory.total', '--format=csv,noheader'], capture_output=True, text=True, timeout=20).stdout.strip()
        except Exception: pass
    print('NVIDIA graphics card, driver, memory:', g or 'not found (other cards are tested by doctor)'); print(f'Free space: {free} GB in {d}'+('' if free >= 6 or not need else '  NOT ENOUGH, about 6 GB is needed'))
    print('RESULT ready, nothing to install' if not need else f'RESULT setup needed: about {need/1000:.1f} GB to download into {HOME}')

def setup(a):
    os.makedirs(MODELS, exist_ok=True); free = shutil.disk_usage(HOME).free >> 30
    if free < 6: die(f'only {free} GB free on the drive that holds {HOME}; about 6 GB is needed')
    if not os.path.exists(PY):
        uv = shutil.which('uv')
        if not uv:
            print('Getting the uv installer...'); t = os.path.join(HOME, 'uv'); sh([sys.executable, '-m', 'pip', 'install', '-q', '--target', t, 'uv'])
            uv = next((os.path.join(d, n) for d, _, fs in os.walk(t) for n in fs if n in ('uv', 'uv.exe')), None) or die('uv was not installed')
        print('Creating a private Python 3.13...'); sh([uv, 'venv', '--seed', '--python', '3.13', VENV])
    print('Installing Blender and libraries (several hundred MB)...'); sh([PY, '-m', 'pip', 'install', '-q', '--disable-pip-version-check']+PACK+([] if a.no_speech else SPEECH))
    if not a.no_speech:
        for url, sha, want, name in MODEL:
            dst = os.path.join(MODELS, name)
            if os.path.exists(dst) and (want is None or all(os.path.exists(os.path.join(dst, w)) for w in want)): continue
            print('Downloading', url.rsplit('/', 1)[1]); tmp = os.path.join(MODELS, url.rsplit('/', 1)[1]+'.download'); download(url, tmp, sha)
            if want is None: os.replace(tmp, dst); continue
            print('  unpacking (takes a minute or two)...'); os.makedirs(dst, exist_ok=True)
            with tarfile.open(tmp) as t:
                for m in t:
                    b = os.path.basename(m.name)
                    if m.isfile() and b in want:
                        with t.extractfile(m) as i, open(os.path.join(dst, b+'.part'), 'wb') as o: shutil.copyfileobj(i, o)
                        os.replace(os.path.join(dst, b+'.part'), os.path.join(dst, b))
            os.remove(tmp)
    print('SETUP OK. Next: python vlv.py doctor')

# ---------------------------------------------------------------- helpers
def proj(p, *need):
    p = os.path.abspath(p)
    for n in need:
        if not os.path.exists(os.path.join(p, n)): die(f'{n} is missing in {p}')
    return p
def ffmpeg():
    import imageio_ffmpeg; return imageio_ffmpeg.get_ffmpeg_exe()
def secs(t):
    v = 0.0
    for q in str(t).split(':'): v = v*60+float(q)
    return v
def scene(p, job, quiet=True):
    """Run the project's scene.py with a job; returns (exit code, output lines)."""
    e = dict(ENV, VLV_JOB=json.dumps(job), PYTHONPATH=HERE); out = []
    r = subprocess.Popen([PY, '-u', os.path.join(p, 'scene.py')], cwd=p, env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
    for l in r.stdout:
        l = l.rstrip(); out.append(l)
        if not quiet and re.match(r'(WARNING|PROBLEM|CHECK|DEVICE)', l): print(l, flush=True)
    return r.wait(), out
def fail(out): die('scene.py failed:\n'+'\n'.join(l for l in out[-25:] if l.strip()))
def info(p):
    c, o = scene(p, dict(mode='info')); l = [x for x in o if x.startswith('INFO ')]
    if c or not l: fail(o)
    return json.loads(l[0][5:])
def frange(t, n):
    s = set()
    for q in t.split(','):
        a, _, b = q.partition('-'); s |= set(range(int(a), int(b or a)+1))
    return sorted(f for f in s if 1 <= f <= n)

# ---------------------------------------------------------------- commands
def new(a):
    p = os.path.abspath(a.folder); s, e = secs(a.start), secs(a.end)
    if not os.path.exists(a.audio): die('audio file not found: '+a.audio)
    if e-s < 5: die('the section must be at least 5 seconds')
    os.makedirs(p, exist_ok=True)
    sh([ffmpeg(), '-v', 'error', '-y', '-ss', str(s), '-t', str(e-s), '-i', a.audio, '-vn', '-ac', '2', '-ar', '44100', os.path.join(p, 'clip.wav')])
    import wave
    with wave.open(os.path.join(p, 'clip.wav')) as w: d = w.getnframes()/w.getframerate()
    if d < e-s-.5: print(f'WARNING the song ends early: the clip is only {d:.1f} s')
    json.dump(dict(start=s, seconds=round(d, 3)), open(os.path.join(p, 'project.json'), 'w'), indent=1); print(f'Created {p} with a {d:.1f} s clip. Next: python vlv.py transcribe "{p}" --language hi')
def speech(cmd):
    def f(a):
        p = proj(a.folder, 'clip.wav', *(['lyrics.txt'] if cmd == 'align' else [])); sh([PY, os.path.join(HERE, 'speech.py'), cmd, p, MODELS, getattr(a, 'language', 'hi')])
    return f
def check(a):
    p = proj(a.folder, 'scene.py', 'words.json'); c, o = scene(p, dict(mode='check'), quiet=False)
    if c or not any(l.startswith('CHECK') for l in o): fail(o)

def device(p, want):
    if want == 'cpu': return 'cpu'
    code = "import engine;print('DEV',engine.use_gpu())"
    r = subprocess.run([PY, '-c', code], env=dict(ENV, PYTHONPATH=HERE), capture_output=True, text=True, encoding='utf-8', errors='replace'); d = next((l[4:] for l in r.stdout.splitlines() if l.startswith('DEV ')), 'CPU')
    if d == 'CPU':
        if want == 'gpu': die('no usable GPU found. Update the graphics driver, or use --device cpu')
        return 'cpu'
    print('GPU:', d); return 'gpu'
def job(dev, quality, frames, out):
    j = dict(mode='render', device=dev, out=out, blur=quality != 'preview', threads=1)
    if quality == 'preview': j.update(percent=36, samples=8 if dev == 'gpu' else 4)
    elif quality == 'draft': j.update(percent=50, samples=16 if dev == 'gpu' else 4)
    elif quality == 'high': j.update(percent=100, samples=64 if dev == 'gpu' else 6, threshold=.05)
    else: j.update(percent=100, samples=24 if dev == 'gpu' else 3)
    return dict(j, frames=frames)
def run_jobs(p, j, workers, label):
    """Spread frames over worker processes, restart crashed ones, print progress."""
    todo = [f for f in j['frames'] if not os.path.exists(os.path.join(j['out'], f'f{f:05d}.png'))]; n = len(todo); t0 = time.time()
    if not todo: return
    if j['device'] == 'gpu': workers = 1
    else:
        c = os.cpu_count() or 4; workers = workers or max(1, min(8, c if c <= 4 else c//2)); j['threads'] = max(1, c//workers)
    workers = min(workers, n); print(f'{label}: {n} frames on {j["device"].upper()} with {workers} worker(s)', flush=True); os.makedirs(j['out'], exist_ok=True); procs = []
    def start(k, tries):
        log = open(os.path.join(j['out'], f'worker{k}.log'), 'a', encoding='utf-8'); e = dict(ENV, VLV_JOB=json.dumps(dict(j, frames=todo[k::workers])), PYTHONPATH=HERE)
        return [subprocess.Popen([PY, '-u', os.path.join(p, 'scene.py')], cwd=p, env=e, stdout=log, stderr=subprocess.STDOUT), k, tries, log]
    try:
        procs = [start(k, 0) for k in range(workers)]; last = 0
        while procs:
            time.sleep(1)
            for q in list(procs):
                c = q[0].poll()
                if c is None: continue
                procs.remove(q); q[3].close()
                if c:
                    if q[2] < 2: print(f'worker {q[1]} stopped (code {c}), restarting it'); procs.append(start(q[1], q[2]+1))
                    else:
                        for z in procs: z[0].kill()
                        tail = open(os.path.join(j['out'], f'worker{q[1]}.log'), encoding='utf-8', errors='replace').read().splitlines()[-20:]; die('rendering keeps failing:\n'+'\n'.join(tail))
            if time.time()-last > 20:
                last = time.time(); d = sum(os.path.exists(os.path.join(j['out'], f'f{f:05d}.png')) for f in todo)
                if d: print(f'{d}/{n} frames, about {(n-d)*(time.time()-t0)/d/60:.0f} min left', flush=True)
    except KeyboardInterrupt:
        for z in procs: z[0].kill()
        die('stopped. Run the same command again to continue from here')
    miss = [f for f in todo if not os.path.exists(os.path.join(j['out'], f'f{f:05d}.png'))]
    if miss: die(f'{len(miss)} frames are missing, e.g. {miss[:5]}. Run the same command again')
    print(f'{label} finished in {(time.time()-t0)/60:.1f} min')

def sheet(files, out, cols=6):
    from PIL import Image, ImageDraw
    T = []
    for f, path in files:
        im = Image.open(path).convert('RGB'); im = im.resize((240, round(240*im.height/im.width))); d = ImageDraw.Draw(im); d.rectangle((0, 0, 52, 15), fill='black'); d.text((4, 2), str(f), fill='white'); T.append(im)
    w, h = T[0].size; S = Image.new('RGB', (w*cols, h*math.ceil(len(T)/cols)))
    for i, t in enumerate(T): S.paste(t, (i%cols*w, i//cols*h))
    S.save(out)
def preview(a):
    p = proj(a.folder, 'scene.py', 'words.json'); n = info(p)['frames']; d = os.path.join(p, 'preview')
    if a.frames: fr = frange(a.frames, n)
    else:
        fps = info(p)['fps'] if a.every is None else 30; W = json.load(open(os.path.join(p, 'words.json'), encoding='utf-8'))['words']
        fr = {min(n, round(w['start']*fps)+8) for w in W} | set(range(1, n+1, a.every or 45)) | {n}; fr = sorted(fr)
    if os.path.isdir(d): shutil.rmtree(d)
    run_jobs(p, job(device(p, a.device), 'preview', fr, d), a.workers, 'Preview'); pg = 24
    for i in range(0, len(fr), pg):
        o = os.path.join(p, f'preview_{i//pg+1}.png'); sheet([(f, os.path.join(d, f'f{f:05d}.png')) for f in fr[i:i+pg]], o); print('LOOK AT', o)
def stamp(p, j):
    h = hashlib.sha256()
    for f in (os.path.join(p, 'scene.py'), os.path.join(p, 'words.json'), os.path.join(HERE, 'engine.py')): h.update(open(f, 'rb').read())
    return dict(code=h.hexdigest(), look=[j['percent'], j['samples'], j['device']])
def render(a):
    p = proj(a.folder, 'scene.py', 'words.json'); n = info(p)['frames']; d = os.path.join(p, 'frames'); j = job(device(p, a.device), a.quality, frange(a.frames, n) if a.frames else list(range(1, n+1)), d)
    os.makedirs(d, exist_ok=True); sf = os.path.join(d, 'render.json'); now = stamp(p, j); old = json.load(open(sf)) if os.path.exists(sf) else None; have = [f for f in os.listdir(d) if re.fullmatch(r'f\d{5}\.png', f)]
    if a.fresh:
        for f in have: os.remove(os.path.join(d, f))
    elif a.frames:
        if have and old and old['look'] != now['look']: die('the finished frames use another quality or device. Use the same --quality/--device, or --fresh')
        for f in j['frames']:
            q = os.path.join(d, f'f{f:05d}.png'); os.path.exists(q) and os.remove(q)
    elif have and old != now and not a.keep: die(f'{len(have)} finished frames were made with a different scene or quality. Use --fresh to redo everything, --frames A-B to redo only the part that changed, or --keep to continue anyway')
    json.dump(now, open(sf, 'w')); run_jobs(p, j, a.workers, 'Render')
def export(a):
    p = proj(a.folder, 'clip.wav', 'frames'); i = info(p); n, fps = i['frames'], i['fps']; miss = [f for f in range(1, n+1) if not os.path.exists(os.path.join(p, 'frames', f'f{f:05d}.png'))]
    if miss: die(f'{len(miss)} of {n} frames are not rendered yet, e.g. {miss[:5]}. Run render first')
    o = os.path.join(p, a.name); L = n/fps; ff = ffmpeg()
    sh([ff, '-v', 'error', '-y', '-framerate', str(fps), '-i', os.path.join(p, 'frames', 'f%05d.png'), '-i', os.path.join(p, 'clip.wav'), '-af', f'afade=t=in:d=0.08,apad,atrim=0:{L},afade=t=out:st={L-.4}:d=0.4', '-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-t', str(L), '-movflags', '+faststart', o])
    sh([ff, '-v', 'error', '-i', o, '-f', 'null', '-']); print(f'VIDEO READY {o} ({L:.1f} s, {os.path.getsize(o)>>20} MB)')
def doctor(a):
    import platform, tempfile; print('System:', platform.system(), platform.release(), '| CPU cores:', os.cpu_count()); dev = device(None, 'auto')
    if dev == 'cpu': print('GPU: none usable, rendering will use the processor')
    print('ffmpeg:', 'ok' if os.path.exists(ffmpeg()) else 'missing'); print('Speech models:', 'ok' if all(os.path.exists(os.path.join(MODELS, m[3])) for m in MODEL) else 'missing (run setup)')
    p = tempfile.mkdtemp(prefix='vlv_')
    for f in os.listdir(os.path.join(HERE, '..', 'examples', 'demo')): shutil.copy(os.path.join(HERE, '..', 'examples', 'demo', f), p)
    j = job(dev, 'standard', [60, 61, 62], os.path.join(p, 'frames')); c, o = scene(p, j)
    t = [float(l.split()[2]) for l in o if l.startswith('FRAME ')]
    if c or len(t) < 3: fail(o)
    w = 1 if dev == 'gpu' else max(1, min(8, os.cpu_count() if os.cpu_count() <= 4 else os.cpu_count()//2)); print(f'Test frame at 1080x1920: {t[-1]:.1f} s. A 60 s video would take very roughly {t[-1]*1800/w/60:.0f} min or more'); keep = os.path.join(HOME, 'test_frame.png'); shutil.copy(os.path.join(p, 'frames', 'f00060.png'), keep); shutil.rmtree(p, ignore_errors=True); print('DOCTOR OK. Look at', keep)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); sp = ap.add_subparsers(dest='cmd', required=True)
    def add(n, f, h, folder=True):
        q = sp.add_parser(n, help=h); q.set_defaults(fn=f); folder and q.add_argument('folder', help='project folder'); return q
    q = add('setup', setup, 'install everything (once)', False); q.add_argument('--no-speech', action='store_true', help='skip the lyric tools')
    add('status', status, 'show what is installed and what is missing; changes nothing', False); add('doctor', doctor, 'test this computer', False)
    q = add('new', new, 'start a project from an audio file'); q.add_argument('--audio', required=True); q.add_argument('--start', default='0'); q.add_argument('--end', required=True)
    q = add('transcribe', speech('transcribe'), 'write lyrics.txt'); q.add_argument('--language', default='hi')
    add('align', speech('align'), 'time each word of lyrics.txt -> words.json'); add('check', check, 'find hidden or cut-off words')
    for n, f, h in (('preview', preview, 'low-quality contact sheets'), ('render', render, 'full render (can be stopped and resumed)')):
        q = add(n, f, h); q.add_argument('--device', choices=['auto', 'gpu', 'cpu'], default='auto'); q.add_argument('--workers', type=int, help='CPU only'); q.add_argument('--frames', help='e.g. 1-90,300')
        if n == 'preview': q.add_argument('--every', type=int, help='one frame every N (words are always included)')
        else: q.add_argument('--quality', choices=['draft', 'standard', 'high'], default='standard'); q.add_argument('--fresh', action='store_true'); q.add_argument('--keep', action='store_true')
    q = add('export', export, 'join frames and song into an mp4'); q.add_argument('--name', default='video.mp4'); a = ap.parse_args()
    if a.cmd not in ('setup', 'status') and os.path.realpath(sys.prefix) != os.path.realpath(VENV):
        if not os.path.exists(PY): die('not installed yet. Run: python vlv.py setup')
        sys.exit(subprocess.run([PY, os.path.abspath(__file__)]+sys.argv[1:], env=ENV).returncode)
    a.fn(a)
if __name__ == '__main__': main()
