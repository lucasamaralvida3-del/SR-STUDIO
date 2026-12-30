package br.com.srstudio.solicitacoes;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.zip.ZipInputStream;

import static org.junit.Assert.*;

public class ListBoardTest {
    private static final String ID = "80000000-0000-0000-0000-000000000001", LIST = "a1b2c3d4e5f6";

    private static JSONObject options(String state) throws Exception {
        JSONObject line = new JSONObject().put("id", "l1").put("name", "CAMPARI 998ML").put("unit", "KG").put("retail", "59,90").put("last", "49,90").put("last_club", "47,90").put("promo", "48,90").put("note", "margem baixa");
        return new JSONObject().put("montador", 1).put("campaigns", new JSONArray()).put("campaigns_list", new JSONArray().put(new JSONObject().put("id", "fds").put("name", "Fim de Semana")))
            .put("lists", new JSONArray().put(new JSONObject().put("id", LIST).put("name", "Fim de Semana").put("days", "31/12 a 01/01").put("state", state).put("mark", "abc").put("approved", "Ana, 29/12 às 20:10")
                .put("lines", new JSONArray().put(line))).put(new JSONObject().put("id", "../x")))
            .put("swap", new JSONArray().put(new JSONObject().put("name", "TOMATE").put("price", "7,98").put("before", "6,98"))).put("ended", new JSONArray().put("ARROZ"));
    }

    private static List<StudioJob> jobs(String status, String message) throws Exception {
        return StudioJob.parse(new JSONObject().put("jobs", new JSONArray().put(new JSONObject().put("id", ID).put("title", "Lista: 3 produtos").put("status", status).put("message", message).put("mine", true))));
    }

    @Test public void readsWhatThePcShows() throws Exception {
        ListBoard board = new ListBoard(options("aprovada"));
        assertTrue(board.ready);
        assertEquals(1, board.promos.size());
        ListBoard.Promo one = board.promo(LIST);
        assertEquals("Fim de Semana · 31/12 a 01/01", one.title());
        assertEquals("Aprovada por Ana, 29/12 às 20:10", one.label());
        assertEquals("Venda 59,90 o kg · última 49,90 · Clube 47,90", one.items.get(0).about());
        assertEquals("7,98", board.swaps.get(0).price);
        assertEquals("ARROZ", board.ended.get(0));
        assertFalse(new ListBoard(new JSONObject()).ready);
        assertNull(board.promo("nada"));
    }

    @Test public void ordersFitTheServer() throws Exception {
        JSONObject order = ListBoard.order(ID, "precos", "Preços de Fim de Semana", LIST, "", "", 900);
        JSONObject params = order.getJSONObject("params");
        assertEquals("sr:precos", params.getString("campaign_id"));
        assertEquals(LIST, params.getString("note"));
        assertEquals("original", params.getString("model"));
        assertEquals(StudioJob.XLSX, order.getJSONObject("file").getString("type"));
        JSONObject photo = ListBoard.notebook(ID, "Caderno: folha 1", LIST, "", 10);
        assertEquals("photo", photo.getString("kind"));
        assertEquals("SR:CADERNO:" + LIST, photo.getJSONObject("params").getString("code"));
        assertTrue(photo.getJSONObject("params").getString("code").length() <= 30);
    }

    @Test public void thePartsAndTheLastBeersComeFromThePc() throws Exception {
        JSONObject monday = new JSONObject().put("id", "segunda").put("name", "Segunda da Limpeza").put("tag", "00").put("parts", new JSONArray()
            .put(new JSONObject().put("id", "limpeza").put("name", "Limpeza").put("tag", "00")).put(new JSONObject().put("id", "cervejas").put("name", "Cervejas").put("tag", "02")));
        JSONObject given = options("preco").put("campaigns_list", new JSONArray().put(monday).put(new JSONObject().put("id", "terca").put("name", "Terça Verde").put("tag", "10")))
            .put("beers", new JSONObject().put("where", "Fim de Semana, 25/12 a 27/12").put("rows", new JSONArray().put(new JSONObject().put("code", "7896045506934").put("name", "CERVEJA AMSTEL").put("promo", "3,58").put("club", "3,58").put("limit", "6CX")).put(new JSONObject().put("name", "SEM CÓDIGO"))));
        ListBoard board = new ListBoard(given);
        assertTrue(board.parts);
        assertEquals("02", board.campaign("segunda").tagOf("cervejas"));
        assertEquals("Cervejas", board.campaign("segunda").nameOf("cervejas"));
        assertEquals("10", board.campaign("terca").tagOf(""));
        assertNull(board.campaign("nada"));
        assertEquals(1, board.beers.size());
        assertEquals("6CX", board.beers.get(0).limit);
        assertEquals("Fim de Semana, 25/12 a 27/12", board.beersFrom);
        String code = ListBoard.notebook(ID, "Caderno: folha 1 (Cervejas)", LIST, "02", 10).getJSONObject("params").getString("code");
        assertEquals("SR:CADERNO:" + LIST + ":02", code);
        assertTrue(code.length() <= 30);
        ListBoard old = new ListBoard(options("preco"));  // PC na Beta 2.0
        assertFalse(old.parts);
        assertTrue(old.beers.isEmpty());
        assertEquals("Fim de Semana", old.campaigns.get(0).name);
    }

    @Test public void pricesAreTheOnesTyped() {
        assertEquals("12,90", ListBoard.price("12.9"));
        assertEquals("1299,90", ListBoard.price("R$ 1.299,90"));
        assertEquals("", ListBoard.price("  "));
        assertThrows(IllegalArgumentException.class, () -> ListBoard.price("abc"));
    }

    @Test public void theSheetIsRealExcel() throws Exception {
        List<String[]> rows = new ArrayList<>(Arrays.asList(new String[] {"789", "12,90"}, new String[] {"Café <500 g> & \u0001cia", ""}));
        byte[] data = ListSheet.write(rows);
        assertTrue(StudioJob.looksLikeSheet(data));
        String sheet = "";
        try (ZipInputStream zip = new ZipInputStream(new ByteArrayInputStream(data))) {
            for (java.util.zip.ZipEntry entry = zip.getNextEntry(); entry != null; entry = zip.getNextEntry()) {
                ByteArrayOutputStream output = new ByteArrayOutputStream();
                int one;
                while ((one = zip.read()) != -1) output.write(one);
                if (entry.getName().endsWith("sheet1.xml")) sheet = new String(output.toByteArray(), StandardCharsets.UTF_8);
            }
        }
        assertTrue(sheet.contains("<c r=\"B1\" t=\"inlineStr\"><is><t xml:space=\"preserve\">12,90</t>"));
        assertTrue(sheet.contains("Café &lt;500 g&gt; &amp; cia"));
    }

    @Test public void warnsOnceAndOnlyWhoCanAct() throws Exception {
        JSONObject seen = new JSONObject();
        assertTrue(ListBoard.news(new ListBoard(options("preco")), jobs("queued", ""), seen, true, true).isEmpty());  // a primeira vez só anota
        List<String> found = ListBoard.news(new ListBoard(options("aprovar")), jobs("done", "3 produtos no Montador."), seen, true, true);
        assertEquals(Arrays.asList("Lista: 3 produtos: 3 produtos no Montador.", "Fim de Semana · 31/12 a 01/01: pronta para aprovar."), found);
        assertTrue(ListBoard.news(new ListBoard(options("aprovar")), jobs("done", "3 produtos no Montador."), seen, true, true).isEmpty());
        assertTrue(ListBoard.news(new ListBoard(options("preco")), jobs("done", ""), seen, false, true).isEmpty());
        assertEquals(1, ListBoard.news(new ListBoard(options("aprovada")), jobs("done", ""), seen, true, false).size());
    }
}
