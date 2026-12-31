#!/usr/bin/env python3
"""Real normal settings/QR UI paths, without a phone upload or Core/network test.

Never capture a pairing image or read the secret pairing URL. UI disappearance
is not a claim that the remote HTTP token was independently exercised.
"""
import re,time

def activate_value(old,row,label):
    before=old['ident'](label,4).get('text','')
    node=old['ident'](row,4)
    if node.get('focused')=='true':old['key']('DPAD_CENTER')
    else:
        old['tap'](node)
        if old['ident'](label,4).get('text','')==before:
            old['require'](old['ident'](row,4).get('focused')=='true','SETTINGS_ROW_FOCUS')
            old['key']('DPAD_CENTER')
    after=old['ident'](label,4).get('text','')
    old['require'](before!=after,'SETTINGS_VALUE_DID_NOT_CHANGE')
    return before,after

def background(old,package):
    old['start']();old['settings']();old['open_option']('player')
    old['wait'](lambda:old['focus']('SettingPlayerActivity'),'PLAYER_SETTINGS_FOCUS')
    initial,changed=activate_value(old,'background','backgroundText')
    old['key']('BACK');old['key']('BACK')
    old['wait'](lambda:old['focus']('HomeActivity'),'SETTINGS_RETURN_HOME')
    old['shell']('am','force-stop',package);old['start']()
    old['settings']();old['open_option']('player')
    old['wait'](lambda:old['focus']('SettingPlayerActivity'),'REOPEN_PLAYER_SETTINGS')
    old['require'](old['ident']('backgroundText',4).get('text','')==changed,'BACKGROUND_VALUE_NOT_PERSISTED')
    before,restored=activate_value(old,'background','backgroundText')
    old['require'](before==changed and restored==initial,'BACKGROUND_RESTORE')
    old['key']('BACK');old['key']('BACK')
    old['wait'](lambda:old['focus']('HomeActivity'),'SETTINGS_RETURN_HOME')
    return {'state':'PASS','scope':'ordinary setting toggles and survives force-stop/reopen; not active-media background behavior'}

def qr_case(old,package,kind,exit_kind):
    old['start']();old['settings']();old['editor']()
    title='手機傳送分享連結' if kind=='SHARE' else '手機傳送直播規則'
    def window_key():
        rows=[line for line in old['shell']('dumpsys','window').splitlines() if line.lstrip().startswith('mCurrentFocus=')]
        if len(rows)!=1:return None
        m=re.search(r'mCurrentFocus=Window\{([a-fA-F0-9]{1,16}) u0 '+re.escape(package)+r'/',rows[0])
        return m[1] if m else None
    before=window_key();old['require'](before is not None,'QR_EDITOR_WINDOW')
    button=old['text']('PHONE_INPUT',title,4)
    old['require'](button.get('class','').endswith('Button'),'QR_BUTTON_NOT_WITNESSED')
    if button.get('focused')=='true':old['key']('DPAD_CENTER')
    else:
        old['tap'](button)
        # Leanback can consume the first touch only to focus. Activate only
        # the still-visible exact editor button, never the new QR title.
        focused=old['locate'](old['ui'](),lambda n:n.get('text')==title
            and n.get('class','').endswith('Button') and n.get('focused')=='true')
        if focused is not None and window_key()==before:old['key']('DPAD_CENTER')
    activation_window_changed=window_key()!=before
    samples=[]
    def structure(nodes):
        # Fixed labels and structural names only. Never archive QR content,
        # user-entered fields, content descriptions, an image or a raw tree.
        known={'準備手機傳送…':'PREPARING','確認帶入':'CONFIRM','取消':'CANCEL','全部清除':'EDITOR','手機傳送分享連結':'SHARE_TITLE','手機傳送直播規則':'RULES_TITLE'}
        classes=sorted({n.get('class','') for n in nodes if re.fullmatch('[A-Za-z0-9_.$]{1,100}',n.get('class',''))})
        ids=sorted({n.get('resource-id','').split(':id/')[-1] for n in nodes if re.fullmatch('[A-Za-z0-9_.]+:id/[A-Za-z0-9_]{1,70}',n.get('resource-id',''))})
        return {'nodes':len(nodes),'classes':classes[:25],'ids':ids[:35],'labels':sorted({known[n.get('text')] for n in nodes if n.get('text') in known}),
                'ready_labels':sum('3 分鐘內' in n.get('text','') for n in nodes),'editor_focused':window_key()==before}
    def ready():
        nodes=old['ui']()
        shape=structure(nodes)
        if len(samples)<2:samples.append(shape)
        else:samples[-1]=shape
        return old['locate'](nodes,lambda n:'3 分鐘內' in n.get('text','')) is not None
    try:old['wait'](ready,'QR_NOT_READY',12)
    except Exception:
        # Explicit non-pass. A missing eligible virtual LAN cannot pass a QR test.
        known={'準備手機傳送…':'PREPARING','請連上同一個信任的 Wi-Fi 或有線區域網路，再重新掃碼。':'NO_ELIGIBLE_LAN','區域網路權限未開啟，草稿未變更。':'PERMISSION_REFUSED','傳送已取消或逾時，草稿未變更。':'CANCELLED'}
        nodes=old['ui']()
        labels=sorted({known[n.get('text')] for n in nodes if n.get('text') in known})
        editor_button=any(n.get('text')==title and n.get('class','').endswith('Button') for n in nodes)
        return {'state':'NOT_AVAILABLE','failure':'QR_NOT_READY','observed':labels,'editor_button_visible':editor_button,'activation_window_changed':activation_window_changed,'panel':old['panel'](nodes),'structure':samples,'scope':'may require an active eligible Wi-Fi/Ethernet LAN; no QR acceptance claimed'}
    confirm=old['locate'](old['ui'](),lambda n:n.get('text')=='確認帶入')
    old['require'](confirm is not None and confirm.get('enabled')=='false','QR_CONFIRM_WITHOUT_DRAFT')
    if exit_kind=='BACK':old['key']('BACK')
    elif exit_kind=='HOME':
        old['key']('HOME')
        old['require'](not old['focus']('SettingActivity'),'QR_BACKGROUND_NOT_OBSERVED')
        old['shell']('am','start','-W','-a','android.intent.action.MAIN','-c','android.intent.category.LAUNCHER','-f','0x10200000','-n',package+'/com.fongmi.android.tv.ui.activity.HomeActivity')
    elif exit_kind=='SLEEP':
        old['key']('SLEEP')
        try:
            old['wait'](lambda:re.search(r'mWakefulness=(Asleep|Dozing)',old['shell']('dumpsys','power')),'QR_SLEEP_NOT_OBSERVED',8)
            time.sleep(2)
        finally:old['key']('WAKEUP');old['shell']('wm','dismiss-keyguard')
    elif exit_kind=='EXPIRE':time.sleep(185)
    else:raise AssertionError('QR_EXIT_KIND')
    def dismissed():
        nodes=old['ui']()
        return old['locate'](nodes,lambda n:'3 分鐘內' in n.get('text','') or n.get('text')=='確認帶入') is None
    old['wait'](dismissed,'QR_WINDOW_NOT_DISMISSED',12)
    old['services']()
    return {'state':'PASS','kind':kind,'exit':exit_kind,'scope':'actual QR ready and disabled confirmation, then window dismissal; no handset upload, token request, stored secret or Core test'}

def run(old,package,result,save):
    cases=result['settings_ui_cases']=[]
    specs=[('BACKGROUND_PERSISTENCE',lambda:background(old,package))]
    for kind,exit_kind in [('SHARE','BACK'),('RULES','HOME'),('SHARE','SLEEP'),('RULES','EXPIRE')]:
        specs.append(('QR_'+kind+'_'+exit_kind,lambda k=kind,e=exit_kind:qr_case(old,package,k,e)))
    for label,action in specs:
        row={'id':label,'state':'STARTED'};cases.append(row);save()
        try:row.update(action())
        except Exception as error:row.update(state='FAIL',failure=str(error) if re.fullmatch('[A-Z0-9_]{1,100}',str(error)) else type(error).__name__)
        finally:
            # Failures do not poison independent cases; only this disposable app.
            old['shell']('am','force-stop',package,check=False)
            save();print('TV598_SETTINGS_UI',result['abi'],label,row['state'],row.get('failure',''),{k:row[k] for k in ('observed','editor_button_visible','activation_window_changed','panel','structure') if k in row},flush=True)
    assert len(cases)==5 and all(c['state']=='PASS' for c in cases),'SETTINGS_UI_INCOMPLETE'
