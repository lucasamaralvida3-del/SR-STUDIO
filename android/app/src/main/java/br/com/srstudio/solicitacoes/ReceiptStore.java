package br.com.srstudio.solicitacoes;

import android.content.SharedPreferences;
import org.json.JSONArray;
import org.json.JSONObject;
import org.json.JSONException;

final class ReceiptStore {
    private static final String KEY = "mobile_receipts_v2";
    static JSONArray all(SharedPreferences prefs) {
        try { return new JSONArray(prefs.getString(KEY, "[]")); }
        catch (JSONException e) { return new JSONArray(); }
    }
    static int count(SharedPreferences prefs) { return all(prefs).length(); }
    static synchronized void record(SharedPreferences prefs, String destination, JSONObject order, String status) {
        try {
            JSONArray old = all(prefs), next = new JSONArray();
            String id = order.getString("id");
            JSONObject item = new JSONObject().put("id", id).put("destination", destination)
                .put("status", status).put("time", System.currentTimeMillis()).put("order", order);
            next.put(item);
            for (int i = 0; i < old.length() && next.length() < 250; i++) {
                JSONObject previous = old.optJSONObject(i);
                if (previous != null && !id.equals(previous.optString("id"))) next.put(previous);
            }
            prefs.edit().putString(KEY, next.toString()).commit();
        } catch (JSONException ignored) { }
    }
    static String label(String status) {
        switch (status) {
            case "approved": return "Aprovado na última confirmação";
            case "rejected": return "Recusado na última confirmação";
            case "sent": return "Enviado à impressão na última confirmação";
            case "printing": return "Processando impressão na última confirmação";
            case "delivered": return "Entregue ao PC";
            default: return "Recebido na fila";
        }
    }
}
