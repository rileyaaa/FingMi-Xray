/* Disposable public CPU capability diagnostic; no Go, networking or product code. */
#include <jni.h>
#include <stdint.h>
#include <sys/auxv.h>
#include <fcntl.h>
#include <unistd.h>
JNIEXPORT jlong JNICALL Java_org_fingmi_tv598registercontrol_RegisterControl_probe(JNIEnv *env,jclass cls,jint mode) {
    (void)env;(void)cls;
    if(mode==0)return 42;
    if(mode==1)return (jlong)getauxval(AT_HWCAP);
    if(mode==4) {
        /* Read only this process's capability entry. Do not record pointer,
           random-data, executable-path or other aux-vector values. */
        int fd=open("/proc/self/auxv",O_RDONLY|O_CLOEXEC);
        if(fd<0)return -1;
        unsigned long pair[2];jlong result=-1;
        for(int i=0;i<64;i++) {
            if(read(fd,pair,sizeof(pair))!=(ssize_t)sizeof(pair)||pair[0]==AT_NULL)break;
            if(pair[0]==AT_HWCAP){result=(jlong)pair[1];break;}
        }
        close(fd);return result;
    }
#if defined(__aarch64__)
    uint64_t value;
    if(mode==2||mode==5){__asm__ volatile("mrs %0, midr_el1":"=r"(value));return (jlong)value;}
    if(mode==3||mode==6){__asm__ volatile("mrs %0, id_aa64isar0_el1":"=r"(value));return (jlong)value;}
#endif
    return -1;
}
