package com.vrmobilebridge.apps;

import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.drawable.BitmapDrawable;
import android.graphics.drawable.Drawable;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;

/** Lista os apps instalados que têm launcher, com ícone já rasterizado. */
public final class AppCatalog {

    public static class AppEntry {
        public final String label;
        public final String pkg;
        public final Bitmap icon;
        public final Intent launch;

        AppEntry(String label, String pkg, Bitmap icon, Intent launch) {
            this.label = label;
            this.pkg = pkg;
            this.icon = icon;
            this.launch = launch;
        }
    }

    private AppCatalog() {}

    public static List<AppEntry> load(Context ctx) {
        List<AppEntry> out = new ArrayList<>();
        PackageManager pm = ctx.getPackageManager();
        Intent main = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);

        List<ResolveInfo> infos = pm.queryIntentActivities(main, 0);
        for (ResolveInfo ri : infos) {
            try {
                String pkg = ri.activityInfo.packageName;
                CharSequence labelCs = ri.loadLabel(pm);
                String label = labelCs == null ? pkg : labelCs.toString();

                Bitmap icon = null;
                Drawable d = ri.loadIcon(pm);
                if (d != null) {
                    Bitmap raw;
                    if (d instanceof BitmapDrawable) {
                        raw = ((BitmapDrawable) d).getBitmap();
                    } else {
                        int size = 96;
                        raw = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888);
                        Canvas c = new Canvas(raw);
                        d.setBounds(0, 0, size, size);
                        d.draw(c);
                    }
                    icon = Bitmap.createScaledBitmap(raw, 96, 96, true);
                }

                Intent launch = new Intent(Intent.ACTION_MAIN)
                        .addCategory(Intent.CATEGORY_LAUNCHER)
                        .setClassName(ri.activityInfo.packageName, ri.activityInfo.name)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);

                out.add(new AppEntry(label, pkg, icon, launch));
            } catch (Exception ignored) {
            }
        }

        Collections.sort(out, Comparator.comparing(a -> a.label.toLowerCase()));
        return out;
    }
}
