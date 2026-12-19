"""Build reproducible, allowlisted artifacts and smoke-test the extracted Lambda package offline."""

import hashlib
import io
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

CLOUD = "index.py cloud.py public_codes.py bedrock.py evidence.py catalog_contract.py fixtures.py planner.py intent.py spoken.py speech_guard.py style_eval.py stylist.py ranking.py web/NOTICE web/shop.html web/shop.css web/shop.js web/dialogue.js web/frames.js web/fiction.js".split()
LOCAL = (
    CLOUD
    + "studio.py audio_eval.py preview.py fictional.py local_asr.py local_ranker.py web/pcm-worklet.js tests/test_r5.py tests/test_window.py tests/dialogue.test.mjs launch.py seal.py README.md companion.py web/playback.js tests/test_bridge.py tests/test_recovery.py tests/cart_matrix.py tests/audio_probe.mjs".split()
)
BAD = re.compile(
    rb"(?:AKIA|ASIA)[A-Z0-9]{16}|BEGIN [A-Z ]*PRIVATE KEY|(?i:aws_secret_access_key)\s*[:=]\s*\S|/Use[r]s/|@gmail\.com|glpat-[a-zA-Z0-9_-]{16,}"
)


def bundle(items):
    stream = io.BytesIO()
    with ZipFile(stream, "w") as z:
        for key, data in sorted(items.items()):
            assert (
                not Path(key).is_absolute()
                and ".." not in key
                and not key.startswith(".")
            )
            if not key.endswith(".zip"):
                data.decode("utf-8")
                assert not BAD.search(data), key
            info = ZipInfo(key, (2026, 12, 19, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            z.writestr(info, data, compress_type=ZIP_DEFLATED)
    raw = stream.getvalue()
    with ZipFile(io.BytesIO(raw)) as z:
        assert z.testzip() is None and sorted(z.namelist()) == sorted(items)
        for key, expected in items.items():
            assert z.read(key) == expected
    return raw


def source(keys):
    assert all(Path(k).is_file() and not Path(k).is_symlink() for k in keys)
    return {k: Path(k).read_bytes() for k in keys}


def extract(blob, path):
    with ZipFile(io.BytesIO(blob)) as z:
        z.extractall(path)


def check(cloud, local):
    with tempfile.TemporaryDirectory() as tmp:

        def run(c):
            subprocess.run(
                c,
                cwd=tmp,
                check=True,
                env=dict(PATH=os.environ["PATH"], PYTHONDONTWRITEBYTECODE="1"),
            )

        extract(cloud, tmp)
        run(
            [
                sys.executable,
                "-B",
                "-c",
                """
import index,cloud,sys,json
assert 'local_ranker' not in sys.modules and 'local_asr' not in sys.modules and 'boto3' not in sys.modules
host="fake.lambda-url.us-east-1.on.aws"
for route in list(cloud.FILES)+['/healthz']:
 e={'headers':{'host':host},'requestContext':{'domainName':host,'http':{'method':'GET'}},'rawPath':route}
 r=cloud.dispatch(e,None,10,3000)
 assert r['statusCode']==200 and r['body']
assert len(cloud.DB.products)==180 and len(cloud.replay())==8
assert cloud.dispatch(dict(e,rawPath='/speech'),None,10,3000)['statusCode']==404
from stylist import Conversation
c=Conversation(cloud.DB,False)
c.act('turn',dict(text=cloud.BRIEFS['Board']))
c.act('turn',dict(text='Wide, clear lenses, Pune by Friday under 1800'))
c.act('verify',{})
assert c.view()['quote']['shape']=='Rectangle'
print("Clean Lambda import, assets, 180 fictional frames, ranking and cart OK")
""",
            ]
        )
        extract(local, tmp)
        run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"])
        run(["node", "--test", "tests/dialogue.test.mjs"])
        run([sys.executable, "-B", "tests/cart_matrix.py"])
        for name in Path(tmp, "web").glob("*.js"):
            run(["node", "--check", str(name)])


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    root.mkdir(parents=True, exist_ok=False)
    aws = bundle(source(CLOUD))
    local = bundle(source(LOCAL))
    check(aws, local)
    sums = []
    for name, data in [("Lambda", aws), ("Source", local)]:
        file = f"ByFriday-R5.1.3-{name}.zip"
        (root / file).write_bytes(data)
        sums.append(hashlib.sha256(data).hexdigest() + "  " + file)
    (root / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    print(*sums, sep="\n")
