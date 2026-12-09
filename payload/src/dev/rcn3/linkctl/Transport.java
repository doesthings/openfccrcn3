package dev.rcn3.linkctl;

/**
 * Link endpoints used by the module.
 */
public final class Transport {

    /** Loopback port the flight application listens on, when present. */
    public static final int PORT = 40009;
    public static final String HOST = "127.0.0.1";

    /** Abstract socket used by builds without the loopback port. */
    public static final String ABSTRACT = "/duss/mb/0x205";

    private Transport() {
    }
}
