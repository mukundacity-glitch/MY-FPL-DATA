"""Pin the complete original hub tree. No checkout and no network required."""
import gzip, json, subprocess
from hashlib import sha256
from pathlib import Path
HERE=Path(__file__).resolve().parent
root=HERE.parents[1]
pin=json.loads(gzip.decompress((HERE/'inventory.json.gz').read_bytes()))['MY-FPL-DATA']
def git(*args):
    return subprocess.check_output(['git','-C',str(root),*args])
if git('rev-parse',pin['commit']+'^{tree}').decode().strip()!=pin['tree']:
    raise ValueError('Tree mismatch')
manifest={}
with subprocess.Popen(['git','-C',str(root),'cat-file','--batch'],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as batch:
    for line in git('ls-tree','-r','-z',pin['commit']).split(b'\0'):
        if not line:
            continue
        info,path=line.split(b'\t',1)
        mode,kind,oid=info.split()
        if kind!=b'blob':
            raise ValueError('Unexpected submodule')
        batch.stdin.write(oid+b'\n')
        batch.stdin.flush()
        actual,kind,size=batch.stdout.readline().split()
        if actual!=oid:
            raise ValueError('Object mismatch')
        digest=sha256(batch.stdout.read(int(size))).hexdigest()
        if batch.stdout.read(1)!=b'\n':
            raise ValueError('Truncated object')
        manifest[path.decode()]=digest
    batch.stdin.close()
out=HERE/'rollback.sha256'
data=''.join(f'{v}  {k}\n' for k,v in manifest.items())
if out.exists() and out.read_text()!=data:
    raise ValueError('Rollback checksum mismatch')
if not out.exists():
    out.write_text(data)
print('Verified',len(manifest),'archived files')
