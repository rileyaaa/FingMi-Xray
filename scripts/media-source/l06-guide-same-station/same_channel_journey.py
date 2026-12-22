"""Stock-arm64 normal live journey orchestration with explicit owned device/fixture adapters."""
import time

class Unwitnessed(ValueError):pass

def execute(*, actor_for, cut, ledger, evidence, engine, coverage, clips, enter,
            released, cleanup, clock=time.monotonic, sleep=time.sleep):
    """Ran only when the caller already attests Android 11, APK, ordinary helper and loopback.
    Do not recover an ownership failure with a different control or alternate lane.
    Contract: ledger owns a single loopback server/route, and its records are exact
    successful byte ranges and finite guide body/retirement outcomes; see owned_range.
    """
    if (any(not callable(q) for q in (actor_for,enter,released,cleanup,clock,sleep,coverage))
        or type(cut) is not float or not 130.<=cut-clock()<=250.):
        return "L06_SAME_CHANNEL_START_NOT_RUN"
    def gate(ok, code):
        if ok is not True:raise Unwitnessed(code)
    def poll(check,until,code):
        for _ in range(96):
            if clock()>=until:break
            value=check()
            if value is not None and value is not False and clock()<until:return value
            sleep(min(.14,max(0.,until-clock())))
        raise Unwitnessed(code)
    def playing(station,cut):
        if cut-clock()<.42:return None
        try:return actor.current(station,cut)
        except ValueError as e:
            if str(e)!="L06_SAME_CHANNEL_EXACT_STATION_UNWITNESSED":raise
        return None
    def pair(station,edge,cap=6.):
        end=min(actor.cut-19.,edge+cap)
        first=poll(lambda:playing(station,end),end,"L06_SAME_CHANNEL_CURRENT_STATION")
        def next_one():
            nxt=playing(station,end)
            if nxt is not None:
                elapsed=nxt.at-first.at
                if (nxt.record==first.record and nxt.published_ms>first.published_ms and
                    .35<=elapsed<=8. and 160<=nxt.position_ms-first.position_ms<=elapsed*1000+900):
                    return nxt
            return None
        return first,poll(next_one,end,"L06_SAME_CHANNEL_INDEPENDENT_CLOCK")
    def ui_hidden(cut):
        try:actor.control("LG_PLAYER",cut)
        except ValueError as e:
            if str(e)=="L06_SAME_CHANNEL_STOCK_CONTROL_UNWITNESSED":return None
            raise
        return True
    def completion(phase,cut,awaited):
        return poll(lambda:ledger.full(phase,cut) or None,min(actor.cut-19.,clock()+10.),awaited)
    actor=None
    result="L06_SAME_CHANNEL_OUTCOME_UNWITNESSED"
    try:
        # enter attests the exact stock same job before creating the one
        # ordinary playlist flow. It is never retried by this function.
        began=clock()
        gate(enter(),"L06_SAME_CHANNEL_INITIAL_LIVE_ENTRY")
        actor=actor_for() # only the actual post-entry Live token can admit keys
        gate(getattr(actor,"cut",None)==cut,"L06_SAME_CHANNEL_INITIAL_OWNER")
        completion("A_MEDIA_1",began,"L06_SAME_CHANNEL_INITIAL_MEDIA")
        poll(lambda:ledger.old_pending() or None,min(actor.cut-19.,clock()+9.),"L06_SAME_CHANNEL_OLD_REQUEST_UNWITNESSED")
        initial=poll(lambda:playing("A",min(actor.cut-19.,clock()+4.)),min(actor.cut-19.,clock()+6.),"L06_SAME_CHANNEL_INITIAL_PLAYER")
        gate(ledger.no_b_or_returned_a(),"L06_SAME_CHANNEL_BEFORE_B_INTENDED")
        switched=actor.shift("A","B")
        completion("B_MEDIA_1",switched,"L06_SAME_CHANNEL_NEW_B_MEDIA")
        completion("B_GUIDE_1",switched,"L06_SAME_CHANNEL_NEW_B_GUIDE")
        b=pair("B",clock())
        b_rows=actor.open_rows("B")
        poll(lambda:ui_hidden(min(actor.cut-19.,clock()+3.1)),min(actor.cut-19.,clock()+10.),"L06_SAME_CHANNEL_B_DRAWER_NOT_CLOSED")
        gate(ledger.old_pending(),"L06_SAME_CHANNEL_OLD_CUT_UNWITNESSED")
        returned=actor.shift("B","A")
        completion("A_MEDIA_2",returned,"L06_SAME_CHANNEL_RETURNED_A_MEDIA")
        completion("A_GUIDE_2",returned,"L06_SAME_CHANNEL_RETURNED_A_GUIDE")
        a=pair("A",clock())
        a_rows=actor.open_rows("A")
        gate(ledger.old_pending(),"L06_SAME_CHANNEL_EARLY_OLD_RELEASE")
        if clock()<=a_rows.at:sleep(.002)
        release_at=clock()
        gate(a_rows.at<release_at<min(actor.drawer[2],actor.cut-19.),"L06_SAME_CHANNEL_RELEASE_CLOCK_UNWITNESSED")
        gate(ledger.release_old(),"L06_SAME_CHANNEL_RELEASE_OP_UNWITNESSED")
        window_end=min(actor.cut-19.,actor.drawer[2])
        poll(ledger.old_outcome,window_end,"L06_SAME_CHANNEL_OLD_OUTCOME_UNWITNESSED")
        # Existing drawer is authoritative. No center/right or Back will
        # be sent to reopen an expired window or compensate for a missed read.
        a_after=pair("A",clock(),min(4.,window_end-clock()))
        a_rows_after=actor.read_after_release(release_at)
        poll(lambda:(clock()>=window_end+.8 and ui_hidden(min(actor.cut-11.,clock()+3.1))) or None,
            min(actor.cut-11.,clock()+10.),"L06_SAME_CHANNEL_A_DRAWER_NOT_CLOSED")
        back=actor.exit_live()
        exited=released(actor.expected[0],min(actor.cut,clock()+18.))
        media=coverage(ledger.ranges(),engine=engine,evidence=evidence,clips=clips,
                       seeds=(began,initial.at,switched,b[0].at,returned,a[0].at))
        result=evidence["proof"](transfers=(*media,*ledger.guides()),initial=initial,switched_at=switched,
               b=b,b_rows=b_rows,returned_at=returned,a=a,a_rows=a_rows,old_released_at=release_at,
               a_after=a_after,a_rows_after=a_rows_after,back_at=back,exited=exited)
    except (ValueError,TimeoutError,OSError) as exc:
        s=str(exc)
        result=s if s.startswith("L06_SAME_CHANNEL_") and s[17:].replace("_","").isalnum() and len(s)<85 else "L06_SAME_CHANNEL_FIXTURE_UNWITNESSED"
    finally:
        try:clean=cleanup()
        except (ValueError,TimeoutError,OSError):clean=False
    return result if clean is True else "L06_SAME_CHANNEL_CLEANUP_UNWITNESSED"
