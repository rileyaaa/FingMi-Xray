#include "motion-control.h"
#include <assert.h>
#include <stdio.h>
int main(void) {
    int n = 0;
    for (int entry=-1; entry<=3; ++entry)
        for (int playing=-1; playing<=3; ++playing)
            for (int wid=-1; wid<=3; ++wid)
                for (int actual=-1; actual<=3; ++actual) {
                    assert(motion_owner_matches(entry,playing,wid,actual) ==
                           (entry>0 && entry==playing && wid>0 && wid==actual)); ++n;
                }
    const char *states[]={"disabled","ready","source","idle","active","paused","unsupported","error",NULL,"unknown"};
    for (int i=0;i<10;++i) for(int s=0;s<2;++s) for(int k=0;k<4;++k) {
        int fps=(int[]){0,60,120,241}[k];
        bool healthy=(k==0 && i==0) || ((k==1||k==2) && s && i>=1 && i<=5);
        assert(motion_config_healthy(fps,s,states[i])==healthy); ++n;
        assert(motion_retained_receipt(11,20,fps,20,fps,s,states[i])==(healthy?11:0)); ++n;
        assert(motion_retained_receipt(11,20,fps,21,fps,s,states[i])==0); ++n;
        assert(motion_retained_receipt(11,20,42,20,fps,s,states[i])==0); ++n;
        assert(motion_retained_receipt(0,20,fps,20,fps,s,states[i])==0); ++n;
    }
    printf("PASS_MOTION_NATIVE_RECEIPT %d NOT_LIBMPV_OR_GPU_RUNTIME\n",n);
}
