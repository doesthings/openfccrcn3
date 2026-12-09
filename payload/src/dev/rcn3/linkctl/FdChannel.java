package dev.rcn3.linkctl;

import android.system.Os;
import android.util.Log;

import java.io.File;
import java.io.FileDescriptor;

/**
 * Write path that reuses an accessory descriptor the host application has
 * already opened.
 *
 * The host descriptor is duplicated with Os.dup and only the duplicate is
 * ever closed, so the host's own descriptor stays open.  Nothing is read
 * from it, so the host keeps receiving the link stream undisturbed.
 */
final class FdChannel implements Channel {

    private static final String TAG = "LinkCtl";

    private final FileDescriptor fd;
    private final String name;

    private FdChannel(FileDescriptor fd, String name) {
        this.fd = fd;
        this.name = name;
    }

    private static boolean isAccessoryTarget(String target) {
        String lower = target.toLowerCase();
        return lower.endsWith("usb_accessory") || lower.endsWith("usb_accessory0");
    }

    private static FileDescriptor wrap(int number) {
        FileDescriptor descriptor = new FileDescriptor();
        try {
            java.lang.reflect.Method method =
                    FileDescriptor.class.getDeclaredMethod("setInt$", int.class);
            method.setAccessible(true);
            method.invoke(descriptor, number);
            return descriptor;
        } catch (Throwable ignored) {
            return null;
        }
    }

    static FdChannel open() {
        String[] entries = new File("/proc/self/fd").list();
        if (entries == null) {
            return null;
        }
        for (String entry : entries) {
            try {
                String target = Os.readlink("/proc/self/fd/" + entry);
                if (target == null || !isAccessoryTarget(target)) {
                    continue;
                }
                int number = Integer.parseInt(entry);
                if (number <= 2) {
                    continue;
                }
                FileDescriptor host = wrap(number);
                if (host == null) {
                    continue;
                }
                FileDescriptor duplicate = Os.dup(host);
                return new FdChannel(duplicate, "fd:" + target);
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
                int n = Os.write(fd, packet, written, packet.length - written);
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
        try {
            Os.close(fd);
        } catch (Throwable ignored) {
        }
    }
}
