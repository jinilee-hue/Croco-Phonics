"""Build js/words.js — the croc's LEVELS: Level N = FPR K Lesson N, Lessons 1–10 in book order (user: "레벨1이 끝나면
레벨2로 넘어가게 … lesson2에 배워야하는 음가와 단어로 넘어가야해 계속 레벨업하면 교재기반으로 계속 레벨 올라가게").

Since 2026-12-08 (user: "파닉스 lesson별 게임들은 lesson10까지는 이어서 할수 있게 업데이트해. 그리고 이미지 및 음가는
콘스텔라에서 필요한거 다운받아") Lessons 2–10 come from the Constella lesson packs (Phonics/공통자료/<tb_id>-lesson-pack/)
through the shared word table phonics-kit/tools/lessons.py — `lessons.lesson(n).targets`: the words with the lesson's
sound that have the pack's picture AND its official recording (consonant: starts with the letter; short vowel: starts
with it or a closed one-syllable word with it). Every target is a level word (L6 n has the fewest: 6; a level with fewer
than 10 words deals them again — game.js startRound). Before, they were the book's words (b2_book_FPRK.json) with
Phonics Island's cards and voices.
  - the card = the pack's picture, fitted exactly like the cards already were (tools/rep_cards.py cut_white + fit_card:
    512×539, cut to its outline, one common visual size); the same word in two packs is the same picture (checked);
  - the word clip and the letter sound = the pack's recordings (tools/build_voice.py reads them through lessons.py);
  - `hl` / `hn` = the bold letter on the cards: the initial (Tub), the short vowel (C-a-t) or the initial vowel (Ant).
Level 1 = the lesson pack FP.K.U1L1's 18 m-words, unchanged (user 2026-11-22: "둘 다 18개로"): kept here as they were
(cards and clips already in the game).
Only words, Korean glosses and the pack id are written — never textbook sentences.

Run: uv run --with pillow --with numpy --with scipy python tools/build_words.py
     then tools/build_phonemes.py, tools/build_voice.py, tools/card_boxes.py
"""
import json
import pathlib
import re
import sys

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path.home() / 'Documents/Jini/2026/Phonics/phonics-kit/tools'))
import lessons  # noqa: E402
from rep_cards import cut_white, fit_card  # noqa: E402

CARDS = ROOT / 'assets' / 'cards'
MIN_WORDS = 4                       # a lesson needs this many playable words to be a level (all ten have ≥ 6)

# Level 1 as the game has played it since 2026-11-22 (the pack FP.K.U1L1's 18 m-words; glosses / pages from the book)
L1 = {'level': 1, 'lesson': 1, 'unit': 1, 'title': 'Mm', 'letter': 'm', 'kind': 'letter', 'sound': 'm', 'pages': [9, 20]}
L1_WORDS = [('mail', '우편', []), ('man', '남자', [14]), ('map', '지도', [17]), ('mask', '가면', []), ('mat', '매트', []),
            ('match', '성냥·어울리다', []), ('meat', '고기', [16]), ('mice', '쥐', []), ('milk', '우유', [14]),
            ('mirror', '거울', [16]), ('mitt', '야구 글러브', [14]), ('monkey', '원숭이', [17]), ('moon', '달', [14]),
            ('mop', '대걸레', [12, 14]), ('mouse', '쥐', [17]), ('mouth', '입', []), ('mug', '머그잔', [14]), ('mushroom', '버섯', [16])]
levels = [{**L1, 'words': [{'w': w, 'ko': ko, 'pages': pg, 'hl': 0, 'hn': 1, 'card': f'assets/cards/{w}.webp'} for w, ko, pg in L1_WORDS]}]
for e in levels[0]['words']:
    assert (CARDS / f"{e['w']}.webp").stat().st_size > 0, f"level 1 card missing: {e['w']}"


def bold(w, sound, kind):
    """where the lesson's letter is in the word (the cards print it bold): the initial, or the short vowel"""
    if kind == 'consonant':
        return 0
    i = w.find(sound)
    assert i >= 0, (w, sound)
    return i


made = {}
for n in lessons.ALL[1:]:
    L = lessons.lesson(n)
    words = []
    for e in L['targets']:
        w = e['w'].lower()
        assert re.fullmatch(r'[a-z]+', w), w
        if w not in made:                             # one card per word (cat in Lessons 2 and 8 is the same picture)
            im, _ = cut_white(Image.open(e['image']))
            CARDS.mkdir(parents=True, exist_ok=True)
            fit_card(im).save(CARDS / f'{w}.webp', 'WEBP', quality=90, method=6)
            made[w] = e['image']
        words.append({'w': w, 'ko': e.get('ko') or '', 'hl': bold(w, L['sound'], L['kind']), 'hn': 1, 'card': f'assets/cards/{w}.webp'})
    assert len(words) >= MIN_WORDS, f"Lesson {n}: {len(words)} words (a level needs {MIN_WORDS})"
    assert L['phoneme'], f"Lesson {n}: the pack has no letter sound"
    levels.append({'level': n, 'lesson': n, 'unit': int(re.search(r'U(\d+)', L['tb_id']).group(1)), 'title': L['label'],
                   'letter': L['sound'], 'kind': 'short' if L['kind'] == 'vowel' else 'letter', 'sound': L['sound'],
                   'pack': L['tb_id'], 'words': words})

used = {w['w'] for lv in levels for w in lv['words']}
for f in CARDS.glob('*.webp'):                              # cards no level uses (left by the book-based levels)
    if f.stem not in used:
        f.unlink()
out = {
    'book': 'FPR K (From Phonics to Reading K)',
    'source': 'Level 1: lesson pack FP.K.U1L1 (18 m-words) · Levels 2-10: Constella lesson packs (phonics-kit lessons.py)',
    'levels': levels,
    'notYet': [{'lesson': 11, 'title': '', 'why': 'Lessons 11+ have no lesson pack in the game yet (phonics-kit lessons.py stops at 10)'}],
    'needVoice': [],
    'words': levels[0]['words'],          # Level 1 (kept for older tools)
}
js = ROOT / 'js' / 'words.js'
js.write_text('/* generated by tools/build_words.py — do not edit */\nwindow.CROCO_WORDS = ' + json.dumps(out, ensure_ascii=False, indent=1) + ';\n',
              encoding='utf-8')
for lv in levels:
    print(f"Level {lv['level']:2d} = Lesson {lv['lesson']:2d} (Unit {lv['unit']}) {lv['title']:8s} {len(lv['words']):2d} words: "
          + ' '.join(w['w'] for w in lv['words']))
print(len(levels), 'levels ·', len(list(CARDS.glob('*.webp'))), 'cards →', js.relative_to(ROOT))
