package br.com.srstudio.solicitacoes;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** Um pedido de cartaz como a loja o vê agora. Sem dependência do Android, para poder ser testado. */
final class PosterOrder {
    static final int WAITING = 0, GOOD = 1, BAD = 2;

    final String id, name, detail, status, note, moment;
    /** Falso: só o aparelho sabe do pedido; a situação é a da última resposta. */
    final boolean live;

    private PosterOrder(String id, String name, String detail, String status, String note, String moment, boolean live) {
        this.id = id;
        this.name = name;
        this.detail = detail;
        this.status = status;
        this.note = note;
        this.moment = moment;
        this.live = live;
    }

    /** Os da loja primeiro; depois os guardados no aparelho que o servidor não devolveu (de antes, ou de outra conta). */
    static List<PosterOrder> merge(JSONArray fromServer, JSONArray receipts, MomentOf momentOf) {
        List<PosterOrder> found = new ArrayList<>();
        Set<String> known = new HashSet<>();
        for (int i = 0; fromServer != null && i < fromServer.length(); i++) {
            JSONObject row = fromServer.optJSONObject(i);
            if (row == null || row.optString("id").isEmpty()) continue;
            known.add(row.optString("id").toLowerCase(java.util.Locale.ROOT));
            StringBuilder products = new StringBuilder();
            JSONArray names = row.optJSONArray("names");
            for (int n = 0; names != null && n < names.length(); n++) products.append(n == 0 ? "" : ", ").append(names.optString(n));
            int count = row.optInt("products", 1), copies = row.optInt("copies", 1);
            if (names != null && names.length() > 0 && count > names.length()) products.append(" e mais ").append(count - names.length());
            String amount = count + (count == 1 ? " produto · " : " produtos · ") + copies + (copies == 1 ? " cartaz" : " cartazes");
            found.add(new PosterOrder(row.optString("id"), row.optString("name", "Cartaz"),
                products.length() == 0 ? amount : amount + "\n" + products, row.optString("status"),
                row.isNull("note") ? "" : row.optString("note").trim(), momentOf.server(row.optString("created_at")), true));
        }
        for (int i = 0; receipts != null && i < receipts.length(); i++) {
            JSONObject row = receipts.optJSONObject(i);
            JSONObject order = row == null ? null : row.optJSONObject("order");
            if (order == null || known.contains(row.optString("id").toLowerCase(java.util.Locale.ROOT))) continue;
            JSONArray items = order.optJSONArray("items");
            int copies = 0;
            for (int n = 0; items != null && n < items.length(); n++) {
                JSONObject item = items.optJSONObject(n);
                if (item != null) copies += item.optInt("copies", 0);
            }
            found.add(new PosterOrder(row.optString("id"),
                items == null ? order.optString("name", "Pedido manual") : items.length() + " produto(s)",
                items == null ? "1 cartaz" : copies + " cartaz(es)", row.optString("status"), "",
                momentOf.local(row.optLong("time")), false));
        }
        return found;
    }

    interface MomentOf {
        String server(String value);
        String local(long milliseconds);
    }

    String label() {
        switch (status) {
            case "approved": return "Aprovado: falta imprimir";
            case "rejected": return "Recusado";
            case "printing": return "Imprimindo";
            case "sent": return "Impresso";
            case "delivered": return "Chegou ao PC: falta aprovar";
            default: return "Na fila: o PC ainda não viu";
        }
    }

    int mood() { return "rejected".equals(status) ? BAD : "sent".equals(status) || "approved".equals(status) ? GOOD : WAITING; }
}
