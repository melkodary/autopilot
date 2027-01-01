"""Whether a connection to the page comes from a program of the user who runs it. The port is open to every user of this Mac,
and without this, any of them could queue a task that runs as the owner.

macOS only tells a program about the connections of its own user. So one that it doesn't know is somebody else's.
"""
import ctypes
import os
import socket
import struct
import sys

# From libproc.h and sys/proc_info.h
PROC_UID_ONLY, PROC_PIDLISTFDS, PROC_PIDFDSOCKETINFO = 4, 1, 3
SOCKET, TCP = 2, 2  # the kind of an open file, and of a socket
KIND, ENDS = 256, 264  # where a socket's kind is in what is told of it, and its two ports with their addresses
HERE = socket.inet_aton("127.0.0.1")


def on_mac(theirs, ours, user):
    lib = ctypes.CDLL("/usr/lib/libproc.dylib")
    pids, files, about = (ctypes.c_int * 20_000)(), ctypes.create_string_buffer(8 * 20_000), ctypes.create_string_buffer(1024)
    for pid in pids[:max(0, lib.proc_listpids(PROC_UID_ONLY, user, pids, ctypes.sizeof(pids))) // 4]:
        size = lib.proc_pidinfo(pid, PROC_PIDLISTFDS, ctypes.c_uint64(0), files, len(files))
        for file, kind in struct.iter_unpack("iI", files.raw[:max(0, size) // 8 * 8]):
            if kind == SOCKET and lib.proc_pidfdinfo(pid, file, PROC_PIDFDSOCKETINFO, about, len(about)) > 0:
                far, near, far_address, near_address = struct.unpack_from("!H2xH38x4s12x4s", about, ENDS)
                # Also the addresses: anybody can take a port that the owner uses on another one.
                if struct.unpack_from("i", about, KIND)[0] == TCP and (near, far, near_address, far_address) == (theirs, ours, HERE, HERE):
                    return True
    return False


def on_linux(theirs, ours, user):
    with open("/proc/net/tcp") as rows:
        found = [row.split() for row in rows][1:]
    here = f"{int.from_bytes(HERE, sys.byteorder):08X}"
    return any(row[1:3] == [f"{here}:{theirs:04X}", f"{here}:{ours:04X}"] and int(row[7]) == user for row in found)


def is_mine(theirs, ours, user=None):
    """Whether this user, or the one who runs this, has a connection from the port `theirs` to the port `ours`, both on 127.0.0.1."""
    user = os.getuid() if user is None else user
    return (on_mac if sys.platform == "darwin" else on_linux)(theirs, ours, user)
