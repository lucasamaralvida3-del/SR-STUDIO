package br.com.srstudio.solicitacoes;

import org.json.JSONObject;
import org.junit.Test;

import java.util.TimeZone;

import static org.junit.Assert.*;

public class AccessTest {
    @Test public void oldServerKeepsWhatTheAppAlreadyDid() {
        assertTrue(MobileSession.allowed(null, "posters"));
        assertTrue(MobileSession.allowed(null, "flyers_view"));
        assertFalse(MobileSession.allowed(null, "log"));
        assertFalse(MobileSession.allowed(null, "approve"));
    }

    @Test public void serverAnswerDecidesEachPart() throws Exception {
        JSONObject given = new JSONObject("{\"posters\":true,\"flyers_view\":false,\"log\":true}");
        assertTrue(MobileSession.allowed(given, "posters"));
        assertFalse(MobileSession.allowed(given, "flyers_view"));
        assertTrue(MobileSession.allowed(given, "log"));
        assertFalse(MobileSession.allowed(given, "users"));
    }

    @Test public void logIsReadable() {
        assertEquals("17/12 17:05", LogActivity.moment("2026-12-17T20:05:11.123456+00:00", TimeZone.getTimeZone("America/Sao_Paulo")));
        assertEquals("sem data", LogActivity.moment("sem data", TimeZone.getDefault()));
        assertEquals("Mudou preço", LogActivity.action("price_changed"));
        assertEquals("coisa nova", LogActivity.action("coisa_nova"));
    }
}
