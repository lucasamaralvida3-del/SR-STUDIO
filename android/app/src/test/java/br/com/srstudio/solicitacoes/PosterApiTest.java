package br.com.srstudio.solicitacoes;

import org.json.JSONObject;
import org.junit.Test;
import static org.junit.Assert.assertTrue;

public final class PosterApiTest {
    @Test public void acceptsCapabilitiesFromBeta73() throws Exception {
        JSONObject response = new JSONObject("{\"protocol\":1,\"features\":[\"catalog_selection\"]}");
        assertTrue(PosterApi.describeCapabilities(response).contains("Protocolo 1 confirmado"));
    }

    @Test public void warnsAboutUnknownProtocol() throws Exception {
        JSONObject response = new JSONObject("{\"protocol\":2}");
        assertTrue(PosterApi.describeCapabilities(response).contains("compatibilidade"));
    }
}
