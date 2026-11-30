#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Adopt the fixed TV MPV subtitle appearance methods without changing track selection."""
import json
import os
from pathlib import Path
import runpy
import sys

DIR = 'migration/mpv-subtitle-layout/'
FILES = {
    'rows.json': '56dfe31c09bdb368156ca88f54ef3658d07992b6',
    'LayoutContract.java': 'd46201e12f75ebc6f272c3e72c5de83a0f268a85',
    'local-contract.py': '3c3703a024c228cbd8f96b76828b6c862c309d75',
    'contract-classpath.py': '07e0f82c2b76ca464278ce795659327137449bd1',
}
DISC = '06c887a3635fa4decdec6827dd4315f59c6c7c81'
HOST = 'app/src/main/java/com/fongmi/android/tv/player/mpv/MpvUtil.java'
PREFIX = 'libraries/mpvplayer/src/main/java/'
P = 'androidx/media3/mpvplayer/'
OWNERS = {P+'MpvSubtitleOptions', P+'options/MpvSubtitleOptionDefaults'}
CHANGED = {P+'MpvSubtitleOptions.class', P+'MpvSubtitleOptions$Builder.class',
           P+'options/MpvSubtitleOptionDefaults.class'}

def require(ok, why):
    if not ok:
        raise RuntimeError('MPV subtitle layout: ' + why)

def utilities(src):
    import hashlib
    p = src / 'migration/adopt-mpv-disc-stream.py'
    require(p.is_file() and p.resolve() == p, 'proof helper path')
    raw = p.read_bytes()
    require(hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest() == DISC,
            'proof helper identity')
    return runpy.run_path(str(p))

def preflight(src):
    u = utilities(src)
    inputs = {name: u['fixed'](src / (DIR+name), sha) for name, sha in FILES.items()}
    rows = json.loads(inputs['rows.json'])
    require(len(rows) == 2 and {r['path'] for r in rows} ==
            {PREFIX+owner+'.java' for owner in OWNERS}, 'projection inventory')
    host = u['fixed'](src / HOST, '23a5812369a20c978b4cd7015af31c0cbb6a16f1')
    for call in (
        'builder.setVerticalOffset(SubtitleSetting.getPosition());',
        'builder.setBitmapSubtitleBrightness(SubtitleSetting.getBitmapBrightness());',
        'builder.setSecondarySubtitlePosition(100.0);',
        'builder.setSecondaryVerticalOffset(100.0 - SubtitleSetting.getSecondaryPosition());',
        'builder.setSecondaryAssStyleOverride(SubtitleSetting.isStyleForced());',
        'builder.setDefaultStyle(style.foregroundColor, style.backgroundColor, style.edgeType, style.edgeColor, style.edgeWidth, style.shadowOffset);',
        'player.setSubtitleOptions(buildSubtitleOptions(SubtitleSetting.getFont()));',
        '.addAndroidSubtitleOptions(App.get(), buildSubtitleOptions(font))',
    ):
        require(host.count(call.encode()) == 1, 'fixed TV consumer drift '+call)
    u['fixed'](src / 'LICENSE.md', 'f288702d2fa16d3cdf0035b15a9fcbc552cd88e7')
    print('PASS_MPV_SUBTITLE_LAYOUT_FIXED_HOST_PREFLIGHT', flush=True)
    return u, rows

def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    u, rows = preflight(src)
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()}, 'prior AAR drift')
    root = root.resolve(strict=True)
    u['fixed'](root/'LICENSE', 'd645695673349e3947e8e5ae42332d0ac3164cd7')
    controller = u['fixed'](root/PREFIX/(P+'media/MpvSubtitleController.java'),
                            '0123a8ebc628e0c3005216ea39e9d68803b55840')
    require(b'options.applySubtitle(host::setStringOptionOrProperty, host::setDoubleOptionOrProperty);' in controller
            and b'options.applySubtitle(perFileOptions::add, perFileOptions::add);' in controller,
            'actual runtime/per-file writer drift')
    player = (root/PREFIX/(P+'MpvPlayer.java')).read_text(encoding='utf-8')
    defaults = (root/PREFIX/(P+'options/MpvPlayerOptionDefaults.java')).read_text(encoding='utf-8')
    require('runOnPlayerLooper(() -> subtitleController.setOptions(config));' in player
            and 'return MpvSubtitleOptionDefaults.addSubtitleOptions(builder, context, options);' in defaults,
            'actual player option call drift')
    scratch = work / 'mpv-subtitle-layout-evidence'
    scratch.mkdir()
    originals, targets, replacements = [], [], []
    for row in rows:
        p = root / row['path']
        raw = u['fixed'](p, row['base'])
        saved = scratch / p.name
        saved.write_bytes(raw)
        originals.append(saved)
        targets.append(p)
        replacements.append(u['project'](raw, row))
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(key, None)
    clean['PATH'] = str(Path(env['JAVA_HOME'])/'bin')+os.pathsep+clean['PATH']
    step = producer['run_step']
    label = 'mpv-subtitle-layout-local'
    step(label, [sys.executable, src/(DIR+'local-contract.py'), *originals],
         scratch, clean, work/'logs', deadline, 240)
    log = (work/'logs'/(label+'.log')).read_text(encoding='utf-8').splitlines()
    for marker in ('PASS_MPV_SUBTITLE_LAYOUT_CONTRACT 80',
                   'PASS_FIXED_OLD_SOURCE_COMPILE_NEGATIVE', 'PASS_MPV_SUBTITLE_LAYOUT_MUTANTS 7'):
        require(log.count(marker) == 1, 'source contract marker '+marker)
    proof = u['class_proof'](src, scratch)
    contract_helper = src / (DIR + 'contract-classpath.py')
    u['fixed'](contract_helper, FILES['contract-classpath.py'])
    contract_inputs = runpy.run_path(str(contract_helper))
    contract_inputs['selftest'](proof)
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    name = 'lib-mpvplayer'
    aar = aars[name]
    before = ops['archive'](aar)
    proof['intermediate_family'](root, aar, before[1][0], OWNERS, name+'-layout-before')
    for p, data in zip(targets, replacements):
        p.write_bytes(data)
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    script, captures = proof['capture_script'](root, scratch, modules=(name,))
    step('mpv-subtitle-layout-real-aar', command+['--no-build-cache', '--init-script', script,
         ':'+name+':assembleRelease'], root, env, work/'logs', deadline, 600)
    candidate_sha = sha(aar)
    after = ops['archive'](aar)
    config = proof['load_capture'](captures, name, root, Path(env['ANDROID_HOME']))
    require(all(str(p) in config['sources'] for p in targets), 'actual Javac source membership')
    def family(jar):
        classes = proof['class_bytes'](jar)
        return {n: classes[n] for n in proof['family'](classes, OWNERS)}
    old, new = family(before[0]), family(after[0])
    for label, files, actual in (('layout-old', originals, old), ('layout-new', targets, new)):
        replay = proof['source_replay'](label, config, files, before[0], OWNERS, scratch,
                    env, step, work/'logs', deadline, root, name)
        require(actual == replay, 'independent exact class replay '+label)
    require(set(old) == set(new), 'class inventory drift')
    changed = {n for n in old if old[n] != new[n]}
    require(changed == CHANGED, 'unexpected class delta '+repr(changed))
    ops['delta'](before[1], after[1], set(), changed)
    proof['intermediate_family'](root, aar, after[1][0], OWNERS, name+'-layout-after')
    jar = scratch/'actual-classes.jar'
    jar.write_bytes(after[0])
    sdk = Path(env['ANDROID_HOME'])
    require(sha(aar) == candidate_sha and jar.read_bytes() == after[0],
            'actual layout AAR or extracted classes.jar drift before contract')
    cp, boot = contract_inputs['inputs'](proof, config, root, sdk, 'layout-contract-before')
    label = 'mpv-subtitle-layout-actual-aar-contract'
    step(label, [sys.executable, src/(DIR+'local-contract.py'), '--actual-aar',
         os.pathsep.join(map(str, [jar, *cp, *boot]))], scratch, clean, work/'logs', deadline, 120)
    require(proof['load_capture'](captures, name, root, sdk) == config and
            contract_inputs['inputs'](proof, config, root, sdk, 'layout-contract-after') == (cp, boot),
            'actual contract input evidence drift')
    require(sha(aar) == candidate_sha and jar.read_bytes() == after[0],
            'actual layout AAR or extracted classes.jar drift during contract')
    print('PASS_MPV_LAYOUT_CONTRACT_SAME_INPUTS_BEFORE_AFTER', len(cp), len(boot),
          candidate_sha, 'NO_COMPILER_FLAGS_CHANGED', flush=True)
    log = (work/'logs'/(label+'.log')).read_text(encoding='utf-8').splitlines()
    require(log.count('PASS_MPV_SUBTITLE_LAYOUT_CONTRACT 80') == 1
            and log.count('PASS_ACTUAL_AAR_CONFIG_WRITER_WITH_ANDROID_TEST_SHIMS') == 1,
            'actual AAR option writer contract')
    require(all(p.read_bytes() == data for p, data in zip(targets, replacements)), 'source drift')
    require(all(sha(p) == prior['shas'][n] for n, p in aars.items() if n != name), 'unrelated AAR drift')
    reviewed = dict(prior['shas'])
    require(sha(aar) == candidate_sha, 'final layout AAR drift')
    reviewed[name] = candidate_sha
    print('PASS_MPV_SUBTITLE_LAYOUT_REAL_AAR_EXACT_DELTA', flush=True)
    return {'shas': reviewed, 'added': set()}
