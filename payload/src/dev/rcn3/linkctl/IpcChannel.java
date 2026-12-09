package dev.rcn3.linkctl;

import android.net.LocalSocket;
import android.net.LocalSocketAddress;
import android.util.Log;

import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.Socket;

/**
 * Local link service channel: the flight application accepts DUML frames on
 * a loopback TCP port (and, on some builds, on an abstract socket).
 */
final class IpcChannel implements Channel {

    private static final String TAG = "LinkCtl";
    private static final int CONNECT_TIMEOUT_MS = 2000;

    private final Socket socket;
    private final LocalSocket local;
    private final OutputStream output;
    private final String name;

    private IpcChannel(Socket socket, LocalSocket local, OutputStream output, String name) {
        this.socket = socket;
        this.local = local;
        this.output = output;
        this.name = name;
    }

    static IpcChannel open() {
        IpcChannel tcp = openTcp();
        if (tcp != null) {
            return tcp;
        }
        return openAbstract();
    }

    private static IpcChannel openTcp() {
        Socket socket = new Socket();
        try {
            socket.setTcpNoDelay(true);
            socket.connect(new InetSocketAddress(Transport.HOST, Transport.PORT), CONNECT_TIMEOUT_MS);
            return new IpcChannel(socket, null, socket.getOutputStream(),
                    "tcp:" + Transport.HOST + ":" + Transport.PORT);
        } catch (Throwable t) {
            try {
                socket.close();
            } catch (Throwable ignored) {
            }
            return null;
        }
    }

    private static IpcChannel openAbstract() {
        if (android.os.Build.VERSION.SDK_INT < 29) {
            return null;
        }
        LocalSocket socket = new LocalSocket(LocalSocket.SOCKET_STREAM);
        try {
            socket.connect(new LocalSocketAddress(Transport.ABSTRACT, LocalSocketAddress.Namespace.ABSTRACT));
            return new IpcChannel(null, socket, socket.getOutputStream(), "unix:" + Transport.ABSTRACT);
        } catch (Throwable t) {
            try {
                socket.close();
            } catch (Throwable ignored) {
            }
            return null;
        }
    }

    @Override
    public String name() {
        return name;
    }

    @Override
    public boolean wraps() {
        return false;
    }

    @Override
    public boolean send(byte[] frame) {
        try {
            output.write(frame);
            output.flush();
            return true;
        } catch (Throwable t) {
            Log.w(TAG, "ipc write: " + t);
            return false;
        }
    }

    @Override
    public void close() {
        try {
            output.close();
        } catch (Throwable ignored) {
        }
        try {
            if (socket != null) {
                socket.close();
            }
        } catch (Throwable ignored) {
        }
        try {
            if (local != null) {
                local.close();
            }
        } catch (Throwable ignored) {
        }
    }
}
