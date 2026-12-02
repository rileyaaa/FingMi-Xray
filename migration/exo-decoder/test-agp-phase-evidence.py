#!/usr/bin/env python3
"""Local hash-gate controls only; no AGP, Android or real AAR evidence."""
import contextlib
import copy
import io
import json
from pathlib import Path
import runpy
import tempfile

helper = runpy.run_path(str(Path(__file__).with_name('verify-agp-phases.py')))
outer = helper['OUTER']
selector = helper['SELECTOR_OUTER']
typedefs = helper['TYPEDEFS']
other = helper['EXO'] + 'ExoPlayerImplInternal.class'
raw = {n: helper['sha'](n.encode()) for n in typedefs | {outer, selector, other}}
packed = {outer: helper['sha'](b'packaged renderer'),
          selector: helper['sha'](b'packaged selector'), other: raw[other]}


def manifest(before, after, recipe):
    return dict(javacTask=':lib-exoplayer:compileReleaseJavaWithJavac',
        packTask=':lib-exoplayer:syncReleaseLibJars',
        recipeTask=':lib-exoplayer:extractReleaseAnnotations',
        packInputDirectory='libraries/exoplayer/buildout/intermediates/javac/release/compileReleaseJavaWithJavac/classes',
        agp='9.0.1', transformerClass='com.android.tools.lint.typedefs.TypedefRemover',
        javac=before, packInput=before, packInputAfter=before,
        transformed=after, packOutput=after, recipe=recipe)


recipe = ['D ' + n.removesuffix('.class') for n in sorted(typedefs)]
base = manifest(raw, packed, recipe)

with tempfile.TemporaryDirectory() as tmp:
    trace = Path(tmp).resolve() / 'phase.json'

    def check(data, before, after, expected):
        trace.write_text(json.dumps(data))
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                helper['validate'](trace, before, after)
            except RuntimeError:
                if expected:
                    raise
            else:
                if not expected:
                    raise AssertionError('invalid phase evidence accepted')

    check(base, raw, packed, True)
    check(manifest(raw, raw, []), raw, raw, False)
    selector_typedef = next(iter(helper['TYPEDEF_OWNERS'][selector]))
    wrong = {**packed, selector_typedef: raw[selector_typedef], selector: raw[selector]}
    check(manifest(raw, wrong, [line for line in recipe if selector_typedef.removesuffix('.class') not in line]),
          raw, wrong, False)
    wrong = {**packed, selector: raw[selector]}
    check(manifest(raw, wrong, recipe), raw, wrong, False)
    wrong = {**packed, outer: raw[outer]}
    check(manifest(raw, wrong, recipe), raw, wrong, False)
    for key in ('javac', 'packInput', 'packInputAfter', 'transformed', 'packOutput'):
        data = copy.deepcopy(base)
        data[key] = {**data[key], other: '0' * 64}
        check(data, raw, packed, False)
    check(manifest(raw, packed, recipe[1:]), raw, packed, False)
    for invalid in ({outer: packed[outer]}, {**packed, other: '1' * 64},
                    {**packed, 'unexpected.class': '2' * 64}):
        check(manifest(raw, invalid, recipe), raw, invalid, False)
    data = dict(base, agp='9.0.2')
    check(data, raw, packed, False)
    data = dict(base, recipeTask=':other:extractReleaseAnnotations')
    check(data, raw, packed, False)
    missing = {n: v for n, v in raw.items() if n != sorted(typedefs)[0]}
    check(manifest(missing, packed, recipe), missing, packed, False)

print('PASS_EXO_DECODER_PHASE_HASH_CONTROLS 1 positive 16 negative; SYNTHETIC_HASH_GATE_ONLY_NOT_AGP')
