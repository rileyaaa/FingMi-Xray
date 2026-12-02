#!/usr/bin/env python3
"""Local caller hash-gate controls only; no AGP, Android or real AAR evidence."""
import contextlib
import io
import json
from pathlib import Path
import runpy
import tempfile

helper = runpy.run_path(str(Path(__file__).with_name('verify-agp-phases.py')))
outer = helper['OUTER']
selector = helper['SELECTOR_OUTER']
renderer = helper['RENDERER_WITNESS']
content = helper['CONTENT_TYPE_WITNESS']
typedefs = helper['TYPEDEFS']
renderer_typedefs = helper['TYPEDEF_OWNERS'][outer]
other = helper['EXO'] + 'ExoPlayerImplInternal.class'


def inventory(names, removed, changed):
    before = {n: helper['sha'](n.encode()) for n in names}
    after = {n: helper['sha'](('packaged ' + n).encode()) if n in changed else v
             for n, v in before.items() if n not in removed}
    return before, after


def manifest(before, after, recipe):
    return dict(javacTask=':lib-exoplayer:compileReleaseJavaWithJavac',
        packTask=':lib-exoplayer:syncReleaseLibJars',
        recipeTask=':lib-exoplayer:extractReleaseAnnotations',
        packInputDirectory='libraries/exoplayer/buildout/intermediates/javac/release/compileReleaseJavaWithJavac/classes',
        agp='9.0.1', transformerClass='com.android.tools.lint.typedefs.TypedefRemover',
        javac=before, packInput=before, packInputAfter=before,
        transformed=after, packOutput=after, recipe=recipe)


recipe = ['D ' + n.removesuffix('.class') for n in sorted(typedefs)]
counts = [0, 0]
with tempfile.TemporaryDirectory() as tmp:
    trace = Path(tmp).resolve() / 'phase.json'

    def check(policy, data, before, after, expected):
        trace.write_text(json.dumps(data))
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                helper[policy](trace, before, after)
            except RuntimeError:
                if expected:
                    raise
            else:
                if not expected:
                    raise AssertionError('invalid phase evidence accepted: ' + policy)
        counts[0 if expected else 1] += 1

    for policy, names, removed, changed, sibling in (
            ('validate_decoder', renderer | typedefs | {selector, other}, typedefs, {outer, selector}, other),
            ('validate_renderer_witness', renderer, renderer_typedefs, {outer}, next(iter(renderer - renderer_typedefs - {outer}))),
            ('validate_content_type_witness', renderer | content, renderer_typedefs, {outer}, next(iter(content)))):
        raw, packed = inventory(names, removed, changed)
        base = manifest(raw, packed, recipe)
        check(policy, base, raw, packed, True)
        check(policy, manifest(raw, raw, []), raw, raw, False)
        for key in ('javac', 'packInput', 'packInputAfter', 'transformed', 'packOutput'):
            data = dict(base, **{key: {**base[key], sibling: '0' * 64}})
            check(policy, data, raw, packed, False)
        missing = next(iter(removed)).removesuffix('.class')
        check(policy, manifest(raw, packed, [r for r in recipe if r != 'D ' + missing]), raw, packed, False)
        for invalid in ({**packed, sibling: '1' * 64}, {**packed, 'unexpected.class': '2' * 64},
                        {**packed, outer: raw[outer]}, {**packed, next(iter(removed)): raw[next(iter(removed))]}):
            check(policy, manifest(raw, invalid, recipe), raw, invalid, False)
        check(policy, dict(base, agp='9.0.2'), raw, packed, False)
        check(policy, dict(base, recipeTask=':other:extractReleaseAnnotations'), raw, packed, False)
        missing_raw = {n: v for n, v in raw.items() if n != next(iter(removed))}
        check(policy, manifest(missing_raw, packed, recipe), missing_raw, packed, False)
        if policy == 'validate_decoder':
            wrong = {**packed, selector: raw[selector]}
            check(policy, manifest(raw, wrong, recipe), raw, wrong, False)
            check('validate_renderer_witness', base, raw, packed, False)
        else:
            check('validate_decoder', base, raw, packed, False)
            # Not an unrestricted renderer-plus-arbitrary-siblings policy.
            extra_raw, extra_packed = {**raw, other: '3' * 64}, {**packed, other: '3' * 64}
            check(policy, manifest(extra_raw, extra_packed, recipe), extra_raw, extra_packed, False)

print('PASS_EXO_DECODER_PHASE_CALLER_CONTROLS', *counts, 'SYNTHETIC_HASH_GATE_ONLY_NOT_AGP')
