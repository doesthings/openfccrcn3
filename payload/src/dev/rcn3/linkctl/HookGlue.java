package dev.rcn3.linkctl;

/**
 * Bridge to the native link hook.  Loading this class loads the library,
 * whose constructor installs the hook on the SDK write function.
 *
 * Every method is fail-safe: without the target library or without live
 * link traffic they return a negative status instead of throwing.
 */
public final class HookGlue {

    public static final HookGlue INSTANCE = new HookGlue();

    static {
        try {
            System.loadLibrary("linkctl_hook");
        } catch (Throwable ignored) {
        }
    }

    private HookGlue() {
    }

    /** 1 once the hook is installed and has seen link traffic, else 0. */
    public native int nativeReady();

    /** Arm the region burst. 0 = armed, -1 = not installed, -10 = no live traffic. */
    public native int nativeApplyRegion(boolean worldwide);

    /** One LED frame burst. Same status convention as above. */
    public native int nativeLed(boolean on);
}
