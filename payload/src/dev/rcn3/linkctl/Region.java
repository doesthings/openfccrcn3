package dev.rcn3.linkctl;

import java.util.concurrent.atomic.AtomicInteger;

/**
 * The region write sequence for the RC link.
 *
 * Two region frames are bracketed by an "arm" frame on each side, and the
 * whole group is repeated.  Frames are fire-and-forget; the link service does
 * not answer them.
 */
public final class Region {

    /** "AU": FCC / worldwide region. */
    public static final byte[] FCC = {
            0x41, 0x55, 0x00, 0x00, 0x41, 0x55, 0x00, 0x00, 0x01, 0x00,
    };

    /** "DE": CE / Europe region. */
    public static final byte[] CE = {
            0x44, 0x45, 0x00, 0x00, 0x44, 0x45, 0x00, 0x00, 0x01, 0x00,
    };

    private static final int SENDER = 0x82;
    private static final int FLAGS = 0x20;
    private static final int VERSION = 1;

    private static final byte[] ARM_PAYLOAD = {0x03, 0x01, 0x00};
    private static final byte[] GUARD_PAYLOAD = {0x00, 0x00, 0x01};

    private static final AtomicInteger SEQUENCE =
            new AtomicInteger((((int) System.nanoTime()) & 0x0FFF) + 0x1000);

    private Region() {
    }

    public static int nextSequence() {
        return SEQUENCE.getAndIncrement() & 0xFFFF;
    }

    /** For tests only: makes the next generated sequence deterministic. */
    static void resetSequence(int value) {
        SEQUENCE.set(value & 0xFFFF);
    }

    private static byte[] build(int receiver, int cmdSet, int cmdId, byte[] payload) {
        return Duml.frame(SENDER, receiver, cmdSet, cmdId, payload, FLAGS, nextSequence(), VERSION);
    }

    /** Two frames that announce the client on a wrapped USB channel. */
    public static byte[][] bootstrap() {
        byte[] payload = {0x00, 0x00, 0x01};
        return new byte[][]{
                Duml.frame(0x02, 0x1F, 0x00, 0x00, payload, 0x40, nextSequence(), VERSION),
                Duml.frame(0x02, 0x00, 0x00, 0x00, payload, 0x40, nextSequence(), VERSION),
        };
    }

    /** Five frames: arm, guard, region, region, arm. */
    public static byte[][] burst(byte[] regionPayload) {
        byte[] armA = build(0x12, 0x10, 0x58, ARM_PAYLOAD);
        byte[] guard = build(0x1F, 0x00, 0x00, GUARD_PAYLOAD);
        byte[] regionA = build(0x09, 0x07, 0x30, regionPayload);
        byte[] regionB = build(0x09, 0x07, 0x30, regionPayload);
        byte[] armB = build(0x12, 0x10, 0x58, ARM_PAYLOAD);
        return new byte[][]{armA, guard, regionA, regionB, armB};
    }
}
