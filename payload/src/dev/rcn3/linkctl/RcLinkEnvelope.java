package dev.rcn3.linkctl;

/**
 * Envelope used by the in-process USB accessory channel.
 *
 * Each DUML frame travels inside a 512-byte record:
 *   0..1   magic 0x55 0xCC
 *   2..3   route
 *   4..7   inner length (little endian)
 *   8..    DUML frame, zero padded to 512 bytes
 */
public final class RcLinkEnvelope {

    public static final int PACKET = 512;

    private static final byte MAGIC_0 = 0x55;
    private static final byte MAGIC_1 = (byte) 0xCC;
    private static final byte ROUTE_0 = 0x49;
    private static final byte ROUTE_1 = 0x57;

    private RcLinkEnvelope() {
    }

    public static byte[] wrap(byte[] duml) {
        int n = Math.min(duml.length, PACKET - 8);
        byte[] out = new byte[PACKET];
        out[0] = MAGIC_0;
        out[1] = MAGIC_1;
        out[2] = ROUTE_0;
        out[3] = ROUTE_1;
        out[4] = (byte) (n & 0xFF);
        out[5] = (byte) ((n >> 8) & 0xFF);
        out[6] = (byte) ((n >> 16) & 0xFF);
        out[7] = (byte) ((n >> 24) & 0xFF);
        System.arraycopy(duml, 0, out, 8, n);
        return out;
    }
}
