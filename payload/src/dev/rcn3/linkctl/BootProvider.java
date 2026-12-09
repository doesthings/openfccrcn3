package dev.rcn3.linkctl;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.net.Uri;

/**
 * Entry point.  The host application creates this provider during startup,
 * which gives the module a process to work in without changing the host's
 * application class.
 */
public final class BootProvider extends ContentProvider {

    public static final String AUTHORITY = "dev.rcn3.linkctl.bootstrap";

    @Override
    public boolean onCreate() {
        try {
            LinkControl.start(getContext());
        } catch (Throwable ignored) {
        }
        return true;
    }

    @Override
    public Cursor query(Uri uri, String[] projection, String selection,
                        String[] selectionArgs, String sortOrder) {
        return null;
    }

    @Override
    public String getType(Uri uri) {
        return null;
    }

    @Override
    public Uri insert(Uri uri, ContentValues values) {
        return null;
    }

    @Override
    public int delete(Uri uri, String selection, String[] selectionArgs) {
        return 0;
    }

    @Override
    public int update(Uri uri, ContentValues values, String selection, String[] selectionArgs) {
        return 0;
    }
}
