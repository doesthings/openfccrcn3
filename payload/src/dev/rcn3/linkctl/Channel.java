package dev.rcn3.linkctl;

/**
 * A frame channel.  Channels either take raw DUML frames (the link service)
 * or wrapped records (the USB accessory stream).
 */
interface Channel {

    String name();

    boolean wraps();

    boolean send(byte[] frame);

    void close();
}
