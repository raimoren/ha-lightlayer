# LightLayer — instalace a rychlý start

LightLayer sjednocuje chytré žárovky, relé, vypínače a snímače do ovládaných světel Home Assistantu. Každé spravované světlo má jednu HA entitu. LightLayer nabízí ovládání z přehledu, stav ON/OFF, jas dle možností zařízení, světelné režimy, automatizaci pohybem/přítomností a volitelnou kartu pro domácnost. Rozhraní podporuje češtinu i angličtinu a světlý/tmavý motiv.

**Kandidát verze 1.0.0rc3.** Cílová verze HA je 2026.12.0. Testy používají simulovaná data; ověření na skutečných zařízeních pokračuje. Licence: [Apache 2.0](../LICENSE). Viz [NOTICE](../NOTICE) a [informace o licencích a závislostech](LICENSING.md).

![Přehled osvětlení — simulovaná data](screenshots/overview-cs.webp)

[Tmavý motiv](screenshots/overview-dark-cs.webp) · [Mobilní (světlý motiv)](screenshots/overview-mobile-cs.webp) · [Mobilní (tmavý motiv)](screenshots/overview-dark-mobile-cs.webp)

## Instalace a aktualizace přes Marketplace

[![Otevřít LightLayer v Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=raimoren&repository=ha-lightlayer&category=integration)

1. Zálohujte Home Assistant. Před aktualizací si také exportujte nastavení LightLayer.
2. Tlačítkem otevřete LightLayer v Marketplace. Pokud vás k tomu HA vyzve, přidejte `raimoren/ha-lightlayer` jako vlastní repozitář typu **Integrace**.
3. Zapněte předběžné verze (**Pre-release**), vyberte **v1.0.0rc3** a nainstalujte ji. Restartujte HA a obnovte stránku v prohlížeči.
4. Při první instalaci otevřete **Nastavení → Zařízení a služby → Přidat integraci → LightLayer** nebo použijte tlačítko níže. Při aktualizaci ponechte stávající integraci.

[![Přidat LightLayer do Home Assistantu](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=lightlayer)

Jinou vydanou verzi můžete vybrat v nabídce repozitáře v Marketplace. RC3 je předběžná verze. Až vyjde první stabilní verze, stačí pro přechod na stabilní vydání vypnout nabídku předběžných verzí a nainstalovat stabilní verzi. Větev `develop` slouží k průběžnému vývoji.

### Ruční instalace

Stáhněte [lightlayer_v1.0.0rc3_install.zip](https://github.com/raimoren/ha-lightlayer/releases/download/v1.0.0rc3/lightlayer_v1.0.0rc3_install.zip), rozbalte jej a zkopírujte pouze složku `custom_components/lightlayer/` do složky `custom_components/` v konfiguraci HA. Po restartu pokračujte krokem 4. Při přechodu ze soukromé testovací verze postupujte podle [návodu k migraci](UPGRADE.md).

Marketplace stahuje samostatný soubor `lightlayer.zip`. GitHub započítá každé stažení včetně aktualizací a opakovaných pokusů. LightLayer žádné údaje o instalaci neodesílá.

Panel LightLayer otevřete jako správce v postranní nabídce. V [návodu k ovladačům](CONTROLS.cs.md) najdete příklad, jak dvojstiskem ovládat světlo a zároveň spustit automatizaci, jak přidat ovladač bez světla a jak nastavit priority.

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
