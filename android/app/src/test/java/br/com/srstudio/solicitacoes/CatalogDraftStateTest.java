package br.com.srstudio.solicitacoes;

import org.junit.Test;
import java.util.Map;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;

public final class CatalogDraftStateTest {
    @Test public void selectedCartazesAndCopiesSurviveProcessRestore() throws Exception {
        CatalogDraftState before = new CatalogDraftState("segunda-limpeza", "sanju",
            Map.of("produto-a", "3", "produto-b", "1"));
        String saved = before.toJson().toString();
        CatalogDraftState restored = CatalogDraftState.fromJson(saved);
        assertEquals("segunda-limpeza", restored.campaign);
        assertEquals("sanju", restored.search);
        assertEquals(before.copies, restored.copies);
        assertFalse(saved.contains("price"));
    }
}
