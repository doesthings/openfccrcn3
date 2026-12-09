package dev.rcn3.linkctl;

import android.content.Context;

import java.util.ArrayList;
import java.util.List;

/**
 * Builds the ordered list of write channels to try for one burst.
 *
 * Order: the accessory handle the host already opened, a duplicated handle on
 * that same accessory, then the local link service.  A channel that fails to
 * deliver any frame is skipped in favour of the next one.
 */
final class Channels {

    private Channels() {
    }

    static List<Channel> candidates(Context context) {
        List<Channel> list = new ArrayList<Channel>(3);
        Channel aoa = AoaChannel.open(context);
        if (aoa != null) {
            list.add(aoa);
        }
        Channel fd = FdChannel.open();
        if (fd != null) {
            list.add(fd);
        }
        Channel ipc = IpcChannel.open();
        if (ipc != null) {
            list.add(ipc);
        }
        return list;
    }
}
