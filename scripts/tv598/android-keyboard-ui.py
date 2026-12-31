#!/usr/bin/env python3
"""Normal visible keyboard edits against the installed test app; no field injection.
Remote ASCII cursor insertion/deletion, 20-character cap, visible long-touch clear and Zhuyin switch.
This does not claim surrogate/grapheme/voice/IME or stale-callback acceptance.
"""
import re,time

def shape(nodes,package):
 def one(seq):
  seq=list(seq);return seq[0] if len(seq)==1 else None
 def box(n):
  a=list(map(int,re.findall(r'\d+',n.get('bounds',''))))
  return tuple(a) if len(a)==4 and 0<=a[0]<a[2]<=1280 and 0<=a[1]<a[3]<=720 else None
 def ident(n,name):return n.get('resource-id')==package+':id/'+name and box(n)
 edit=one(n for n in nodes if ident(n,'keyword'))
 keyboard=one(n for n in nodes if ident(n,'keyboard'))
 if edit is None or keyboard is None:return None
 children=list(keyboard.iter('node'))
 enabled=lambda n:n.get('enabled')=='true' and n.get('focusable')=='true' and n.get('clickable')=='true'
 icons=sorted((n for n in children if ident(n,'icon') and enabled(n)),key=lambda n:box(n)[0])
 if len(icons)!=7 or len({(box(n)[1],box(n)[3]) for n in icons})!=1:return None
 roles=[('ICON'+str(i),n)for i,n in enumerate(icons)]
 roles += [('KEY_'+n.get('text',''),n)for n in children if ident(n,'text') and enabled(n) and len(n.get('text',''))==1]
 if len(roles)<20 or len({r for r,_ in roles})!=len(roles):return None
 focused=[r for r,n in roles if n.get('focused')=='true']
 if not focused and edit.get('focused')=='true':focused=['EDIT']
 if len(focused)!=1:return None
 value=edit.get('text','');value='' if value in ('Keywords…','關鍵字…','关键字…') else value
 return value,focused[0],{r:box(n) for r,n in roles}

def direction(roles,current,target):
 if current=='EDIT':return 'DPAD_DOWN','ICONS'
 if current==target:return None
 here=roles.get(current);there=roles.get(target)
 if not here or not there:return None
 if here[1]==there[1]:
  sign=1 if there[0]>here[0] else -1
  options=sorted(((b[0]-here[0])*sign,n)for n,b in roles.items()if b[1]==here[1] and (b[0]-here[0])*sign>0)
  if not options or len(options)>1 and options[0][0]==options[1][0]:return None
  return ('DPAD_RIGHT' if sign==1 else 'DPAD_LEFT'),options[0][1]
 sign=1 if there[1]>here[1] else -1
 options=sorted(((b[1]-here[1])*sign,abs(b[0]-here[0]),n)for n,b in roles.items()if (b[1]-here[1])*sign>0 and min(b[2],here[2])>max(b[0],here[0]))
 if not options or len(options)>1 and options[0][:2]==options[1][:2]:return None
 return ('DPAD_DOWN' if sign==1 else 'DPAD_UP'),options[0][2]

def run(old,package,result,save):
 row=result['keyboard_ui_case']={'state':'STARTED','steps':[],'scope':'normal remote visible keyboard input/cursor/cap/Zhuyin and ordinary long-touch clear; not remote-held clear, grapheme/voice/IME/stale callback'};save()
 pid=old['start']();old['home_item'](('Search','搜尋','搜索'));old['wait'](lambda:old['focus']('SearchActivity'),'KEYBOARD_SEARCH_FOCUS',12)
 def snap():
  assert old['focus']('SearchActivity') and old['shell']('pidof',package)==pid,'KEYBOARD_OWNER_CHANGED'
  return shape(old['ui'](),package)
 def choose(target,before,long=False):
  for attempt in range(28):
   s=old['wait'](snap,'KEYBOARD_SHAPE_UNAVAILABLE',8)
   assert s[0]==before,'KEYBOARD_TEXT_CHANGED'
   assert target in s[2],'KEYBOARD_TARGET_MISSING'
   if s[1]==target:
    if long:
     # Android shell --longpress emits a repeat flag, not an elapsed View hold.
     # Use an ordinary stationary long touch on the freshly witnessed icon.
     # This explicitly does NOT establish remote-held DPAD behavior.
     b=s[2][target];x=(b[0]+b[2])//2;y=(b[1]+b[3])//2
     old['shell']('input','touchscreen','swipe',str(x),str(y),str(x),str(y),'1200');time.sleep(.7)
     old['key']('TAB')
    else:old['key']('DPAD_CENTER')
    return
   route=direction(s[2],s[1],target);assert route is not None,'KEYBOARD_ROUTE_UNAVAILABLE'
   old['key'](route[0])
   def moved():
    n=snap();return n if n and n[0]==before and (n[1]==route[1] or route[1]=='ICONS' and n[1].startswith('ICON'))else None
   old['wait'](moved,'KEYBOARD_FOCUS_NOT_WITNESSED',5)
  raise AssertionError('KEYBOARD_ROUTE_BUDGET')
 def check(label,value):
  def witnessed():
   v=snap()
   if v:row['last_observation']={'checkpoint':label,'expected_length':len(value),'actual_length':len(v[0]),'focus':v[1],'exact_value_matches':v[0]==value};save()
   return v if v and v[0]==value else None
  s=old['wait'](witnessed,'KEYBOARD_VALUE_NOT_WITNESSED',8)
  row['steps'].append({'id':label,'length':len(value),'state':'PASS'});save();return s
 s=check('EMPTY_ENTRY','')
 if 'KEY_A' not in s[2]:choose('ICON5','');s=check('ENGLISH_LAYOUT','')
 assert 'KEY_A' in s[2] and 'KEY_B' in s[2],'KEYBOARD_ENGLISH_UNAVAILABLE'
 value=''
 for ch in 'ABC':choose('KEY_'+ch,value);value+=ch;check('TYPE_'+ch,value)
 choose('ICON1',value);choose('KEY_D',value);value='ABDC';check('INSERT_AT_CURSOR',value)
 choose('ICON3',value);value='ABC';check('DELETE_AT_CURSOR',value)
 choose('ICON2',value);choose('KEY_E',value);value='ABCE';check('MOVE_RIGHT_INSERT',value)
 choose('ICON3',value,long=True);value='';check('LONG_CLEAR','')
 for i in range(20):choose('KEY_A',value);value+='A';check('CAP_FILL_'+str(i+1),value)
 choose('KEY_B',value);check('CAP_REJECT_21',value)
 choose('ICON3',value);value='A'*19;check('CAP_DELETE',value)
 choose('KEY_B',value);value+='B';check('CAP_REPLACE',value)
 choose('ICON3',value,long=True);value='';check('CAP_CLEAR',value)
 choose('ICON5',value);s=check('ZHUYIN_LAYOUT',value)
 assert 'KEY_ㄅ' in s[2] and 'KEY_ㄆ' in s[2] and 'KEY_A' not in s[2],'KEYBOARD_ZHUYIN_NOT_REBOUND'
 for ch in 'ㄅㄆ':choose('KEY_'+ch,value);value+=ch;check('ZHUYIN_TYPE_'+str(len(value)),value)
 choose('ICON1',value);choose('ICON3',value);value='ㄆ';check('ZHUYIN_CURSOR_DELETE',value)
 choose('ICON3',value,long=True);value='';check('ZHUYIN_CLEAR',value)
 choose('ICON5',value);s=check('ENGLISH_RESTORED',value);assert 'KEY_A' in s[2] and 'KEY_ㄅ' not in s[2],'KEYBOARD_ENGLISH_NOT_REBOUND'
 old['key']('BACK');old['wait'](lambda:old['focus']('HomeActivity'),'KEYBOARD_RETURN_HOME',8)
 assert old['shell']('pidof',package)==pid,'KEYBOARD_RETURN_PROCESS'
 row['state']='PASS';save();print('TV598_KEYBOARD_UI',result['abi'],len(row['steps']),'ordinary checkpoints PASS',flush=True)
