#!/usr/bin/env python3
"""Assemble an exact candidate handoff, never a Release or another compiled APK."""
from pathlib import Path
import argparse,gzip,hashlib,json,re,runpy,shutil,subprocess as sp,tarfile
R=Path(__file__).resolve().parents[2]

def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def main():
 p=argparse.ArgumentParser();p.add_argument('pair',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
 assert not a.output.exists(),'DELIVERY_OUTPUT_EXISTS'
 ledger=json.loads((R/'tv/current-candidate-regression.json').read_text())
 assert ledger['lanes'] and all(m['state']=='PASS_EXACT_RECEIPT_VERIFIED' for m in ledger['lanes'].values()),'ORDINARY_ACCEPTANCE_STILL_PENDING'
 assert ledger.get('handoff_ready') is True,'EXPLICIT_FINAL_HANDOFF_REVIEW_STILL_PENDING'
 runpy.run_path(str(R/'scripts/tv598/test-recorded-evidence.py'))['main']()
 runpy.run_path(str(R/'scripts/tv598/test-current-native-receipts.py'))['main']()
 manifest=json.loads((a.pair/'APK_MANIFEST.json').read_text());assert manifest==ledger['apk_manifest'],'DELIVERY_APK_IDENTITY'
 source=ledger['product_source'];assert source==manifest['source_commit'] and re.fullmatch('[a-f0-9]{40}',source)
 docs=sp.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip();assert re.fullmatch('[a-f0-9]{40}',docs)
 assert not sp.check_output(['git','diff','--name-only','HEAD','--','docs','tv/current-candidate-regression.json','tv/evidence','scripts/tv598/stage-hisense-delivery.py'],cwd=R,text=True).strip(),'DELIVERY_UNCOMMITTED_DOCUMENTATION'
 a.output.mkdir(parents=True)
 for item in manifest['apks']:
  src=a.pair/item['file'];assert src.stat().st_size==item['size'] and digest(src)==item['sha256'],'DELIVERY_APK_BYTES'
  shutil.copyfile(src,a.output/item['file'])
 shutil.copyfile(a.pair/'APK_MANIFEST.json',a.output/'APK_MANIFEST.json')
 docdir=a.output/'docs';docdir.mkdir()
 selected=['HISENSE_TV_CHECKLIST.md','TV598_HANDOFF.md','FEATURE_PARITY.md','TESTING.md','TV598-BUILD-INPUTS.md','TV598_TRANSLATION_INVESTIGATION.md','DEPENDENCY_VERSIONS.md']
 # Keep every Markdown link usable outside the checkout without copying private data.
 for name in selected:
  text=(R/'docs'/name).read_text()
  def link(m):
   target=m[1]
   if re.match(r'(?i)https?://|mailto:|#',target):return ']('+target+')'
   normalized=(Path('docs')/target).as_posix()
   from posixpath import normpath
   normalized=normpath(normalized);assert not normalized.startswith('../')
   return '](https://github.com/rileyaaa/FingMi-Xray/blob/'+docs+'/'+normalized+')'
  text=re.sub(r'\]\(([^)]+)\)',link,text)
  (docdir/name).write_text(text)
 (a.output/'验收状态.json').write_text(json.dumps({'product_source':source,'documentation_commit':docs,'ordinary_lane_count':len(ledger['lanes']),'ordinary_lanes':ledger['lanes'],'additional_blocked_checks':ledger.get('additional_blocked_checks',{}),'additional_checks':ledger.get('additional_checks',{}),'remaining_physical_or_external':ledger['remaining_physical_or_external'],'state':'USER_HISENSE_TEST_CANDIDATE_WITH_DISCLOSED_LIMITS_NOT_RELEASE','diagnostic_apks_included':False},ensure_ascii=False,indent=2)+'\n')
 sourcefile=a.output/('FingMi-Xray-'+source[:7]+'-source.tar.gz')
 # Exact complete source tree includes the durable dependency/source/notice parts.
 # Documentation above is newer; that must never be mistaken for a new product build.
 with sourcefile.open('wb') as raw:
  with gzip.GzipFile(filename='',fileobj=raw,mode='wb',mtime=0) as out:
   process=sp.Popen(['git','archive','--format=tar',source],cwd=R,stdout=sp.PIPE)
   try:shutil.copyfileobj(process.stdout,out,1024*1024)
   finally:process.stdout.close()
   assert process.wait()==0,'DELIVERY_SOURCE_ARCHIVE'
 with tarfile.open(sourcefile,'r:gz') as tar:
  members=tar.getmembers();names=[m.name for m in members];assert len(names)==len(set(names))
  assert 'resources/tv598/BUILD_INPUTS.json' in names and 'LICENSE.md' in names
  for m in members:
   name=m.name.lower();assert not Path(m.name).is_absolute() and '..' not in Path(m.name).parts and (m.isfile() or m.isdir())
   assert not name.endswith(('.jks','.keystore','.avd','.vdi','.qcow2')) and not name.startswith('.git/')
   assert Path(name).name not in ('system.img','userdata.img','userdata-qemu.img','vendor.img'),'DELIVERY_FORBIDDEN_IMAGE_OR_KEY'
 shutil.copyfile(R/'LICENSE.md',a.output/'LICENSE.md')
 readme=f'''FongMi-Xray 598 Test：海信候选测试包\n\n产品源码：{source}\n验收文档：{docs}\n\n先看 docs/TV598_HANDOFF.md，再照 docs/HISENSE_TV_CHECKLIST.md 点。\n本包不是正式Release，只承诺随包清单内已经核实的结果，不保证所有来源和外设。\n同一对安装包的{len(ledger['lanes'])}条普通验收已核对；光碟、分享格式和代理在不同环境的实际结果请看TESTING.md。\n海信实际测试由你自己完成，不是主力交付未完成的卡点；云端通过也不冒充这台电视通过。\n两个APK只安装一个。不确定先试arm64-v8a，不兼容再试armeabi-v7a。\n只安装显示名 FongMi-Xray 598 Test 的测试版；保留旧正式版及其数据。\n与以前不同签名的598 Test冲突时，仅处理旧测试版，卸载会清除那个测试版的数据。\n不要把节点密码、二维码或私人来源地址上传公开反馈。\n\nsource.tar.gz保留对应产品源码，以及resources/tv598下的组件源码、补丁、构建配方和授权材料分片。\n重建请克隆GitHub仓库并切到上述产品提交，不能把较新的文档提交误当作重新编译了此APK。\nSHA256SUMS.txt可供技术核对；普通使用不需要敲命令。\n没有包含系统映像、转译库独立下载、签名私钥或x86诊断安装包。\n'''
 (a.output/'先读我.txt').write_text(readme)
 files=sorted(p for p in a.output.rglob('*') if p.is_file());assert all(not p.is_symlink() for p in files)
 sums=''.join(digest(p)+'  '+p.relative_to(a.output).as_posix()+'\n' for p in files)
 (a.output/'SHA256SUMS.txt').write_text(sums)
 print('TV598_CANDIDATE_HANDOFF_PREPARED',source,docs,len(files),'not Release or physical-TV pass')

if __name__=='__main__':main()
