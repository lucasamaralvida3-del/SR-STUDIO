package br.com.srstudio.solicitacoes;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** Um encarte recebido do PC. Sem dependência do Android, para poder ser testado. */
final class FlyerFiles {
    static final class Page {
        final String name, type, url;
        final long size;

        Page(String name, String type, String url, long size) {
            this.name = name; this.type = type; this.url = url; this.size = size;
        }
    }

    static final class Flyer {
        final String id, title, createdAt;
        final List<Page> pages;
        String status = "approved", author = "", note = "", decidedBy = "";
        boolean canDecide;

        Flyer(String id, String title, String createdAt, List<Page> pages) {
            this.id = id; this.title = title; this.createdAt = createdAt; this.pages = pages;
        }

        boolean approved() { return "approved".equals(status); }

        /** Por que ainda não dá para compartilhar, ou vazio. */
        String waiting() {
            if (approved()) return "";
            if ("returned".equals(status)) return "Devolvido" + (decidedBy.isEmpty() ? "" : " por " + decidedBy) + (note.isEmpty() ? "" : ": " + note);
            return canDecide ? "Esperando a sua aprovação" : "Esperando aprovação de um Gestor";
        }
    }

    static final long MAX_PAGE = 15L * 1024 * 1024;

    private FlyerFiles() { }

    static List<Flyer> parse(JSONObject answer, String host) throws Exception {
        List<Flyer> flyers = new ArrayList<>();
        JSONArray rows = answer.getJSONArray("flyers");
        for (int i = 0; i < rows.length() && i < 50; i++) {
            JSONObject row = rows.getJSONObject(i);
            String id = row.getString("id");
            if (!id.matches("[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")) continue;
            List<Page> pages = new ArrayList<>();
            JSONArray listed = row.getJSONArray("pages");
            for (int n = 0; n < listed.length() && n < 60; n++) {
                JSONObject page = listed.getJSONObject(n);
                String type = page.getString("type"), url = page.getString("url");
                long size = page.getLong("size");
                if (!("image/jpeg".equals(type) || "image/png".equals(type)) || size <= 0 || size > MAX_PAGE
                    || !url.startsWith(host + "/")) continue;
                pages.add(new Page(fileName(page.getString("name"), n + 1, type), type, url, size));
            }
            if (pages.isEmpty()) continue;
            Flyer flyer = new Flyer(id, row.getString("title"), row.optString("created_at"), pages);
            flyer.status = row.optString("status", "approved");
            flyer.author = row.optString("author");
            flyer.note = row.optString("note");
            flyer.decidedBy = row.optString("decided_by");
            flyer.canDecide = row.optBoolean("can_decide") && "pending".equals(flyer.status);
            flyers.add(flyer);
        }
        return flyers;
    }

    /** Nome seguro e numerado: o WhatsApp recebe as páginas na ordem do encarte. */
    static String fileName(String name, int number, String type) {
        String extension = "image/png".equals(type) ? ".png" : ".jpg";
        String clean = name.replaceAll("\\.(?i:jpe?g|png)$", "").replaceAll("[^\\p{L}\\p{N} ()_-]+", " ").replaceAll("\\s+", " ").trim();
        if (clean.length() > 60) clean = clean.substring(0, 60).trim();
        String prefix = String.format(Locale.ROOT, "%02d", number);
        if (clean.startsWith(prefix + " ")) clean = clean.substring(3).trim();
        return clean.isEmpty() ? prefix + extension : prefix + " " + clean + extension;
    }
}
