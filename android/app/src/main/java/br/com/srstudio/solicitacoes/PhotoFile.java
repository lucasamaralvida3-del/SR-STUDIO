package br.com.srstudio.solicitacoes;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Matrix;
import android.media.ExifInterface;
import android.net.Uri;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;

/** Endireita e diminui uma foto para mandar pelo 4G sem perder a letra. */
final class PhotoFile {
    private PhotoFile() { }

    static byte[] shrink(Context context, Uri source, int size) throws Exception {
        File local = new File(context.getCacheDir(), "lista-original");
        try {
            try (InputStream input = context.getContentResolver().openInputStream(source); OutputStream output = new FileOutputStream(local)) {
                if (input == null) throw new java.io.IOException("Foto indisponível.");
                byte[] buffer = new byte[65536];
                int count;
                while ((count = input.read(buffer)) != -1) output.write(buffer, 0, count);
            }
            BitmapFactory.Options sizes = new BitmapFactory.Options();
            sizes.inJustDecodeBounds = true;
            BitmapFactory.decodeFile(local.getPath(), sizes);
            sizes.inSampleSize = 1;
            while (Math.max(sizes.outWidth, sizes.outHeight) / (sizes.inSampleSize * 2) >= size) sizes.inSampleSize *= 2;
            sizes.inJustDecodeBounds = false;
            Bitmap bitmap = BitmapFactory.decodeFile(local.getPath(), sizes);
            if (bitmap == null) throw new java.io.IOException("Não é uma foto.");
            int turn = new ExifInterface(local.getPath()).getAttributeInt(ExifInterface.TAG_ORIENTATION, 1);
            Matrix matrix = new Matrix();
            float scale = Math.min(1f, (float) size / Math.max(bitmap.getWidth(), bitmap.getHeight()));
            matrix.postScale(scale, scale);
            matrix.postRotate(turn == 6 ? 90 : turn == 3 ? 180 : turn == 8 ? 270 : 0);
            Bitmap small = Bitmap.createBitmap(bitmap, 0, 0, bitmap.getWidth(), bitmap.getHeight(), matrix, true);
            ByteArrayOutputStream output = new ByteArrayOutputStream();
            if (!small.compress(Bitmap.CompressFormat.JPEG, 88, output)) throw new java.io.IOException("Não consegui preparar a foto.");
            return output.toByteArray();
        } finally { local.delete(); }
    }
}
