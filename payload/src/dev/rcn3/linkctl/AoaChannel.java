package dev.rcn3.linkctl;

import android.content.Context;
import android.hardware.usb.UsbAccessory;
import android.hardware.usb.UsbManager;
import android.os.ParcelFileDescriptor;
import android.util.Log;

import java.io.FileOutputStream;

/**
 * In-process USB accessory channel.  The host application already owns the
 * accessory; a second open from the same uid yields an independent write
 * handle.  Only writes are performed so no link traffic is consumed.
 */
final class AoaChannel implements Channel {

    private static final String TAG = "LinkCtl";
    private final UsbManager manager;
    private final UsbAccessory accessory;
    private ParcelFileDescriptor descriptor;
    private FileOutputStream output;

    private AoaChannel(UsbManager manager, UsbAccessory accessory) {
        this.manager = manager;
        this.accessory = accessory;
    }

    static AoaChannel open(Context context) {
        try {
            UsbManager manager = (UsbManager) context.getSystemService(Context.USB_SERVICE);
            if (manager == null) {
                return null;
            }
            UsbAccessory[] list = manager.getAccessoryList();
            if (list == null) {
                return null;
            }
            for (UsbAccessory accessory : list) {
                try {
                    ParcelFileDescriptor fd = manager.openAccessory(accessory);
                    if (fd == null) {
                        continue;
                    }
                    AoaChannel channel = new AoaChannel(manager, accessory);
                    channel.descriptor = fd;
                    channel.output = new FileOutputStream(fd.getFileDescriptor());
                    return channel;
                } catch (Throwable t) {
                    Log.w(TAG, "aoa open: " + t);
                }
            }
        } catch (Throwable t) {
            Log.w(TAG, "aoa manager: " + t);
        }
        return null;
    }

    @Override
    public String name() {
        String model = accessory.getModel();
        return "aoa:" + (model == null ? accessory.getManufacturer() : model);
    }

    @Override
    public boolean wraps() {
        return true;
    }

    @Override
    public boolean send(byte[] frame) {
        if (output == null) {
            return false;
        }
        try {
            output.write(RcLinkEnvelope.wrap(frame));
            output.flush();
            return true;
        } catch (Throwable t) {
            Log.w(TAG, "aoa write: " + t);
            return false;
        }
    }

    @Override
    public void close() {
        try {
            if (output != null) {
                output.close();
            }
        } catch (Throwable ignored) {
        }
        try {
            if (descriptor != null) {
                descriptor.close();
            }
        } catch (Throwable ignored) {
        }
        output = null;
        descriptor = null;
    }
}
