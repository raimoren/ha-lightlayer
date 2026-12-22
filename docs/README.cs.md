# LightLayer — instalace a rychlý start

LightLayer sjednocuje chytré žárovky, relé, vypínače a snímače do ovládaných světel Home Assistantu. Každé spravované světlo má jednu HA entitu. LightLayer nabízí ovládání z přehledu, stav ON/OFF, jas dle možností zařízení, světelné režimy, automatizaci pohybem/přítomností a volitelnou kartu pro domácnost. Rozhraní podporuje češtinu i angličtinu a světlý/tmavý motiv.

**Kandidát verze 1.0.0rc2.** Cílová verze HA je 2026.12.0. Testy používají simulovaná data; ověření na skutečných zařízeních pokračuje. Licence: [Apache 2.0](../LICENSE). Viz [NOTICE](../NOTICE) a [informace o licencích a závislostech](LICENSING.md).

![Přehled osvětlení — simulovaná data](screenshots/overview-cs.webp)

[Tmavý motiv](screenshots/overview-dark-cs.webp) · [Mobilní (světlý motiv)](screenshots/overview-mobile-cs.webp) · [Mobilní (tmavý motiv)](screenshots/overview-dark-mobile-cs.webp)

## Instalace a aktualizace

1. Vytvořte úplnou zálohu Home Assistantu. Při aktualizaci exportujte také konfiguraci LightLayer.
2. Stáhněte schválený instalační ZIP z vydání (až bude dostupné), případně zdrojový ZIP repozitáře (Code → Download ZIP) a rozbalte ho. Instalační ZIP lze také sestavit ze zdrojového kódu podle [README](../README.md). První veřejné vydání vyžaduje souhlas vlastníka.
3. Zkopírujte pouze složku `custom_components/lightlayer/` do složky `custom_components` v konfiguračním adresáři HA. Pokud máte testovací instalaci, nejprve použijte [návod k migraci](UPGRADE.md). Při dalších aktualizacích LightLayer zachovejte konfigurační položku.
4. Restartujte Home Assistant. Pokud se zobrazuje staré rozhraní, proveďte tvrdé obnovení stránky.
5. V **Nastavení → Zařízení a služby → Přidat integraci** vyhledejte **LightLayer**. Otevřete panel v postranním menu jako administrátor. Při aktualizaci existující integraci znovu nepřidávejte.

Technická doména je `lightlayer`. Při migraci z testovací instalace je nutné zkontrolovat ID entit, odkazy v automatizacích a cestu ke kartě. Běžné ovládání přes entity HA je dostupné podle jejich oprávnění. Editace konfigurace vyžaduje správce.

## HACS (po zveřejnění)

V HACS přidejte vlastní repozitář `raimoren/ha-lightlayer` jako **Integration**. Vyberte schválenou předběžnou verzi, stáhněte ji a restartujte HA. Tuto instalační cestu je ještě nutné ověřit na skutečném HA; integrace zatím není v základním katalogu HACS. Při aktualizaci zachovejte konfigurační položku a nejprve vytvořte zálohu.

## Jak ověřit probouzení

Čas budíku určuje konec rozsvěcení. Pokud máte budík na 7:00 a rozsvěcení trvá 30 minut, uložte nastavení před 6:30. Zmeškaný začátek se po restartu nedohání. Na kartě světla a v editoru najdete čas začátku, cílový čas a výsledek posledního pokusu v časovém pásmu Home Assistantu.

Ruční zhasnutí krátce před začátkem už neblokuje probouzení podle budíku, východu ani západu slunce. Ruční zásah během rozsvěcení ho dál přeruší. Pauza po ručním ovládání zůstává v platnosti pro pohyb, přítomnost a okamžité spuštění podle stavu nebo události.

V editoru probouzení otevřete **Vyzkoušet chování**. Desetisekundový náhled ukáže průběh jasu a případně teploty světla před úpravami pro jednotlivé žárovky. Skutečná světla ani čas budíku se nezmění.

## První světlo

- Začněte jedním nekritickým světlem. Tlačítko **Přidat světlo** otevře šest kroků průvodce: název a místnost, výstupy, volitelný vypínač, světelné schéma, chování a kontrolu před uložením. Úplný editor lze kdykoli otevřít bez ztráty rozepsaného nastavení.
- Uložte konfiguraci a otestujte ON/OFF, případně jas a chování při ztrátě dostupnosti. Zkontrolujte konfliktní automatizace.
- Pro kartu domácnosti použijte [návod ke kartě domácnosti](FEATURES.md). Správa z přehledu je popsána v [návodu k přehledu](OVERVIEW.md).

## Podpora a bezpečnost

Při chybě uveďte verzi HA, verzi LightLayer, model zařízení, způsob zapojení a postup reprodukce. Nepřikládejte hesla, tokeny, soukromé MQTT adresy, kompletní zálohu ani nerevidované debug logy. Nepoužívejte tuto betu pro kritické nebo nouzové osvětlení.

Další dokumentace (anglicky): [uživatelský návod](USER_GUIDE.md), [aktualizace](UPGRADE.md), [testování](TESTING.md), [překlady](TRANSLATIONS.md), [bezpečnost](../SECURITY.md).

## Dobrovolná podpora vývoje

[☕ Buy Me a Coffee](https://buymeacoffee.com/raimoren) — dobrovolně podpořte vývoj, testování, dokumentaci a údržbu. Příspěvek není podmínkou licence Apache 2.0 ani nezaručuje předběžný přístup či technickou podporu. Finanční příspěvky jsou přijímány prostřednictvím české s.r.o. správce projektu.

## Nahlášení chyby

[GitHub Issues](https://github.com/raimoren/ha-lightlayer/issues/new/choose) nabízí formuláře pro chyby a návrhy funkcí. Bezpečnostní zranitelnosti hlaste soukromě podle [SECURITY.md](../SECURITY.md).
