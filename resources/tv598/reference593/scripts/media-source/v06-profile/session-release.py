"""Strict app-scoped Android 11 standard media-session dump readback.

Unknown records, ambiguous owners and truncation never witness absence.
An unrelated priority record/profile is not evidence against app cleanup.
"""
import re

PKG="com.fongmi.android.tv"
AUDIO="Audio playback (lastly played comes first)"
PREFIX="MEDIA SESSION SERVICE (dumpsys media_session)"
PACKAGE=r"[A-Za-z][A-Za-z0-9_]*(?:[.][A-Za-z][A-Za-z0-9_]*)*"
USER=r"(?:0|[1-9][0-9]{0,4})"
TAG=r"[A-Za-z0-9][A-Za-z0-9_. :+-]{0,127}"
REF=re.compile(rf"({PACKAGE})/({TAG}) [(]userId=({USER})[)]")
RECORD=re.compile(rf"({TAG}) ({PACKAGE})/({TAG}) [(]userId=({USER})[)]")
IDENT=re.compile(rf"ownerPid=([1-9][0-9]{{0,9}}), ownerUid=([1-9][0-9]{{0,11}}), userId=({USER})")
HEADER=re.compile(rf"Record for full_user=({USER})((?:, profile_user={USER}){{0,8}})")
COUNT=re.compile(r"  Sessions Stack - have (0|[1-9][0-9]{0,2}) sessions:")
LAST_PACKAGES=re.compile(rf"  uid=(?:0|[1-9][0-9]{{0,11}}) packages=(?:{PACKAGE}(?: +{PACKAGE})* *)?")
FIELD_PREFIX=("launchIntent=","mediaButtonReceiver=","active=","flags=","rating type=",
              "controllers: ","state=","audioAttrs=","volumeType=","metadata: ","queueTitle=")
USER_FIELDS=("  Volume key long-press listener: ","  Volume key long-press listener package: ",
             "  Media key listener: ","  Media key listener package: ",
             "  OnMediaKeyEventDispatchedListener: added ","  OnMediaKeyEventSessionChangedListener: added ",
             "  Last MediaButtonReceiver: ","  Media button session is ")


def record(block,indent,user_ids):
    """Exact AOSP android-11.0.0_r1 MediaSessionRecord.dump field order."""
    if len(block)!=14 or not block[0].startswith(indent):return None
    top=RECORD.fullmatch(block[0][len(indent):])
    if top is None or top[1]!=top[3] or int(top[4]) not in user_ids:return None
    inner=indent+"  "
    if not all(s.startswith(inner) for s in block[1:]):return None
    fields=[s[len(inner):] for s in block[1:]]
    owner=IDENT.fullmatch(fields[0])
    if owner is None or owner[3]!=top[4] or int(owner[2])//100000!=int(top[4]):return None
    if fields[1]!="package="+top[2] or not all(s.startswith(k) for s,k in zip(fields[2:],FIELD_PREFIX)):
        return None
    if fields[4] not in ("active=true","active=false"):return None
    if (re.fullmatch(r"volumeType=-?[0-9]+, controlType=-?[0-9]+, max=-?[0-9]+, current=-?[0-9]+",fields[-3]) is None or
            re.fullmatch(r"queueTitle=.*, size=(?:0|[1-9][0-9]{0,5})",fields[-1]) is None):
        return None
    return top[2],top[3],int(top[4])


def reference(value,known_users):
    if value=="null":return True
    token=REF.fullmatch(value)
    return token is not None and token[1]!=PKG and int(token[3]) in known_users


def user_head(lines,users):
    idx=0
    for k in USER_FIELDS:
        if idx>=len(lines) or not lines[idx].startswith(k):return False
        value=lines[idx][len(k):]
        idx+=1
        if k.startswith("  Media button"):
            if not reference(value,users):return False
        if k.endswith("added "):
            m=re.fullmatch(r"(0|[1-9][0-9]{0,2}) listener[(]s[)]",value)
            if m is None:return False
            for _ in range(int(m[1])):
                if idx>=len(lines) or not lines[idx].startswith("    from "):return False
                idx+=1
    return idx==len(lines)


def app_absence_status(raw, own_user):
    """Finite diagnostic only; known complete absent status is the sole positive."""
    if type(raw) is not str or not 0<len(raw)<=700000 or "\0" in raw or type(own_user) is not int:return "DUMP_SIZE"
    # Tabs and other non-printables are not valid structural characters in these dumps.
    if any(ord(ch)<32 and ch not in "\r\n" for ch in raw):return "DUMP_CONTROL_CHARACTERS"
    ls=raw.splitlines()
    if not 5<=len(ls)<=3500 or any(len(s)>16000 for s in ls) or ls[0]!=PREFIX or ls[1]!="":return "DUMP_HEADER"
    if re.fullmatch(r"(0|[1-9][0-9]{0,3}) sessions listeners[.]",ls[2]) is None:return "DUMP_LISTENER_HEADER"
    if ls.count("User Records:")!=1 or ls.count(AUDIO)!=1 or not ls[3].startswith("Global priority session is "):return "DUMP_SECTIONS"
    if sum(s.startswith("Global priority session is ") for s in ls)!=1:return "GLOBAL_DUPLICATE"
    u=ls.index("User Records:"); a=ls.index(AUDIO)
    if not 3<u<a or any(LAST_PACKAGES.fullmatch(s) is None for s in ls[a+1:]):return "AUDIO_TAIL"
    middle=ls[u+1:a]
    users=[(i,HEADER.fullmatch(s)) for i,s in enumerate(middle) if s.startswith("Record for full_user=")]
    if not users or len(users)>8 or users[0][0]!=0 or any(h is None for _,h in users):return "USER_HEADER"
    known=set();by_group=[]
    for _,h in users:
        ids=[int(h[1]),*map(int,re.findall(r", profile_user=([0-9]+)",h[2]))]
        if len(set(ids))!=len(ids) or known.intersection(ids):return "USER_DUPLICATE"
        group=set(ids);known.update(group);by_group.append(group)
    if own_user not in known:return "OWN_USER_UNKNOWN"
    global_ref=ls[3][len("Global priority session is "):]
    if not reference(global_ref,known):return "GLOBAL_REFERENCE"
    if global_ref=="null":
        if u!=4:return "GLOBAL_EMPTY_STRUCTURE"
    else:
        foreign=REF.fullmatch(global_ref)
        got=record(ls[4:u],"  ",known)
        if got!=(foreign[1],foreign[2],int(foreign[3])):return "GLOBAL_RECORD_STRUCTURE"
    for index,(i,_) in enumerate(users):
        end=users[index+1][0] if index+1<len(users) else len(middle)
        block=middle[i+1:end]
        stacks=[(j,COUNT.fullmatch(s)) for j,s in enumerate(block) if s.startswith("  Sessions Stack - have ")]
        if len(stacks)!=1 or stacks[0][1] is None:return "USER_STACK_HEADER"
        point,count=stacks[0]
        if not user_head(block[:point],known):return "USER_BUTTON_OR_STRUCTURE"
        body=block[point+1:]
        if len(body)!=14*int(count[1]):
            if any(x.startswith("    token=") for x in body):return "SESSION2_STACK_UNSUPPORTED"
            return "STACK_COUNT"
        for j in range(0,len(body),14):
            item=record(body[j:j+14],"    ",by_group[index])
            if item is None:return "STACK_RECORD_STRUCTURE"
            if item[0]==PKG:return "OWN_STACK_RECORD"
    return "COMPLETE_APP_ABSENT"


def complete_stack_absent(raw, own_user):
    return app_absence_status(raw,own_user)=="COMPLETE_APP_ABSENT"
