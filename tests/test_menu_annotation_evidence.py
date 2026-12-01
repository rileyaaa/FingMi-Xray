#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Local diagnostics contract; no actual AGP AARs and no acceptance substitution."""
from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
import runpy
import sys
from zipfile import ZipFile

helper = (Path(sys.argv[1]) if len(sys.argv) == 2 else
          Path(__file__).resolve().parents[1] / 'migration/mpv-disc-menu-state/annotations.py')
A = runpy.run_path(str(helper))
names = tuple('EVENT_' + n for n in ('FIRST', 'SECOND'))
old_value = '{' + ', '.join(A['PREFIX'] + n for n in names) + '}'
new_value = old_value[:-1] + ', ' + A['PREFIX'] + A['FIELD'] + '}'


def archive(xml, other=b'<root/>'):
    b = BytesIO()
    with ZipFile(b, 'w') as z:
        z.writestr(A['XML'], xml)
        z.writestr('androidx/media3/common/text/annotations.xml', other)
    return b.getvalue()


def xml(items, annotation='androidx.annotation.IntDef'):
    return ('<root>' + ''.join('<item name="' + item + '"><annotation name="' + annotation +
                              '"><val name="value" val="' + old_value + '" /></annotation></item>'
                              for item in items) + '</root>').encode('ascii')


def capture(old, new):
    stream = StringIO()
    with redirect_stdout(stream):
        A['report_nested'](old, new, names)
    prefix = 'DISC_MENU_ANNOTATION_NESTED_EVIDENCE '
    line = stream.getvalue().strip()
    assert line.startswith(prefix)
    return json.loads(line[len(prefix):])


def reject(old, new):
    try:
        A['verify_nested'](old, new, names)
    except RuntimeError:
        return
    raise AssertionError('strict gate accepted an unexpected change')


CONSUMERS = (
    'androidx.media3.common.Player.Event',
    'androidx.media3.common.Player.Events boolean contains(int) 0',
    'androidx.media3.common.Player.Events boolean containsAny(int...) 0',
    'androidx.media3.common.Player.Events int get(int)',
)

original = xml(sorted(CONSUMERS))
expanded = original.replace(old_value.encode(), new_value.encode())
old, new = archive(original), archive(expanded)
row = capture(old, new)
assert row['diagnostic_only'] and row['lexical_projection_equal']
assert row['before_anchor_count'] == row['after_anchor_count'] == 4
assert len(row['before_consumers']) == len(row['after_consumers']) == 4
assert [v['name'] for v in row['changed_members']] == [A['XML']]
assert A['verify_nested'](old, new, names) == sorted(CONSUMERS)
print('PASS four exact consumers')

# Synthetic unexpected AGP spelling, not claimed as an observed runner identity.
unknown = A['PREFIX'] + 'Events boolean other(int) 0'
unknown_xml = xml([unknown, *sorted(CONSUMERS)[1:]])
old, new = archive(unknown_xml), archive(unknown_xml.replace(old_value.encode(), new_value.encode()))
row = capture(old, new)
assert any(x['item'] == unknown for x in row['before_consumers'])
assert row['lexical_projection_equal']
reject(old, new)
print('PASS unexpected-consumer visible but rejected')

wrong = xml(sorted(CONSUMERS), 'android.annotation.IntDef')
old, new = archive(wrong), archive(wrong.replace(old_value.encode(), new_value.encode()))
assert capture(old, new)['before_consumers'][0]['annotation'] == 'android.annotation.IntDef'
reject(old, new)
print('PASS unexpected-annotation visible but rejected')

old, new = archive(original), archive(expanded, b'<root>unrelated</root>')
assert len(capture(old, new)['changed_members']) == 2
reject(old, new)
print('PASS unrelated-member visible but rejected')

old, new = archive(original), archive(expanded + b' ')
assert not capture(old, new)['lexical_projection_equal']
reject(old, new)
print('PASS lexical-drift visible but rejected')

old, new = archive(original), archive(original)
row = capture(old, new)
assert row['after_anchor_count'] == 0 and not row['lexical_projection_equal']
reject(old, new)
print('PASS stale-candidate visible but rejected')

old = archive(b'<!DOCTYPE root>' + original)
try:
    capture(old, new)
except RuntimeError:
    pass
else:
    raise AssertionError('DTD evidence parsed')
reject(old, new)
print('PASS DTD rejected')
# The source-bound gate requires every observed identity, even when both ZIPs
# agree on an incomplete or differently named set of consumers.
for missing in CONSUMERS:
    subset = xml([n for n in CONSUMERS if n != missing])
    reject(archive(subset), archive(subset.replace(old_value.encode(), new_value.encode())))
    print('PASS missing exact consumer rejected', missing)
for label, mutant in (
    ('array alias', original.replace(b'containsAny(int...)', b'containsAny(int[])')),
    ('wrong value identity', original.replace(b'<val name="value"', b'<val name="other"', 1)),
    ('extra consumer', xml([*CONSUMERS, unknown])),
):
    assert mutant != original
    reject(archive(mutant), archive(mutant.replace(old_value.encode(), new_value.encode())))
    print('PASS', label, 'rejected')
print('PASS_MENU_ANNOTATION_EVIDENCE_FIXTURES 14 NO_ACTUAL_AGP_AAR')
