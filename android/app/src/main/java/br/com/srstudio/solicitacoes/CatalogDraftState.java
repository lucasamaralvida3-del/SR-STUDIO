package br.com.srstudio.solicitacoes;

import org.json.JSONException;
import org.json.JSONObject;

import java.util.HashMap;
import java.util.Iterator;
import java.util.Map;

/** A saved selection contains product IDs and copies, never cached prices. */
final class CatalogDraftState {
    final String campaign;
    final String search;
    final Map<String, String> copies;

    CatalogDraftState(String campaign, String search, Map<String, String> copies) {
        this.campaign = campaign;
        this.search = search;
        this.copies = copies;
    }

    JSONObject toJson() throws JSONException {
        JSONObject items = new JSONObject();
        for (Map.Entry<String, String> entry : copies.entrySet()) {
            items.put(entry.getKey(), new JSONObject().put("copies", entry.getValue()));
        }
        return new JSONObject().put("campaign", campaign).put("search", search)
            .put("selections", items);
    }

    static CatalogDraftState fromJson(String raw) throws JSONException {
        JSONObject saved = new JSONObject(raw);
        Map<String, String> copies = new HashMap<>();
        JSONObject items = saved.optJSONObject("selections");
        if (items != null) {
            for (Iterator<String> ids = items.keys(); ids.hasNext();) {
                String id = ids.next();
                JSONObject item = items.optJSONObject(id);
                if (item != null) copies.put(id, item.optString("copies", "1"));
            }
        }
        return new CatalogDraftState(saved.optString("campaign"), saved.optString("search"), copies);
    }
}
