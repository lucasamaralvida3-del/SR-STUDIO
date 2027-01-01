package br.com.srstudio.solicitacoes;

import org.junit.Test;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;

import static org.junit.Assert.*;

public class SheetRowsTest {
    private static SheetRows sheet(String[]... rows) throws Exception { return SheetRows.read(ListSheet.write(Arrays.asList(rows))); }

    /** Os mesmos pares estão em test_encarte_celular_221.py: se um lado mudar a conta, o teste do outro cai. */
    @Test public void theNameMarkIsTheSameOnThePc() {
        assertEquals('t', SheetRows.mark("ABÓBORA CABOTIÁ"));
        assertEquals('h', SheetRows.mark("Café  3 Corações 500g"));
        assertEquals('0', SheetRows.mark(""));
    }

    @Test public void productsComeWithTheirRowAndPrice() throws Exception {
        SheetRows found = sheet(new String[] {"OFERTA TERÇA VERDE 15/12/2026"}, new String[] {"codigos", "ENTRADA", "PRODUTO", "VENDA", "PROMOÇÃO"},
            new String[] {"1", "KG", "ALHO  NACIONAL", "29.78", "22.7"}, new String[] {"2", "KG", "ABÓBORA", "5", ""}, new String[] {"", "", "", "", ""}, new String[] {"", "", "OFERTA DAS CERVEJAS", "", ""},
            new String[] {"CÓDIGO", "PRODUTOS", "PROMOÇÃO"}, new String[] {"3", "SKOL 350ML", "3,49"}, new String[] {"", "TOTAL", "99"});
        assertEquals(3, found.rows.size());
        assertEquals("ALHO NACIONAL", found.rows.get(0).name);
        assertEquals("22,70", found.rows.get(0).price);
        assertEquals(3, found.rows.get(0).number);
        assertEquals("SKOL 350ML", found.rows.get(2).name);
        assertEquals(8, found.rows.get(2).number);
        assertEquals("3,49", found.rows.get(2).price);
        assertEquals(1, found.blank());
        assertEquals("{0=Terça Verde, 1=Cervejas}", found.sections.toString());
        assertEquals(1, found.rows.get(2).section);
        assertEquals(2, found.of(0).size());
    }

    @Test public void aHeadingOpensAnotherPartOnlyWhenItIsOne() throws Exception {
        String[] head = {"CODIGO", "PRODUTO", "PROMOÇÃO"};
        SheetRows found = sheet(new String[] {"OFERTAS DA LIMPEZA SANJU 14 A 15/12/2026"}, head, new String[] {"1", "SABÃO", "5"}, new String[] {"", "OBSERVAÇÃO QUALQUER", ""},
            new String[] {"2", "DETERGENTE", "2"}, new String[] {"OFERTAS DA ECONOMIA"}, new String[] {"3", "ARROZ", "20"}, new String[] {"", "", "12"}, new String[] {"4", "FEIJÃO", "8"});
        assertEquals("{0=Limpeza, 1=Economia}", found.sections.toString());
        assertEquals(2, found.of(1).size());
        assertEquals("Ofertas", SheetRows.label("OFERTAS SANJU 15/12"));
    }

    @Test public void aSheetWithoutProductsIsEmptyAndNotAnError() throws Exception {
        assertTrue(sheet(new String[] {"qualquer", "coisa"}).rows.isEmpty());
        assertTrue(SheetRows.read(new byte[] {'P', 'K', 3, 4}).rows.isEmpty());
    }

    @Test public void theNoteIsWhatThePcReads() {
        SheetRows.Row one = new SheetRows.Row(12, "ABÓBORA CABOTIÁ", "", 0), two = new SheetRows.Row(15, "Café 3 Corações 500g", "", 0);
        List<SheetRows.Row> none = Collections.emptyList();
        assertEquals("v1;f", StudioJob.note(false, false, none, none));
        assertEquals("v1;f;c1;i=auto;d=12t", StudioJob.note(true, true, none, Collections.singletonList(one)));
        assertEquals("v1;f;i=12t,15h", StudioJob.note(false, false, Arrays.asList(one, two), none));
    }
}
