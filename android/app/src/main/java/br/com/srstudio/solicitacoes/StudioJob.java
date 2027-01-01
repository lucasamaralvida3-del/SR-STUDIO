package br.com.srstudio.solicitacoes;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** Um pedido que o PC da loja faz: encarte da planilha ou foto de produto. Sem dependência do Android, para poder ser testado. */
final class StudioJob {
    static final String XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
    static final String XLSM = "application/vnd.ms-excel.sheet.macroenabled.12";
    static final long MAX_FILE = 15L * 1024 * 1024;

    final String id, kind, title, status, message, who, createdAt, flyerId;
    final boolean mine;

    private StudioJob(JSONObject row) {
        id = row.optString("id");
        kind = row.optString("kind");
        title = row.optString("title");
        status = row.optString("status");
        message = row.isNull("message") ? "" : row.optString("message");
        who = row.optString("display_name");
        createdAt = row.optString("created_at");
        mine = row.optBoolean("mine");
        flyerId = row.isNull("flyer_id") ? "" : row.optString("flyer_id");
    }

    static List<StudioJob> parse(JSONObject answer) {
        List<StudioJob> found = new ArrayList<>();
        JSONArray rows = answer.optJSONArray("jobs");
        for (int i = 0; rows != null && i < rows.length(); i++) {
            JSONObject row = rows.optJSONObject(i);
            if (row != null && row.optString("id").length() == 36) found.add(new StudioJob(row));
        }
        return found;
    }

    boolean waiting() { return "queued".equals(status) || "working".equals(status) || "sending".equals(status); }

    String label() {
        switch (status) {
            case "queued": return "Na fila";
            case "working": return "O PC está fazendo";
            case "done": return "Pronto";
            case "failed": return "Não deu certo";
            case "canceled": return "Cancelado";
            default: return "Enviando";
        }
    }

    /** O tipo certo da planilha pelo nome, ou nulo se não for Excel atual. */
    static String sheetType(String name) {
        String low = name.toLowerCase(Locale.ROOT).trim();
        return low.endsWith(".xlsx") ? XLSX : low.endsWith(".xlsm") ? XLSM : null;
    }

    /** Planilha de verdade é um ZIP; arquivo renomeado ou .xls antigo não é. */
    static boolean looksLikeSheet(byte[] data) { return data.length > 4 && data[0] == 'P' && data[1] == 'K' && data[2] == 3 && data[3] == 4; }

    /** "Terça_Verde SANJU 15-12.xlsx" vira "Terça Verde SANJU 15-12". */
    static String titleFrom(String fileName) {
        return clean(fileName.replaceAll("\\.[A-Za-z]{3,4}$", "").replace('_', ' '), 100);
    }

    /** Uma linha só, sem caracteres invisíveis e no tamanho que o servidor aceita. */
    static String clean(String value, int length) {
        String plain = value.replaceAll("[\\p{C}\\p{Zl}\\p{Zp}]+", " ").replaceAll("\\s+", " ").trim();
        return plain.length() > length ? plain.substring(0, length).trim() : plain;
    }

    static JSONObject flyer(String id, String title, String campaign, String city, String date, String model, String note, String fileName, String type, long size) throws Exception {
        JSONObject params = new JSONObject().put("campaign_id", campaign.isEmpty() ? "auto" : campaign).put("city", city).put("date", clean(date, 60))
            .put("model", model.isEmpty() ? "original" : model).put("note", note);
        return body(id, "flyer", title, params, fileName, type, size);
    }

    /** O que o servidor aceita no recado do pedido. */
    static final int NOTE = 200;

    /** Individuais, destaques e categorias, no formato que o PC entende ({@code phone_choices.py}). */
    static String note(boolean byCategory, boolean bestAlone, List<SheetRows.Row> alone, List<SheetRows.Row> front) {
        StringBuilder made = new StringBuilder("v1");
        if (byCategory) made.append(";c1");
        if (bestAlone) made.append(";i=auto");
        else list(made, ";i=", alone);
        list(made, ";d=", front);
        return made.toString();
    }

    private static void list(StringBuilder made, String key, List<SheetRows.Row> rows) {
        for (int i = 0; i < rows.size(); i++) made.append(i == 0 ? key : ",").append(rows.get(i).number).append(SheetRows.mark(rows.get(i).name));
    }

    static JSONObject photo(String id, String product, String code, boolean white, long size) throws Exception {
        JSONObject params = new JSONObject().put("name", clean(product, 120)).put("code", clean(code, 30)).put("white", white);
        return body(id, "photo", product, params, "foto.jpg", "image/jpeg", size);
    }

    private static JSONObject body(String id, String kind, String title, JSONObject params, String name, String type, long size) throws Exception {
        return new JSONObject().put("id", id).put("kind", kind).put("title", clean(title, 120)).put("params", params)
            .put("file", new JSONObject().put("name", clean(name, 120)).put("type", type).put("size", size));
    }

    /** O que dizer sobre o PC, com a hora em que ele respondeu pela última vez. */
    static String pc(boolean online, String seen) {
        if (online) return "PC ligado: o pedido começa na hora.";
        return (seen.isEmpty() ? "O PC ainda não respondeu." : "PC desligado desde " + seen + ".") + " O pedido espera e começa quando o SR Studio for aberto.";
    }
}
