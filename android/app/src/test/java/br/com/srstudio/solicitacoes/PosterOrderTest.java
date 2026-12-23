package br.com.srstudio.solicitacoes;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;

import java.util.List;

import static org.junit.Assert.*;

public class PosterOrderTest {
    private static final PosterOrder.MomentOf WHEN = new PosterOrder.MomentOf() {
        @Override public String server(String value) { return "loja " + value; }
        @Override public String local(long time) { return "aqui " + time; }
    };

    private static JSONArray receipts() throws Exception {
        return new JSONArray("[{'id':'A','status':'pending','time':5,'order':{'items':[{'copies':2},{'copies':3}]}},"
            .replace('\'', '"') + "{'id':'B','status':'delivered','time':9,'order':{'name':'Café'}},{'id':'C'}]".replace('\'', '"'));
    }

    @Test public void theStoreAnswersFirstAndNothingRepeats() throws Exception {
        JSONArray server = new JSONArray().put(new JSONObject().put("id", "a").put("name", "Terça Verde").put("status", "rejected")
            .put("note", " Preço errado ").put("products", 6).put("copies", 7).put("created_at", "2026-12-23")
            .put("names", new JSONArray().put("TOMATE").put("ALFACE")));
        List<PosterOrder> rows = PosterOrder.merge(server, receipts(), WHEN);
        assertEquals(2, rows.size());
        PosterOrder first = rows.get(0);
        assertTrue(first.live);
        assertEquals("Recusado", first.label());
        assertEquals(PosterOrder.BAD, first.mood());
        assertEquals("Preço errado", first.note);
        assertEquals("6 produtos · 7 cartazes\nTOMATE, ALFACE e mais 4", first.detail);
        assertEquals("loja 2026-12-23", first.moment);
        assertFalse(rows.get(1).live);
        assertEquals("Café", rows.get(1).name);
    }

    @Test public void withoutTheStoreTheReceiptsStay() throws Exception {
        List<PosterOrder> rows = PosterOrder.merge(null, receipts(), WHEN);
        assertEquals(2, rows.size());
        assertEquals("2 produto(s)", rows.get(0).name);
        assertEquals("5 cartaz(es)", rows.get(0).detail);
        assertEquals("aqui 9", rows.get(1).moment);
        assertTrue(PosterOrder.merge(null, null, WHEN).isEmpty());
    }

    @Test public void eachSituationHasItsWords() throws Exception {
        String[][] cases = {{"pending", "Na fila: o PC ainda não viu"}, {"delivered", "Chegou ao PC: falta aprovar"},
            {"approved", "Aprovado: falta imprimir"}, {"printing", "Imprimindo"}, {"sent", "Impresso"}};
        for (String[] item : cases) {
            JSONArray server = new JSONArray().put(new JSONObject().put("id", "x").put("status", item[0]).put("note", JSONObject.NULL));
            PosterOrder row = PosterOrder.merge(server, null, WHEN).get(0);
            assertEquals(item[1], row.label());
            assertEquals("", row.note);
            assertEquals("1 produto · 1 cartaz", row.detail);
        }
    }
}
