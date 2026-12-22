# TV-only cold aspect persistence check

This is a synthetic Hosted Android 11 proof, not a release or a second
signing scope. It stages the pre-existing stock TV and existing self-target
P05 helper. Only the existing aspect QA mode runs this new case;
historical v68 receipts and the four-mode test implementation remain readable.

Normal TV inputs select an authored local episode, verify the default
Original presentation, then make only one Scale change and verify Fill.
Ordinary Back releases playback. Cold startup of the same package must
create a new PID; the same episode needs a fresh full local body, correct
Fill without any second Scale activation, and verified normal Back and
cleanup. No video frames, UI dumps, runtime paths or configured sources
are published. The job artifact is the original bounded text receipt.

No checks of audio fidelity, another title's scale, real sources,
non-API30 devices, or physical TVs are implied by a pass. Without the
full still-owned picture/clock/body/cleanup proof the case is incomplete.

Host clock-gate control:
    python3 -I -B scripts/media-source/p05-aspect-cold/test-cold-paired-clock.py
