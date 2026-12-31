#!/usr/bin/env python3
from pathlib import Path
import runpy,tempfile,hashlib,copy
m=runpy.run_path(str(Path(__file__).with_name('restore-build-inputs.py')));sha=lambda x:hashlib.sha256(x).hexdigest();count=0
with tempfile.TemporaryDirectory() as temp:
 root=Path(temp);source=root/'parts';source.mkdir();out=root/'out';out.mkdir();data=[b'first source',b'second source'];name='fixture.zip';expected=(sum(map(len,data)),sha(b''.join(data)))
 row={'name':name,'size':expected[0],'sha256':expected[1],'parts':[{'file':name+'.part'+str(i+1).zfill(2),'size':len(x),'sha256':sha(x)} for i,x in enumerate(data)]}
 for p,b in zip(row['parts'],data):(source/p['file']).write_bytes(b)
 p=m['restore'](row,source,out,expected);assert p.read_bytes()==b''.join(data);p.unlink();count+=1
 sentinel=out/name;sentinel.write_bytes(b'preexisting owned file')
 try:m['restore'](row,source,out,expected)
 except FileExistsError:pass
 else:raise AssertionError('OVERWRITE_ACCEPTED')
 assert sentinel.read_bytes()==b'preexisting owned file';sentinel.unlink();count+=1
 changes=[lambda r:r['parts'].reverse(),lambda r:r['parts'][0].update(file='../outside'),lambda r:r['parts'][0].update(sha256='0'*64),lambda r:r.update(sha256='0'*64),lambda r:r['parts'][0].update(size=1),lambda r:r.update(name='/absolute.zip')]
 for change in changes:
  altered=copy.deepcopy(row);change(altered)
  try:m['restore'](altered,source,out,expected)
  except (AssertionError,KeyError):pass
  else:raise AssertionError('TAMPER_ACCEPTED')
  assert not list(out.iterdir());count+=1
 real=source/row['parts'][0]['file'];real.unlink();outside=root/'outside';outside.write_bytes(data[0]);real.symlink_to(outside)
 try:m['restore'](row,source,out,expected)
 except AssertionError:pass
 else:raise AssertionError('SYMLINK_ACCEPTED')
 assert not list(out.iterdir());count+=1
print('TV598_DURABLE_INPUTS',count,'actual reassembly/tamper cases; not Android acceptance')
