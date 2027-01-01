# Beta 2.19 — códigos que faltavam no Montador

Depois da 2.18, cerca de 8 de 45 códigos continuaram com "?" sem explicação. `Matcher.find` descartava o produto quando a busca o trazia por outro código de barras que não o principal; agora um código de
treze números com um só produto na resposta entra. `Found.why` guarda o motivo dos que sobram (não achado, repetido, inativo ou sem preço) e a linha mostra.
