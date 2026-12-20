"""Synthetic API30 field-order fixtures; no on-device dumps copied."""
APP = "com.fongmi.android.tv"
FOREIGN = "org.example.other"
SERVICE = "ACTIVITY MANAGER SERVICES (dumpsys activity services)"
COMPONENT = APP + "/.service.PlaybackService"
NO_SERVICE = SERVICE + "\n  (nothing)\n"
OWN_SERVICE = SERVICE + "\n  User 0 active services:\n  * ServiceRecord{0101 u0 " + COMPONENT + "}\n"
SHORT_ABSENT = ("Global priority session is null\nUser Records:\nRecord for full_user=0\n"
                "  Sessions Stack - have 0 sessions:\nAudio playback (lastly played comes first)\n")


def record(pid, title="Atlas Twin", *, state=3, pos=5000, updated=100001, tag="atlas", user=0, pkg=APP, active=None):
    uid=100000*user+10142
    if active is None:
        active=state in (2,3)
    return [f"{tag} {pkg}/{tag} (userId={user})",
            f"  ownerPid={pid}, ownerUid={uid}, userId={user}",
            f"  package={pkg}",
            "  launchIntent=null", "  mediaButtonReceiver=null",
            "  active="+str(active).lower(), "  flags=3", "  rating type=0", "  controllers: 1",
            f"  state=PlaybackState {{state={state}, position={pos}, speed=1.0, updated={updated}}}",
            "  audioAttrs=AudioAttributes: usage=USAGE_MEDIA",
            "  volumeType=1, controlType=2, max=15, current=7",
            "  metadata: size=2, description="+title+", null, null",
            "  queueTitle=null, size=0"]


def dump(*rows, priority=None, other_user=False, route="null"):
    history=f"  uid=10142 packages={APP} "  # last audio UID is not a playing record
    lines=["MEDIA SESSION SERVICE (dumpsys media_session)", "", "0 sessions listeners.",
           "Global priority session is "+("null" if priority is None else f"{FOREIGN}/other (userId=0)")]
    if priority is not None:lines.extend("  "+s for s in priority)
    lines.append("User Records:")
    def group(user,sessions,button):
        lines.extend([f"Record for full_user={user}",
                      "  Volume key long-press listener: null","  Volume key long-press listener package: null",
                      "  Media key listener: null","  Media key listener package: null",
                      "  OnMediaKeyEventDispatchedListener: added 0 listener(s)",
                      "  OnMediaKeyEventSessionChangedListener: added 0 listener(s)",
                      "  Last MediaButtonReceiver: component="+APP+"/.Receiver",
                      "  Media button session is "+button,
                      f"  Sessions Stack - have {len(sessions)} sessions:"])
        for section in sessions:
            lines.extend("    "+s for s in section)
    group(0,rows,route)
    if other_user:
        group(10,[record(888,tag="profile",user=10,pkg=FOREIGN)],"null")
    lines.extend(("Audio playback (lastly played comes first)",history))
    return "\n".join(lines)+"\n"
