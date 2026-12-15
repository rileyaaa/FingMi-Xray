// SPDX-License-Identifier: GPL-3.0-only
package com.fongmi.android.tv.ui.dialog;

import com.fingmi593.policy.PhoneDraft;

/** Standalone phone page. No credentials, TV settings, scripts from disk, cookies or storage. */
final class PhonePage {
    private PhonePage() {}

    private static final String SHARE = """
            <h1>傳送分享連結</h1>
            <label>單一 Xray 分享連結<textarea disabled id="share" rows="5" autocomplete="off"
                spellcheck="false" autocorrect="off" autocapitalize="off"></textarea></label>
            """;
    private static final String RULES = """
            <h1>傳送直播規則</h1>
            <p>用逗號或換行分隔，每欄最多 4096 字元。兩欄會一起取代，留白將清除該欄，不會變更內建清單開關。</p>
            <label>直播自訂分組<textarea disabled id="groups" rows="3" autocomplete="off"
                spellcheck="false" autocorrect="off" autocapitalize="off"></textarea></label>
            <label>直播自訂頻道<textarea disabled id="channels" rows="5" autocomplete="off"
                spellcheck="false" autocorrect="off" autocapitalize="off"></textarea></label>
            """;

    static String render(PhoneDraft.Kind kind, long remainingMs) {
        return """
            <!doctype html><html lang="zh-Hant"><meta charset="utf-8">
            <meta name="viewport" content="width=device-width,initial-scale=1">
            <title>傳送至電視</title><style>
            :root{color-scheme:light dark} body{margin:2em auto;padding:0 1em;max-width:32em;font:17px/1.55 system-ui}
            h1{font-size:1.5em} textarea,button{font:inherit;display:block;width:100%;box-sizing:border-box;
            border-radius:.5em;padding:.55em;margin:.3em 0 1em} button{background:#1858ac;color:white;border:0}
            button:disabled{opacity:.55}
            </style><body><p>僅用於信任的區域網路。HTTP 未加密，網路上的其他人可能讀取傳送內容。</p>
            """ + (kind == PhoneDraft.Kind.SHARE ? SHARE : RULES) + """
            <button id="send" type="button" disabled>傳送到電視</button>
            <p role="status" id="status">請在電視開啟傳送畫面並掃碼，需要啟用 JavaScript。</p>
            <script>
            (() => {
              const send = document.getElementById('send'), status = document.getElementById('status');
              const fields = Array.from(document.querySelectorAll('textarea'));
              let ticket = location.hash.slice(1);
              history.replaceState(null, '', '/');
              if (!/^[a-f0-9-]{36}$/.test(ticket)) return;
              status.textContent = '傳送後，請在電視確認帶入，再按「儲存」。';
              fields.forEach(field => { field.disabled = false; });
              send.disabled = false;
              const close = message => {
                ticket = ''; send.disabled = true;
                fields.forEach(field => { field.value = ''; field.disabled = true; });
                status.textContent = message;
                clearTimeout(timer);
              };
              const timer = setTimeout(() => close('已逾時，請重新掃碼。'), REMAINING_MS);
              window.addEventListener('pagehide', () => close('頁面已關閉，請重新掃碼。'));
              send.onclick = async () => {
                if (send.disabled || !ticket) return;
                const body = new URLSearchParams();
                fields.forEach(field => body.set(field.id, field.value));
                fields.forEach(field => { field.disabled = true; });
                send.disabled = true;
                status.textContent = '傳送中…';
                try {
                  const res = await fetch('/', {method:'POST', credentials:'omit', cache:'no-store',
                    mode:'same-origin', redirect:'error', headers:{'X-TV-Draft':ticket}, body});
                  if (!ticket) return;
                  if (res.ok) {
                    close('電視已收到草稿，尚未儲存。請在電視確認並儲存。');
                  } else if (res.status === 400) {
                    status.textContent = '未收到草稿，請檢查格式與長度。';
                    fields.forEach(field => { field.disabled = false; });
                    send.disabled = false;
                  } else close('傳送已失效，請重新掃碼。');
                } catch {
                  if (ticket) close('未取得回覆，請先查看電視，未收到再重新掃碼。');
                }
              };
            })();
            </script></body></html>
            """.replace("REMAINING_MS", Long.toString(remainingMs));
    }
}
