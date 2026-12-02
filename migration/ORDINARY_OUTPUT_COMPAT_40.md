# Host output compatibility — source candidate, not CI acceptance

Base: 7601ae1d625966771d9c0c50ee2a9e30c4b8bf78. Fixed TV d3a0b84b24cf6628d72a4dbc2be453875b005536; fixed Media3 3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d.

- Seven staged host file identities and exact replacement counts were checked by replay against fixed source. The late projection retains other prior host adaptations. Android compilation and real device behavior are NOT_RUN.
- Exo SurfaceControl private retention switch removed; normal renderer surface lifecycle remains. The public AudioTrackAudioOutputProvider and ForwardingAudioOutputProvider connect the initial passthrough preference to the actual custom sink in both playback and preloading factories. Disabled policy rejects encoded support/configuration while retaining the real PCM provider. No live output change is claimed.
- Fixed Exo DV construction policy preserved. Exo DV and both engines' audio passthrough preferences use the existing next-open rebuild policy, with explicit next-open notification and preload invalidation, not a claimed live switch. No native reload or playback restart is synthesized. MPV DV future, native receipt and pending getter remain untouched.
- MPV font family and configured directories retained. No verified concrete file/TTC face selection at this fixed layer; unsupported chained host call removed. Exact face selection remains unavailable.
- **Open:** startup script initial/replacement ownership (confirmed native old-client exit, not unload ACK), and ordinary DataSource.Factory bridge (real open/read/seek/close, host HTTP/cache and source ownership). Existing ISO transport is not the ordinary provider. Neither is replaced with a placeholder.
- No new Android result or reduction of the historical 28 compiler diagnostics is claimed. HDMV class allowlist unchanged. No new full trigger until the remaining source providers are completed.
