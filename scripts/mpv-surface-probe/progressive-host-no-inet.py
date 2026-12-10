# Test-only host launcher. It denies IPv4, IPv6 and packet sockets, verifies
# the rule in this process, and passes it across exec to the JVM and its threads.
import ctypes as c, errno, os, socket, sys
class Compare(c.Structure):
    _fields_ = [('arg',c.c_uint),('op',c.c_int),('datum_a',c.c_uint64),('datum_b',c.c_uint64)]
s=c.CDLL('libseccomp.so.2',use_errno=True)
s.seccomp_init.argtypes=[c.c_uint32];s.seccomp_init.restype=c.c_void_p
s.seccomp_syscall_resolve_name.argtypes=[c.c_char_p];s.seccomp_syscall_resolve_name.restype=c.c_int
s.seccomp_rule_add_array.argtypes=[c.c_void_p,c.c_uint32,c.c_int,c.c_uint,c.POINTER(Compare)];s.seccomp_rule_add_array.restype=c.c_int
s.seccomp_load.argtypes=[c.c_void_p];s.seccomp_load.restype=c.c_int
s.seccomp_release.argtypes=[c.c_void_p]
ctx=s.seccomp_init(0x7fff0000); assert ctx
sock=s.seccomp_syscall_resolve_name(b'socket'); assert sock >= 0
for family in (socket.AF_INET,socket.AF_INET6,socket.AF_PACKET):
    rc=s.seccomp_rule_add_array(ctx,0x00050000 | errno.EAFNOSUPPORT,sock,1,c.byref(Compare(0,4,family,0)))
    assert rc==0,rc
assert s.seccomp_load(ctx)==0
s.seccomp_release(ctx)
for family in (socket.AF_INET,socket.AF_INET6,socket.AF_PACKET):
    try:
        socket.socket(family,socket.SOCK_STREAM).close()
    except OSError as e:
        assert e.errno==errno.EAFNOSUPPORT
    else:
        raise RuntimeError('Test sockets were not blocked')
os.execv(sys.argv[1],sys.argv[1:])
