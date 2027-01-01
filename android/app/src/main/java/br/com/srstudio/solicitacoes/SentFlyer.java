package br.com.srstudio.solicitacoes;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;

/** A planilha e as escolhas de um encarte mandado, guardadas neste aparelho para montar de novo depois de pôr as fotos que faltavam. */
final class SentFlyer {
    private static final int KEEP = 6;
    final JSONObject body;
    final byte[] sheet;
    /** Produtos com a foto já mandada. */
    final JSONArray photos;
    private final File folder;

    private SentFlyer(File folder, JSONObject body, byte[] sheet, JSONArray photos) { this.folder = folder; this.body = body; this.sheet = sheet; this.photos = photos; }

    static void keep(File home, JSONObject body, byte[] sheet) {
        try {
            File folder = new File(home(home), body.getString("id"));
            if (!folder.isDirectory() && !folder.mkdirs()) return;
            write(new File(folder, "planilha"), sheet);
            write(new File(folder, "pedido"), body.toString().getBytes(StandardCharsets.UTF_8));
            File[] all = home(home).listFiles();
            if (all == null || all.length <= KEEP) return;
            Arrays.sort(all, (one, two) -> Long.compare(two.lastModified(), one.lastModified()));
            for (int i = KEEP; i < all.length; i++) drop(all[i]);
        } catch (Exception full) { /* sem espaço: só não dá para montar de novo com um toque */ }
    }

    /** Nulo quando o pedido saiu de outro aparelho ou já é antigo. */
    static SentFlyer open(File home, String id) {
        if (!id.matches("[0-9a-fA-F-]{36}")) return null;
        File folder = new File(home(home), id), sent = new File(folder, "fotos");
        try {
            JSONArray photos = sent.isFile() ? new JSONArray(new String(read(sent), StandardCharsets.UTF_8)) : new JSONArray();
            return new SentFlyer(folder, new JSONObject(new String(read(new File(folder, "pedido")), StandardCharsets.UTF_8)), read(new File(folder, "planilha")), photos);
        } catch (Exception gone) { return null; }
    }

    static void forget(File home) {
        File[] all = home(home).listFiles();
        if (all != null) for (File one : all) drop(one);
    }

    boolean has(String product) {
        for (int i = 0; i < photos.length(); i++) if (product.equals(photos.optString(i))) return true;
        return false;
    }

    void sent(String product) {
        if (has(product)) return;
        photos.put(product);
        try { write(new File(folder, "fotos"), photos.toString().getBytes(StandardCharsets.UTF_8)); } catch (IOException full) { /* some só a marca */ }
    }

    private static File home(File files) { return new File(files, "encartes-mandados"); }

    private static void drop(File folder) {
        File[] parts = folder.listFiles();
        if (parts != null) for (File part : parts) part.delete();
        folder.delete();
    }

    private static void write(File target, byte[] data) throws IOException { try (OutputStream output = new FileOutputStream(target)) { output.write(data); } }

    private static byte[] read(File source) throws IOException {
        byte[] data = new byte[(int) source.length()];
        try (InputStream input = new FileInputStream(source)) { for (int at = 0, count; at < data.length && (count = input.read(data, at, data.length - at)) > 0; at += count) { } }
        return data;
    }
}
