// SPDX-License-Identifier: GPL-3.0-only
#include "ig_plane.h"
#include <iostream>
#include <stdexcept>

static int checks;
static void check(bool ok, const char* why) {
    ++checks; if (!ok) throw std::runtime_error(why);
}
int main() {
    using fingmi::IgPlane;
    IgPlane ig;
    BD_OVERLAY e{};
    e.plane=BD_OVERLAY_IG; e.cmd=BD_OVERLAY_INIT; e.w=3; e.h=2; e.x=4; e.y=5;
    ig.event(&e);
    check(ig.ready(-1) && ig.ready(-1)->data.size()==4, "init hides previous image");
    ig.consume();
    BD_PG_PALETTE_ENTRY pal[256]{};
    pal[1]={235,128,128,255}; pal[2]={16,128,128,128}; pal[255]={235,128,128,255};
    // Authored row-boundary EOL followed by a second color,
    // and transparent reserved index. The callback must own its output.
    BD_PG_RLE_ELEM runs[]={{3,1},{0,0},{2,2},{1,255}};
    e.cmd=BD_OVERLAY_DRAW; e.x=e.y=0; e.palette=pal; e.img=runs;
    ig.event(&e);
    check(!ig.failed() && !ig.ready(1000), "no publication until FLUSH");
    e.cmd=BD_OVERLAY_FLUSH; e.pts=100; ig.event(&e);
    pal[1].T=0; runs[0].color=2;
    check(!ig.ready(-1) && !ig.ready(99), "no early timed image");
    const auto* frame=ig.ready(100);
    check(frame && frame->data.size()==10 && frame->data[0]==4 && frame->data[1]==5, "origin and size");
    check(uint32_t(frame->data[4])==0xffeb8080 && uint32_t(frame->data[6])==0xffeb8080, "copied first row");
    check(uint32_t(frame->data[7])==0x80108080 && frame->data[9]==0, "alpha and reserved transparency");
    ig.consume();
    e.cmd=BD_OVERLAY_WIPE; e.x=1;e.y=0;e.w=2;e.h=1;ig.event(&e);
    e.cmd=BD_OVERLAY_FLUSH;e.pts=IgPlane::kPtsMask-1;ig.event(&e);
    check(!ig.ready(IgPlane::kPtsMask-2), "wrap future");
    frame=ig.ready(0);check(frame && frame->data[4]!=0 && frame->data[5]==0 && frame->data[6]==0, "wipe and wrap due");ig.consume();
    e.cmd=BD_OVERLAY_HIDE;ig.event(&e);check(!ig.ready(1),"hide waits for flush");
    e.cmd=BD_OVERLAY_FLUSH;e.pts=-1;ig.event(&e);frame=ig.ready(-1);
    check(frame && std::all_of(frame->data.begin()+4,frame->data.end(),[](int32_t v){return v==0;}),"hidden plane");ig.consume();
    e.plane=BD_OVERLAY_PG;e.cmd=BD_OVERLAY_CLOSE;ig.event(&e);check(!ig.ready(-1),"PG ignored");
    e.plane=BD_OVERLAY_IG;ig.event(&e);check(ig.ready(-1) && ig.ready(-1)->data[2]==0,"close clears immediately");ig.consume();
    IgPlane across;e.cmd=BD_OVERLAY_INIT;e.x=e.y=0;e.w=3;e.h=2;across.event(&e);across.consume();
    BD_PG_RLE_ELEM spanning[]={{4,2},{1,1},{1,255}};e.cmd=BD_OVERLAY_DRAW;e.img=spanning;across.event(&e);
    e.cmd=BD_OVERLAY_FLUSH;e.pts=-1;across.event(&e);frame=across.ready(-1);
    check(frame && uint32_t(frame->data[7])==0x80108080 && frame->data[9]==0,"run crosses scanline");
    across.consume();
    IgPlane malformed;e.cmd=BD_OVERLAY_INIT;e.x=e.y=0;e.w=2;e.h=1;malformed.event(&e);
    BD_PG_RLE_ELEM bad[]={{3,1}};e.cmd=BD_OVERLAY_DRAW;e.img=bad;malformed.event(&e);
    check(malformed.failed() && !malformed.ready(100),"invalid RLE fails closed");
    IgPlane supersede;e.cmd=BD_OVERLAY_INIT;supersede.event(&e);e.cmd=BD_OVERLAY_FLUSH;e.pts=100;supersede.event(&e);
    e.pts=-1;supersede.event(&e);check(supersede.ready(-1)!=nullptr,"immediate full snapshot supersedes future");
    supersede.consume();check(!supersede.ready(100),"obsolete future frame not presented");
    IgPlane overflow;e.cmd=BD_OVERLAY_INIT;overflow.event(&e);e.cmd=BD_OVERLAY_FLUSH;
    for(int i=0;i<4;i++){e.pts=i+1;overflow.event(&e);}
    check(overflow.failed() && !overflow.ready(1),"bounded publication fails closed");
    std::cout<<"PASS_HDMV_IG_CALLBACK_CONTRACT checks="<<checks<<" SYNTHETIC_CALLBACKS_NOT_DISC_MENU\n";
}
