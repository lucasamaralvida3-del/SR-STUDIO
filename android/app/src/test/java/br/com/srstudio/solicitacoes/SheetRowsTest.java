package br.com.srstudio.solicitacoes;

import org.junit.Test;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;

import static org.junit.Assert.*;

public class SheetRowsTest {
    private static SheetRows sheet(String[]... rows) throws Exception { return SheetRows.read(ListSheet.write(Arrays.asList(rows))); }

    /** Os mesmos pares estão em test_encarte_celular_220.py: se um lado mudar a conta, o teste do outro cai. */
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
    }

    @Test public void aSheetWithoutProductsIsEmptyAndNotAnError() throws Exception {
        assertTrue(sheet(new String[] {"qualquer", "coisa"}).rows.isEmpty());
        assertTrue(SheetRows.read(new byte[] {'P', 'K', 3, 4}).rows.isEmpty());
    }

    @Test public void theNoteIsWhatThePcReads() {
        SheetRows.Row one = new SheetRows.Row(12, "ABÓBORA CABOTIÁ", ""), two = new SheetRows.Row(15, "Café 3 Corações 500g", "");
        List<SheetRows.Row> none = Collections.emptyList();
        assertEquals("v1", StudioJob.note(false, false, none, none));
        assertEquals("v1;c1;i=auto;d=12t", StudioJob.note(true, true, none, Collections.singletonList(one)));
        assertEquals("v1;i=12t,15h", StudioJob.note(false, false, Arrays.asList(one, two), none));
    }
}
