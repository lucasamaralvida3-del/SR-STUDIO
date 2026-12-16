package br.com.srstudio.solicitacoes;

import org.json.JSONObject;
import org.junit.Test;

import java.util.List;

import static org.junit.Assert.assertEquals;

public final class FlyerFilesTest {
    private static final String HOST = "https://loja.supabase.co";

    private static JSONObject answer(String pages) throws Exception {
        return new JSONObject("{\"flyers\":[{\"id\":\"10000000-0000-0000-0000-000000000001\",\"title\":\"Quinta Filé\",\"created_at\":\"2026-12-16T20:00:00Z\",\"pages\":[" + pages + "]}]}");
    }

    private static String page(String name, String type, long size, String url) {
        return "{\"name\":\"" + name + "\",\"type\":\"" + type + "\",\"size\":" + size + ",\"url\":\"" + url + "\"}";
    }

    @Test public void listsPagesInOrderWithSafeNames() throws Exception {
        List<FlyerFiles.Flyer> found = FlyerFiles.parse(answer(page("01 Quinta Filé 1.jpg", "image/jpeg", 10, HOST + "/a")
            + "," + page("../../x:y", "image/png", 20, HOST + "/b")), HOST);
        assertEquals(1, found.size());
        assertEquals("01 Quinta Filé 1.jpg", found.get(0).pages.get(0).name);
        assertEquals("02 x y.png", found.get(0).pages.get(1).name);
    }

    @Test public void refusesOtherServersTypesAndSizes() throws Exception {
        assertEquals(0, FlyerFiles.parse(answer(page("a", "image/jpeg", 10, "https://outro.com/a") + "," + page("b", "text/html", 10, HOST + "/b")
            + "," + page("c", "image/jpeg", 99999999, HOST + "/c") + "," + page("d", "image/jpeg", 5, HOST + ".evil.com/d")), HOST).size());
    }

    @Test public void namelessPageKeepsItsNumber() {
        assertEquals("07.jpg", FlyerFiles.fileName("***", 7, "image/jpeg"));
    }
}
