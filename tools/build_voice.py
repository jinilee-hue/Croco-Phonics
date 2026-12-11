"""Voice clips for Croco Phonics → assets/voice/*.mp3 + js/voice.js (+ js/voice-data.js, the same clips as base64)

No device speechSynthesis (it differs per device). Where each clip comes from:
- WORDS + LETTER SOUNDS (2026-12-08): the lesson packs' official recordings — Level 1 from FP.K.U1L1 (its 18 m-words +
  /m/), Levels 2-10 from each lesson's Constella pack (phonics-kit lessons.py: words/<w>.mp3, phonemes/<letter>.mp3),
  trimmed and levelled here. Every level word and letter sound has one now; the fallbacks below are for a word without.
- WORDS (fallback): Magic Block's clip when it has one (w_*), else the tutor voice below (phonics-api engine). With
  `--engine qwen`: Phonics Island's word clip (speaker 'learn', the old 'aiden'), else a company-TTS take (W_INS, cached).
  words.js needVoice (words still waiting for a take; empty since the packs) are read the same way.
- LETTER SOUNDS (fallback): Magic Block's trimmed take of the official FPR K recording (s_*), else Phonics Island's copy
  of the FPR K file (public/fpr), trimmed and levelled here like Magic Block's.
- REUSED from Phonics-Jenga public/voice (Magic Block, the same tutor voice, already read back there): the shared lines
  (turns, say it, praise, wins … REUSE_T) and their Korean takes (k:*, REUSE_K), except Korean great1 (it says 블럭).
  audio.js plays 'k:x' for 't:x' in Korean.
- NEW / NEW_KO (this game's own lines) — default engine `phonics-api` (2026-11-20, the one tutor voice of the phonics
  games; phonics-kit tts_voice.tutor): English = Azure en-US-AvaMultilingualNeural shaped to the old 'aiden' (pitch ×1.109,
  speed ×1.035); Korean = ko-KR-SunHi:DragonHDLatestNeural +5 % via SSML (2026-12-02, the user's pick). Every take is read
  back with whisper (phonics-kit tutor_takes.py, small.en / small) and retaken with another wording of the same words until
  it is heard as written; one never heard right keeps its first take and is printed (check by ear). The bubble text stays;
  only what the voice reads may differ (KO_READ). The phonics-api key is read by phonics-kit papi.py — never printed.
  `--engine qwen` = the old company TTS 'aiden' (Qwen3, cheerful 7-year-old boy; company network / VPN, TTS_BASE_URL +
  LLM_API_KEY from ~/.zshrc via zsh -ic — never printed; W_INS / T_INS / TAKE_OF / TEXT_OF and the voice_qwen cache are
  for it). If that server can't be reached, the new lines are skipped and the game plays without them (it checks
  CROCO_VOICE.clips before playing).

Clip trims: lead-in, loudness and length are applied at playback from js/voice.js: {key: [file, start s, gain, dur s]}.
Run: /Users/jini/.local/bin/uv run --with numpy python tools/build_voice.py   (old voice: zsh -ic '… --engine qwen')
"""
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / 'assets' / 'voice'
JS = ROOT / 'js' / 'voice.js'
JENGA = pathlib.Path.home() / 'Documents/Jini/2026/Phonics/Phonics-Jenga'
CACHE = pathlib.Path.home() / '.cache' / 'croco-phonics' / 'voice_qwen'
SR = 24000
QWEN_URL, QWEN_KEY = os.environ.get('TTS_BASE_URL', '').rstrip('/'), os.environ.get('LLM_API_KEY', '')
QWEN_VOICE = 'aiden'
# 2026-11-20 (user: "Ava Multilingual · aiden 높이·빠르기 이걸로 통일"): default engine phonics-api — this game's own lines and
# every word without an official / pack / Magic Block clip in the one tutor voice (phonics-kit tts_voice.tutor + tutor_takes);
# Phonics Island's word clips were the old 'aiden' too, so they are read again. Korean lines: SunHi HD since 2026-12-02
# (tts_voice.tutor). `--engine qwen` = the old company TTS.
ENGINE = sys.argv[sys.argv.index('--engine') + 1] if '--engine' in sys.argv else 'phonics-api'
# (--engine qwen) words: Phonics Island's 'learn' instruction first (its word clips, most of the levels' words, were read with it)
W_INS = ['Speak like a cheerful 7-year-old boy, slowly and very clearly, for a child learning English sounds.',
         'Say this one English word once, like a cheerful 7-year-old boy, slowly and very clearly.',
         'Like a cheerful 7-year-old boy, read the word once, clearly, for a phonics lesson.']
# (--engine qwen) takes picked by the read-back check (Whisper medium + voiced segments; scratch pick_takes.py): key → instruction variant.
# The company TTS reads the same input the same way every time, so a different take needs a different instruction.
#   k:chomp 0 put a laugh ("하하") in the middle; t:tut7 0 sounded like "Jump"; k:tut6 0 ended "…단어요"; w:sip 0 "zip"/"dip"
TAKE_OF = {'k:chomp': 2, 'k:tut6': 2, 'w:sip': 1}
# (--engine qwen) a different input for the TTS where the word as written comes out wrong (key → text it reads; scratch pick_word.py):
#   pit → "cut" / "P-P-P…", paint → "pink", sip → a second sound after the word
TEXT_OF = {'w:pit': 'Pit.', 'w:paint': 'Paint', 'w:sip': 'Sip'}
# Korean lines the voice reads a little differently from the bubble (2026-12-02, the SunHi HD voice): '함정 단어야!' was heard
# '한정 단어야' (whisper small and medium); with '~' it is heard '함정'
KO_READ = {'tut6': '앗! 함정 단어야~'}
T_INS = ['Speak like a cheerful, energetic 7-year-old boy: bright and excited.',
         'Speak like a cheerful, energetic 7-year-old boy, bright and excited, clearly.',
         'Like a cheerful, energetic 7-year-old boy: bright, excited and clear.']

ISLAND = pathlib.Path.home() / 'Documents/Jini/2026/Phonics/Phonics_island/phonics-island-3d/public'
WJ = json.loads((ROOT / 'js' / 'words.js').read_text(encoding='utf-8').split('=', 1)[1].rstrip().rstrip(';'))
LEVELS = WJ['levels']
NEED_VOICE = WJ.get('needVoice', [])
WORDS = list(dict.fromkeys(w['w'] for lv in LEVELS for w in lv['words']))
SOUNDS = list(dict.fromkeys(lv['sound'] for lv in LEVELS))
REUSE_T = ['turn1', 'turn2', 'sayit', 'great1', 'great2', 'great3', 'uhoh', 'win1', 'win2', 'playagain',
           'nomic', 'louder', 'pressstart', 'again']   # again = "Try again! Listen." (a word the phonics-api didn't hear)
REUSE_K = [k for k in REUSE_T if k != 'great1']        # Magic Block's Korean takes ('great1' says "블럭을 얻었어")
NEW = {
    'hello': 'Hi, friends! Welcome to Croco Phonics!',
    'rule': 'Watch out for this word!',
    'chomp': 'Chomp! The croc got you!',
    'levelup': "Level up! Let's learn a new sound!",
    # the croc tutor's explanation (on the title as the page opens; game.js TUT has the same texts for its bubble, hidden
    # since 2026-12-02 and kept for screen readers)
    'tut1': "Hi, friends! I'm Croco!",
    'tut2': 'This is the trap word.',
    'tut3': "Don't press the tooth with this word!",
    'tut4': 'Take turns. Press a tooth.',
    'tut5': 'A card pops out. Now say the word.',
    'tut6': 'Uh-oh! The trap word!',
    'tut7': 'CHOMP! You lose two cards! Most cards wins!',   # 2026-11-22: the trap costs 2 cards, more cards wins
    'tut8': "Ready? Let's play!",
    # the say turn (phonics-kit rules F0 · F3, 2026-11-22; Phonics Match's texts, so the kit's cached takes are reused):
    # two wrong tries end it kindly; the JUMP button's guide on the first quiet turn of a round
    'goodtry': 'Good try!',
    'jump': 'Want to skip? Tap the jump button!',
    # steps 2-3 of a lesson (game.js STEPS): how many teeth hide the trap word — said at the round's start, never shown
    'trap2': 'Watch out! Two trap teeth!',
    'trap3': 'Watch out! Three trap teeth!',
}
# Korean lines (the bubble text = what the voice reads, but for KO_READ; game.js TUT.ko holds the same tut* texts)
NEW_KO = {
    'hello': '안녕, 친구들! 크로코 파닉스에 온 걸 환영해!',
    'rule': '이 단어를 조심해!',
    'chomp': '덥석! 악어한테 잡혔다!',
    'levelup': '레벨 업! 새로운 소리를 배워 보자!',
    'tut1': '안녕, 친구들! 나는 크로코야!',
    'tut2': '이건 함정 단어야.',
    'tut3': '이 단어가 숨어 있는 이빨은 누르면 안 돼!',
    'tut4': '번갈아 가며 이빨을 하나씩 눌러 봐.',
    'tut5': '카드가 톡 나오면 단어를 읽어 봐!',
    'tut6': '앗! 함정 단어야!',
    'tut7': '덥석! 물리면 카드 두 장을 잃어. 카드를 많이 모은 친구가 이기는 거야!',
    'tut8': '준비됐니? 그럼 시작해 볼까?',
    'goodtry': '괜찮아, 다음엔 잘할 수 있어!',   # (user 2026-12-02: a miss's consolation, not praise)
    'jump': '어려우면 점프 버튼을 눌러서 넘어가도 돼!',
    'trap2': '조심해! 함정 이빨이 두 개야!',
    'trap3': '조심해! 함정 이빨이 세 개야!',
}
assert set(NEW_KO) == set(NEW), f'Korean lines missing/extra: {set(NEW) ^ set(NEW_KO)}'

jv = json.loads((JENGA / 'src/data/voice.json').read_text(encoding='utf-8'))
OUT.mkdir(parents=True, exist_ok=True)
for f in OUT.glob('*.mp3'):
    f.unlink()
clips, lines, lines_ko = {}, {}, {}


def reuse(key):
    e = jv['clips'][key]
    shutil.copy2(JENGA / 'public' / 'voice' / e[0], OUT / e[0])
    clips[key] = e


island_keys = set(json.loads((ISLAND / 'voice' / 'manifest.json').read_text())['keys'])
fpr = json.loads((ISLAND / 'fpr' / 'manifest.json').read_text())['clips']


def island_key(text, speaker='learn'):
    """Phonics Island's clip name (src/core/voiceLines.ts voiceKey: FNV-1a of 'speaker|text', base 36)"""
    s, h = f'{speaker}|{text.strip()}', 0x811c9dc5
    for ch in s:
        h = ((h ^ ord(ch)) * 0x01000193) & 0xffffffff
    d, out = '0123456789abcdefghijklmnopqrstuvwxyz', ''
    while True:
        out, h = d[h % 36] + out, h // 36
        if not h:
            return out


island_words, island_sounds, tts_words = [], [], []
for k in REUSE_T:
    reuse(f't:{k}')
    lines[k] = jv['lines'][k]
for k in REUSE_K:
    reuse(f'k:{k}')
    lines_ko[k] = jv['lines_ko'][k]

# ── level words and letter sounds: the lesson pack's audio (phonics-kit rule 2026-11-19), else Magic Block's clips,
# else Phonics Island's (letter sounds; words only with --engine qwen — else the tutor voice), trimmed + levelled below ──
sys.path.insert(0, str(pathlib.Path.home() / 'Documents/Jini/2026/Phonics/phonics-kit/tools'))
import lessonpack  # noqa: E402
import lessons  # noqa: E402
PACK = lessonpack.load(lessonpack.pack_dir('FP.K.U1L1'))
# Level 1: the L1 pack's recordings, as before. Levels 2-10 (2026-12-08, user: "이미지 및 음가는 콘스텔라에서"): each
# lesson's own Constella pack (phonics-kit lessons.py) — its official word recordings and phonemes/<letter>.mp3 (the 음가)
SRC_W, SRC_S, L1_SRC = {}, {}, set()
for lv in LEVELS:
    if lv['lesson'] == 1:
        for x in lv['words']:
            e = PACK['words'].get(x['w']) or {}
            if e.get('audio_src') == 'pack':
                SRC_W.setdefault(x['w'], e['audio'])
        if PACK['sound'] and PACK['sound']['text'] == lv['sound']:
            SRC_S.setdefault(lv['sound'], PACK['sound']['audio'])
        L1_SRC = set(SRC_W) | set(SRC_S)               # Level 1's clips: the stream copies they were (mono() below: not)
        continue
    LP = lessons.lesson(lv['lesson'])
    by = {e['w'].lower(): e for e in LP['targets']}
    for x in lv['words']:
        if x['w'] in by:
            SRC_W.setdefault(x['w'], by[x['w']]['audio'])
    if LP['phoneme']:
        SRC_S.setdefault(lv['sound'], LP['phoneme'])
pack_words = [w for w in WORDS if w in SRC_W]
pack_sounds = [L for L in SOUNDS if L in SRC_S]
for w in WORDS:
    if w in pack_words:
        continue
    if f'w:{w}' in jv['clips']:
        reuse(f'w:{w}')
    elif island_key(w) in island_keys and ENGINE != 'phonics-api':
        island_words.append(w)
    else:
        tts_words.append(w)                                 # a company-TTS take (cached), below
for L in SOUNDS:
    if L in pack_sounds:
        continue
    if f's:{L}' in jv['clips']:
        reuse(f's:{L}')
    else:
        island_sounds.append(L)

# ── trim + level (every clip); the company TTS (--engine qwen) ─────────────────────────────────────────────
LEAD, TAIL = .10, .25
FR = int(SR * .01)


def decode(p):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(p), '-f', 'f32le', '-ac', '1', '-ar', str(SR), '-'],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def speech(x, floor_db=-50):
    n = len(x) // FR
    rms = np.sqrt((x[:n * FR].reshape(n, FR) ** 2).mean(1) + 1e-12)
    return rms, np.nonzero(rms > rms.max() * 10 ** (floor_db / 20))[0]


def trim(raw, dst, target_db=-17, floor_db=-50):
    _, act = speech(decode(raw), floor_db)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(raw), '-t', f'{(act[-1] + 1) * FR / SR + TAIL:.3f}',
                    '-c:a', 'copy', '-map_metadata', '-1', '-id3v2_version', '0', '-write_xing', '0', str(dst)], check=True)
    y = decode(dst)
    rms, act = speech(y, floor_db)
    voiced = rms[act[0]:act[-1] + 1]
    loud = np.sqrt((voiced[voiced > voiced.max() * .1] ** 2).mean())
    g = min(10 ** (target_db / 20) / loud, 10 ** (-1 / 20) / np.abs(y).max())
    start = max(0., act[0] * FR / SR - LEAD)
    return round(start, 3), round(float(g), 3), round(len(y) / SR - start, 3)


SERVER = {'down': False, 'fetched': 0}


def qwen(text, ins, dst, lang='en'):
    if SERVER['down']:
        return False
    body = json.dumps({'model': 'qwen-tts', 'input': text, 'voice': QWEN_VOICE, 'language': lang,
                       'response_format': 'wav', 'instructions': ins}).encode()
    for attempt in range(4):
        try:
            req = urllib.request.Request(QWEN_URL + '/audio/speech', data=body, method='POST',
                                         headers={'Authorization': 'Bearer ' + QWEN_KEY, 'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=25) as r:
                wav = r.read()
            with tempfile.NamedTemporaryFile(suffix='.wav') as f:
                f.write(wav); f.flush()
                subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', f.name, '-ac', '1', '-ar', str(SR), '-c:a', 'libmp3lame',
                                '-b:a', '64k', str(dst)], check=True)
            SERVER['fetched'] += 1
            return True
        except Exception as e:   # 503 = GPU busy: wait and retry; no answer at all = not on the company network
            busy = getattr(e, 'code', None) in (429, 502, 503, 504)
            if attempt == 3 or not busy:
                print(f'  TTS failed for "{text}": {type(e).__name__} {getattr(e, "code", "")}')
                if not busy:
                    SERVER['down'] = True
                return False
            time.sleep(4 + 3 * attempt)


def mono(src):
    """Levels 2-10: the packs' MP3s are 256 kbps stereo — mono 96 kbps first (phonics-kit sync_pack.py's encoding, ~⅓ the
    size; Level 1's clips stay the stream copies they were)"""
    tmp = pathlib.Path(tempfile.mkdtemp(prefix='croco_pack_')) / (pathlib.Path(src).stem + '.mp3')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(src), '-ac', '1', '-ar', '44100', '-c:a', 'libmp3lame', '-b:a', '96k',
                    '-map_metadata', '-1', str(tmp)], check=True)
    return tmp


def as_mp3(src):
    """trim() stream-copies: the pack's WAV takes (mirror, mitt, mushroom; streamed headers) go to an MP3 first"""
    if not str(src).lower().endswith('.wav'):
        return src
    tmp = pathlib.Path(tempfile.mkdtemp(prefix='croco_pack_')) / (pathlib.Path(src).stem + '.mp3')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(src), '-ac', '1', '-ar', str(SR), '-c:a', 'libmp3lame', '-b:a', '96k', str(tmp)], check=True)
    return tmp


for w in pack_words:                                     # the pack's MP3s and WAV takes, trimmed like the official files
    dst = OUT / f'w_{w}.mp3'
    clips[f'w:{w}'] = [dst.name, *trim(as_mp3(SRC_W[w]) if w in L1_SRC else mono(SRC_W[w]), dst, floor_db=-40)]
for L in pack_sounds:
    dst = OUT / f's_{L}.mp3'
    clips[f's:{L}'] = [dst.name, *trim(as_mp3(SRC_S[L]) if L in L1_SRC else mono(SRC_S[L]), dst, target_db=-18, floor_db=-40)]
print(f"lesson pack audio: {len(pack_words)} words ({', '.join(pack_words)}) + {pack_sounds}")
for w in island_words:
    dst = OUT / f'w_{w}.mp3'
    clips[f'w:{w}'] = [dst.name, *trim(ISLAND / 'voice' / f'{island_key(w)}.mp3', dst)]
for L in island_sounds:                                  # the FPR K files carry ~0.5 s of silence before the sound
    dst = OUT / f's_{L}.mp3'
    clips[f's:{L}'] = [dst.name, *trim(ISLAND / fpr[f'sound:{L}'], dst, target_db=-18, floor_db=-40)]
print(f'{len(WORDS)} words ({len(island_words)} from Phonics Island) · letter sounds {SOUNDS} ({len(island_sounds)} from the FPR K files)')

CACHE.mkdir(parents=True, exist_ok=True)
missing = []
take = int(os.environ.get('TAKE', '0'))
# words: the level words that only have a TTS take (the tutor voice, or the company TTS with --engine qwen), and the ones
# still waiting for one (needVoice)
def take_file(pre, k, text, lang, variants, base=0):
    """the cache file, instruction and input text of a clip's chosen take (TAKE_OF, TEXT_OF)"""
    ins = variants[(base + TAKE_OF.get(f'{pre}:{k}', 0)) % len(variants)]
    text = TEXT_OF.get(f'{pre}:{k}', text)
    return CACHE / f'{pre}_{k}_{hashlib.md5((QWEN_VOICE + ins + text + lang).encode()).hexdigest()[:8]}.mp3', ins, text


if ENGINE == 'phonics-api':
    import tts_voice  # noqa: E402
    import tutor_takes  # noqa: E402
    jobs = ([(f'w:{w}', w, 'en') for w in dict.fromkeys(tts_words + NEED_VOICE)]
            + [(f't:{k}', t, 'en') for k, t in NEW.items()] + [(f'k:{k}', KO_READ.get(k, t), 'ko') for k, t in NEW_KO.items()])
    got, never = tutor_takes.best(jobs)
    if never:
        print('never heard right (kept take 1 — check by ear):', never)
    for w in tts_words:
        dst = OUT / f'w_{w}.mp3'
        clips[f'w:{w}'] = [dst.name, *trim(got[f'w:{w}'], dst)]
    for pre, table, out in (('t', NEW, lines), ('k', NEW_KO, lines_ko)):
        for k, text in table.items():
            dst = OUT / f'{pre}_{k}.mp3'
            clips[f'{pre}:{k}'] = [dst.name, *trim(got[f'{pre}:{k}'], dst)]
            out[k] = text
for w in (dict.fromkeys(tts_words + NEED_VOICE) if ENGINE != 'phonics-api' else []):
    raw, ins, said = take_file('w', w, w, 'en', W_INS)
    if not raw.exists() and (not (QWEN_URL and QWEN_KEY) or not qwen(said, ins, raw, 'en')):
        missing.append(f'w:{w}')
        continue
    if w in tts_words:                                       # in a level: into the game
        dst = OUT / f'w_{w}.mp3'
        clips[f'w:{w}'] = [dst.name, *trim(raw, dst)]
if NEED_VOICE:
    print('new word takes (run tools/build_words.py, then this, again to put them in):', [w for w in NEED_VOICE if f'w:{w}' not in missing])
for pre, table, lang, out in ((('t', NEW, 'en', lines), ('k', NEW_KO, 'ko', lines_ko)) if ENGINE != 'phonics-api' else ()):
    for k, text in table.items():
        raw, ins, said = take_file(pre, k, text, lang, T_INS, take)
        if not raw.exists():
            if not (QWEN_URL and QWEN_KEY) or not qwen(said, ins, raw, lang):
                missing.append(f'{pre}:{k}')
                continue
        dst = OUT / f'{pre}_{k}.mp3'
        clips[f'{pre}:{k}'] = [dst.name, *trim(raw, dst)]
        out[k] = text

JS.write_text('/* generated by tools/build_voice.py — do not edit */\nwindow.CROCO_VOICE = '
              + json.dumps({**({'engine': 'phonics-api', 'voice': tts_voice.TUTOR_VOICE, 'shape': tts_voice.TUTOR_SHAPE} if ENGINE == 'phonics-api'
                               else {'engine': 'company-tts', 'voice': QWEN_VOICE}), 'clips': clips, 'lines': lines, 'lines_ko': lines_ko},
                           ensure_ascii=False, indent=0) + ';\n', encoding='utf-8')
# the same clips as base64 so the game also plays when index.html is opened straight from disk (file:// can't fetch)
import base64  # noqa: E402
data = {k: base64.b64encode((OUT / v[0]).read_bytes()).decode() for k, v in clips.items()}
(ROOT / 'js' / 'voice-data.js').write_text('/* generated by tools/build_voice.py — do not edit */\nwindow.CROCO_VOICE_DATA = '
                                           + json.dumps(data) + ';\n', encoding='utf-8')
size = sum((OUT / v[0]).stat().st_size for v in clips.values())
print(f'{len(clips)} clips · {size / 1024:.0f} KB → {JS} · company TTS reads this run: {SERVER["fetched"]}')
if missing:
    print('NOT generated (no company TTS):', missing)
