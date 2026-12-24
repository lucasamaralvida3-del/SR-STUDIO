package br.com.srstudio.solicitacoes;

import static org.junit.Assert.assertEquals;

import org.junit.Test;

public final class FlashOfferTest {
    @Test public void priceIsReadTheWayPeopleType() {
        assertEquals(4990, FlashOffer.parsePrice("49,90"));
        assertEquals(4990, FlashOffer.parsePrice("R$ 49.9"));
        assertEquals(500, FlashOffer.parsePrice("5"));
        assertEquals(129900, FlashOffer.parsePrice("1.299,00"));
        assertEquals(129900, FlashOffer.parsePrice("1.299"));
        for (String wrong : new String[] {"", "0", "abc", "4,999", "-5", "12,3,4"}) assertEquals(wrong, -1, FlashOffer.parsePrice(wrong));
    }

    @Test public void manualOrderSendsThePriceThePcUnderstands() {
        assertEquals("12,90", FlashOffer.plainPrice("12,9"));
        assertEquals("12,90", FlashOffer.plainPrice("12.90"));
        assertEquals("1299,90", FlashOffer.plainPrice("R$ 1.299,90"));
        assertEquals("5,00", FlashOffer.plainPrice("5"));
        for (String wrong : new String[] {"", "0", ",", "12,905", "1,2,3"}) assertEquals(wrong, "", FlashOffer.plainPrice(wrong));
    }

    @Test public void failuresAreToldInPortuguese() {
        String offline = "Sem acesso à internet. Confira a conexão e tente de novo.";
        assertEquals(offline, PosterApi.words(new java.net.UnknownHostException("Unable to resolve host")));
        assertEquals(offline, PosterApi.words(new java.net.SocketTimeoutException("timeout")));
        assertEquals(offline, PosterApi.words(new java.io.IOException("unexpected end of stream on com.android.okhttp.")));
        assertEquals(offline, PosterApi.words(new java.io.IOException()));
        assertEquals("Conecte-se ao Wi-Fi para baixar.", PosterApi.words(new java.io.IOException("Conecte-se ao Wi-Fi para baixar.")));
        assertEquals("Usuário ou senha inválidos.", PosterApi.words(new IllegalArgumentException("Usuário ou senha inválidos.")));
    }

    @Test public void textsForTheArt() {
        FlashOffer offer = new FlashOffer();
        offer.cents = 4990;
        assertEquals("49", FlashOffer.whole(offer.cents));
        assertEquals(",90", FlashOffer.decimals(offer.cents));
        assertEquals("SÓ ATÉ 18H", offer.untilText());
        offer.minute = 5;
        assertEquals("SÓ ATÉ 18H05", offer.untilText());
        offer.name = "Coca-Cola 2L / gelada";
        assertEquals("Oferta relampago Coca-Cola 2L gelada.jpg", offer.fileName(".jpg"));
    }

    @Test public void saysWhatIsMissing() {
        FlashOffer offer = new FlashOffer();
        assertEquals("Escolha a foto do produto.", offer.missing(false));
        assertEquals("Escreva o nome do produto.", offer.missing(true));
        offer.name = "ACÉM";
        assertEquals("Digite o preço da oferta, por exemplo 19,90.", offer.missing(true));
        offer.cents = 1990;
        assertEquals("", offer.missing(true));
        offer.oldCents = 1500;
        assertEquals("O preço antigo precisa ser maior que o da oferta.", offer.missing(true));
    }
}
