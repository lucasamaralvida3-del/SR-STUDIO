package br.com.srstudio.solicitacoes;

import org.json.JSONObject;
import org.junit.Test;

import java.util.List;

import static org.junit.Assert.*;

public class StudioJobTest {
    private static final String ID = "80000000-0000-0000-0000-000000000001";

    @Test public void onlyCurrentExcelFilesGo() {
        assertEquals(StudioJob.XLSX, StudioJob.sheetType("Terça Verde.XLSX"));
        assertEquals(StudioJob.XLSM, StudioJob.sheetType("a.xlsm"));
        assertNull(StudioJob.sheetType("antiga.xls"));
        assertNull(StudioJob.sheetType(""));
        assertTrue(StudioJob.looksLikeSheet(new byte[] {'P', 'K', 3, 4, 0}));
        assertFalse(StudioJob.looksLikeSheet(new byte[] {(byte) 0xd0, (byte) 0xcf, 0x11, (byte) 0xe0, 0}));
        assertFalse(StudioJob.looksLikeSheet(new byte[0]));
    }

    @Test public void namesFitWhatTheServerAccepts() {
        assertEquals("OFERTA TERÇA VERDE SANJU 15-12-2026", StudioJob.titleFrom("OFERTA_TERÇA_VERDE_SANJU_15-12-2026.xlsx"));
        assertEquals("a b", StudioJob.clean(" a\n\u200b b ", 10));
        assertEquals(10, StudioJob.clean("abcdefghijklmnop", 10).length());
    }

    @Test public void requestsCarryTheChoices() throws Exception {
        JSONObject body = StudioJob.flyer(ID, "Terça Verde", "", "", "", "", "v1;c1", "a.xlsx", StudioJob.XLSX, 10);
        assertEquals("auto", body.getJSONObject("params").getString("campaign_id"));
        assertEquals("original", body.getJSONObject("params").getString("model"));
        assertEquals("v1;c1", body.getJSONObject("params").getString("note"));
        assertEquals(10, body.getJSONObject("file").getLong("size"));
        body = StudioJob.photo(ID, "Café 500 g", "789", false, 20);
        assertEquals("Café 500 g", body.getString("title"));
        assertFalse(body.getJSONObject("params").getBoolean("white"));
        assertEquals("image/jpeg", body.getJSONObject("file").getString("type"));
    }

    @Test public void queueIsReadable() throws Exception {
        List<StudioJob> jobs = StudioJob.parse(new JSONObject("{\"jobs\":[{\"id\":\"" + ID + "\",\"kind\":\"flyer\",\"title\":\"A\",\"status\":\"working\",\"message\":\"\",\"mine\":true},"
            + "{\"id\":\"x\"},{\"id\":\"" + ID + "\",\"status\":\"failed\",\"message\":\"Sem preço\"}]}"));
        assertEquals(2, jobs.size());
        assertTrue(jobs.get(0).waiting() && jobs.get(0).mine);
        assertEquals("O PC está fazendo", jobs.get(0).label());
        assertFalse(jobs.get(1).waiting());
        assertEquals("Não deu certo", jobs.get(1).label());
        assertTrue(StudioJob.parse(new JSONObject()).isEmpty());
        assertTrue(StudioJob.pc(true, "").contains("na hora"));
        assertTrue(StudioJob.pc(false, "17/12 18:00").contains("desde 17/12 18:00"));
    }

    @Test public void flyerSaysWhyItIsWaiting() throws Exception {
        String page = "\"pages\":[{\"name\":\"a\",\"type\":\"image/jpeg\",\"size\":1,\"url\":\"https://loja.test/a\"}]";
        List<FlyerFiles.Flyer> found = FlyerFiles.parse(new JSONObject("{\"flyers\":["
            + "{\"id\":\"" + ID + "\",\"title\":\"A\",\"status\":\"pending\",\"can_decide\":true," + page + "},"
            + "{\"id\":\"" + ID + "\",\"title\":\"B\",\"status\":\"returned\",\"decided_by\":\"Rui\",\"note\":\"Trocar foto\",\"can_decide\":true," + page + "},"
            + "{\"id\":\"" + ID + "\",\"title\":\"C\"," + page + "}]}"), "https://loja.test");
        assertTrue(found.get(0).canDecide && !found.get(0).approved());
        assertEquals("Devolvido por Rui: Trocar foto", found.get(1).waiting());
        assertFalse(found.get(1).canDecide);
        assertTrue(found.get(2).approved() && found.get(2).waiting().isEmpty());
    }
}
