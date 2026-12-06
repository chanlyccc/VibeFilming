"""Build the offline VF interview showcase from the verified case and experiment."""
from pathlib import Path
import shutil
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile

from imageio_ffmpeg import get_ffmpeg_exe


ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / 'frontends/music_studio'
OUT = ROOT / 'outputs/interview_showcase'
MEDIA = OUT / 'showcase-media'
CASE = ROOT / 'outputs/music_agent/ec0012026117'
REVIEW = ROOT / 'outputs/music_review_feasibility'

FILES = {
    'film.mp4': CASE / 'final_b4798dec2579.mp4',
    'film-evidence.json': CASE / 'evidence.json',
    'film-plan.json': CASE / 'final_b4798dec2579.plan.json',
    'film-validation.json': CASE / 'final_b4798dec2579.validation.json',
    'before.mp4': REVIEW / 'before_shifted.mp4',
    'after.mp4': REVIEW / 'after_repaired.mp4',
    'review-summary.json': REVIEW / 'summary.json',
}


def build():
    MEDIA.mkdir(parents=True, exist_ok=True)
    sources = {'index.html': 'case.html', 'showcase.css': 'showcase.css', 'showcase.js': 'showcase.js'}
    for name, source in sources.items():
        shutil.copy2(WEB / source, OUT / name)

    for name, source in FILES.items():
        shutil.copy2(source, MEDIA / name)

    thumbs = {'film': '21.7', 'before': '1.69', 'after': '1.69'}
    for name, time in thumbs.items():
        subprocess.run([
            get_ffmpeg_exe(), '-hide_banner', '-loglevel', 'error', '-y',
            '-ss', time, '-i', str(MEDIA / f'{name}.mp4'), '-frames:v', '1',
            '-vf', 'scale=960:-2', '-q:v', '3', str(MEDIA / f'{name}.jpg'),
        ], check=True)

    archive = OUT.with_suffix('.zip')
    with ZipFile(archive, 'w', compression=ZIP_DEFLATED) as package:
        for path in [*(OUT / name for name in sources),
                     *(MEDIA / name for name in FILES),
                     *(MEDIA / f'{name}.jpg' for name in thumbs)]:
            package.write(path, path.relative_to(OUT))

    print(OUT / 'index.html')
    print(archive)


if __name__ == '__main__':
    build()
