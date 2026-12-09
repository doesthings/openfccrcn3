package dev.rcn3.linkctl;

/**
 * Offline frame checks.  The expected bytes below were produced by an
 * independent implementation of the wire format (see docs/VERIFY.md) and
 * are compared byte for byte.
 */
public final class FrameTest {

    private static int failures;

    private FrameTest() {
    }

    public static void main(String[] args) {
        check("fcc payload", Region.FCC, "41550000415500000100");
        check("ce payload", Region.CE, "44450000444500000100");

        Region.resetSequence(0x1000);
        byte[][] fcc = Region.burst(Region.FCC);
        check("fcc arm 1", fcc[0], "5510045682120010201058030100748d");
        check("fcc guard", fcc[1], "55100456821f0110200000000001a262");
        check("fcc region 1", fcc[2], "5517043882090210200730415500004155000001009704");
        check("fcc region 2", fcc[3], "551704388209031020073041550000415500000100bd4c");
        check("fcc arm 2", fcc[4], "5510045682120410201058030100aa9b");

        Region.resetSequence(0x1000);
        byte[][] ce = Region.burst(Region.CE);
        check("ce region 1", ce[2], "5517043882090210200730444500004445000001007fc7");
        check("ce region 2", ce[3], "551704388209031020073044450000444500000100558f");

        Region.resetSequence(0x1005);
        byte[][] boot = Region.bootstrap();
        check("bootstrap 1", boot[0], "55100456021f05104000000000013b51");
        check("bootstrap 2", boot[1], "551004560200061040000000000157b2");

        checkEnvelope("arm wrapped", fcc[0]);
        checkEnvelope("region wrapped", fcc[2]);

        expect("crc8 of header", Duml.crc8(new byte[]{0x55, 0x10, 0x04}, 3), 0x56);
        expect("crc8 of region header", Duml.crc8(new byte[]{0x55, 0x17, 0x04}, 3), 0x38);

        if (failures != 0) {
            System.out.println("FAILED: " + failures + " check(s)");
            System.exit(1);
        }
        System.out.println("all frame checks passed");
    }

    private static void check(String name, byte[] actual, String expectedHex) {
        String actualHex = hex(actual);
        if (!actualHex.equals(expectedHex)) {
            failures++;
            System.out.println("FAIL " + name + "\n  expected " + expectedHex + "\n  actual   " + actualHex);
        } else {
            System.out.println("ok   " + name);
        }
    }

    private static void expect(String name, int actual, int expected) {
        if (actual != expected) {
            failures++;
            System.out.println("FAIL " + name + " expected " + expected + " got " + actual);
        } else {
            System.out.println("ok   " + name);
        }
    }

    private static void checkEnvelope(String name, byte[] frame) {
        byte[] wrapped = RcLinkEnvelope.wrap(frame);
        boolean ok = wrapped.length == 512
                && (wrapped[0] & 0xFF) == 0x55
                && (wrapped[1] & 0xFF) == 0xCC
                && (wrapped[2] & 0xFF) == 0x49
                && (wrapped[3] & 0xFF) == 0x57
                && (wrapped[4] & 0xFF) == (frame.length & 0xFF)
                && (wrapped[5] & 0xFF) == ((frame.length >> 8) & 0xFF)
                && (wrapped[6] & 0xFF) == 0
                && (wrapped[7] & 0xFF) == 0;
        for (int i = 0; ok && i < frame.length; i++) {
            ok = wrapped[8 + i] == frame[i];
        }
        for (int i = 8 + frame.length; ok && i < wrapped.length; i++) {
            ok = wrapped[i] == 0;
        }
        if (!ok) {
            failures++;
            System.out.println("FAIL " + name);
        } else {
            System.out.println("ok   " + name);
        }
    }

    private static String hex(byte[] data) {
        StringBuilder out = new StringBuilder(data.length * 2);
        for (byte b : data) {
            out.append(String.format("%02x", b & 0xFF));
        }
        return out.toString();
    }
}
