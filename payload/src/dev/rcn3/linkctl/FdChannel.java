package dev.rcn3.linkctl;

import android.os.ParcelFileDescriptor;
import android.system.Os;
import android.util.Log;

import java.io.File;

/**
 * Write path that reuses an accessory descriptor the host application has
 * already opened.  Nothing is read from the descriptor, so the host keeps
 * receiving the link stream undisturbed.
 */
final class FdChannel implements Channel {

    private static final String TAG = "LinkCtl";
    private static final String[] MARKERS = {"usb_accessory", "usb_accessory0", "/dev/usb"};

    private final ParcelFileDescriptor pfd;
    private final String name;

    private FdChannel(ParcelFileDescriptor pfd, String name) {
        this.pfd = pfd;
        this.name = name;
    }

    static FdChannel open() {
        String[] entries = new File("/proc/self/fd").list();
        if (entries == null) {
            return null;
        }
        for (String entry : entries) {
            try {
                String target = Os.readlink("/proc/self/fd/" + entry);
                if (target == null) {
                    continue;
                }
                String lower = target.toLowerCase();
                for (String marker : MARKERS) {
                    if (lower.contains(marker)) {
                        int fd = Integer.parseInt(entry);
                        if (fd > 2) {
                            java.io.FileDescriptor raw = new java.io.FileDescriptor();
                            try {
                                java.lang.reflect.Method m = java.io.FileDescriptor.class.getDeclaredMethod("setInt$", int.class);
                                m.setAccessible(true);
                                m.invoke(raw, fd);
                            } catch (Throwable ignored) {
                                continue;
                            }
                            ParcelFileDescriptor pfd = ParcelFileDescriptor.fromFd(fd);
                            return new FdChannel(pfd, "fd:" + target);
                        }
                    }
                }
            } catch (Throwable ignored) {
            }
        }
        return null;
    }

    @Override
    public String name() {
        return name;
    }

    @Override
    public boolean wraps() {
        return true;
    }

    @Override
    public boolean send(byte[] frame) {
        byte[] packet = RcLinkEnvelope.wrap(frame);
        try {
            int written = 0;
            while (written < packet.length) {
                int n = Os.write(pfd.getFileDescriptor(), packet, written, packet.length - written);
                if (n <= 0) {
                    return false;
                }
                written += n;
            }
            return true;
        } catch (Throwable t) {
            Log.w(TAG, "fd write: " + t);
            return false;
        }
    }

    @Override
    public void close() {
        // Only the duplicated descriptor is ours; the host's stays open.
        try {
            pfd.close();
        } catch (Throwable ignored) {
        }
    }
}
