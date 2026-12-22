# A06: ordinary stock TV User-Agent edit

The existing stock-only Settings workflow scope exercises a separate v94
User-Agent case. Previous v43 incognito and card-size evidence is preserved
and is not rerun or used to certify this case. No change to the application,
Android package inputs, test signer, workflow triggers, or upload contract.

On a fresh isolated Android 11 stock test installation, confirm there is
no user agent override. Navigate with the remote to the normal Player
Settings input, type a fabricated value and explicitly cancel it, then
confirm a different fabricated value and read it back. Require the original
test process to disappear and the ordinary Launcher to start a new process
before reading back the saved value. Explicitly clear and re-open the same
field. No actual user value, phone/QR actions, outside network access,
media or credential export. Only a fixed-schema bounded receipt is used.
An out-of-scope installation, insufficient time, or uncertain owner/UI
results in no false pass and no following unauthorized input. The job's
existing package removal still applies. This verifies the User-Agent
setting UI, not an actual outbound Android media request or sound.

Local replay:
  python3 -I -B scripts/media-source/a06-settings/test-dispatch.py
