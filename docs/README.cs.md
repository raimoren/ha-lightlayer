# LightLayer — instalace a rychlý start

<!-- ha-marketplace:exclude-start -->
**Nainstalovat LightLayer** — zde začněte, pokud integraci ještě nemáte.

[![Nainstalovat LightLayer přes Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=raimoren&repository=ha-lightlayer&category=integration)

[Postup instalace a konfigurace](#instalace-a-aktualizace-přes-marketplace)
<!-- ha-marketplace:exclude-end -->

[![Buy Me a Coffee — podpořte LightLayer](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-FFDD00?style=for-the-badge&logo=buymeacoffee&logoColor=000000)](https://buymeacoffee.com/raimoren)

Máte na stropě tři chytré žárovky a ve zdi vypínač s relé? V LightLayeru je můžete spojit do jediného světla v Home Assistantu. Jedním stiskem rozsvítíte, dvojklikem spustíte automatizaci závěsu a v noci může pohybové čidlo rozsvítit jen na pár procent.

**Home Assistant 2026.12.0 nebo novější** · čeština a angličtina · [Apache 2.0](../LICENSE) · [Licence a závislosti](LICENSING.md)

| Verze | Kdy ji zvolit |
| --- | --- |
| [Stabilní 1.0.1](https://github.com/raimoren/ha-lightlayer/releases/tag/v1.0.1) | Pro běžný provoz ponechte v Marketplace vypnuté **Pre-release**. [Návod pro 1.0.1](https://github.com/raimoren/ha-lightlayer/blob/v1.0.1/docs/README.cs.md) |
| [1.1.0 RC11](https://github.com/raimoren/ha-lightlayer/releases/tag/v1.1.0rc11) | K vyzkoušení novinek zapněte **Pre-release** a vyberte `v1.1.0rc11`. Předem si přečtěte [známé chyby](RELEASE_NOTES.md#known-issues). |

## Co najdete ve verzi 1.1.0

Snímky obrazovky ukazují RC11 s ukázkovými zařízeními.

![Přehled šesti světel v kuchyni a obývacím pokoji](screenshots/overview-dark-cs.webp)

[Světlý motiv](screenshots/overview-cs.webp) · [Mobil ve světlém motivu](screenshots/overview-mobile-cs.webp) · [Mobil v tmavém motivu](screenshots/overview-dark-mobile-cs.webp)

- **Přehled** umožňuje sbalit místnosti a přetáhnout místnosti i světla za úchyt. Prohlížeč si u každého seskupení zapamatuje rozložení.
- **Světla** zobrazují jas výplní žárovky. Šedá znamená zhasnuto, žlutá běžné světlo. U barevného světla se zobrazí hlášený odstín. Jas rozsvíceného stmívatelného světla změníte tažením po žárovce.
- **Scény** mohou platit pro celý byt, místnosti i vybraná světla. Přetažením určíte, která scéna má při překryvu přednost. [Příklad s projektorem](CONTROLS.cs.md)
- **Nastavení → Entity LightLayeru** spravuje entity vytvořené integrací. Viditelnost původních fyzických zařízení se nastavuje zvlášť.

## První spuštění v RC11

1. V průvodci vyberte zálohu JSON nebo začněte s novým nastavením. Průvodce lze znovu otevřít přes **Nastavení → Průvodce nastavením**.
2. Vyberte viditelnost fyzických entit a způsob aktualizace předvoleb vypínačů. Než vše vyzkoušíte, ponechte původní entity viditelné.
3. Na stránce **První světelný profil** vyberte předvolbu místnosti. Pro úpravy zvolte **Vlastní**. Hodnoty z předvolby vám zůstanou jako výchozí. Můžete také vybrat existující sdílené schéma.
4. Vyberte časový základ, nastavte jas a teplotu světla a vyzkoušejte náhled přechodů. Pro opakované použití vyplňte jméno nového sdíleného schématu. Dokončete přidání světla a uložte ho.

![Předvolba Pracovna s hodnotami pro den, večer a noc](screenshots/setup-scheme-cs.webp)

V **Nastavení → Knihovna zařízení** najdete podporované modely a vlastní mapování. Pro připojení konkrétní žárovky použijte v editoru světla **Vybrat z Home Assistantu**. Návrh napájecího relé vždy porovnejte se skutečným zapojením.

![Vyhledání modelu IKEA podle jeho označení](screenshots/device-library-cs.webp)

## Instalace a aktualizace přes Marketplace

<!-- ha-marketplace:exclude-start -->
### 1. Instalace přes Marketplace

1. Zálohujte Home Assistant. Před aktualizací si také exportujte nastavení LightLayer.
2. Tlačítkem na začátku této stránky otevřete repozitář ve svém Home Assistantu. Pokud vás k tomu HA vyzve, potvrďte přidání `raimoren/ha-lightlayer` jako vlastního repozitáře typu **Integrace**. Není nutné čekat na zařazení do výchozího katalogu. Pokud odkaz nefunguje, otevřete **Nastavení → Marketplace → Add from link (Přidat z odkazu)**, vložte `https://github.com/raimoren/ha-lightlayer` a případně vyberte typ **Integrace**.
3. Otevřete stránku LightLayer v Marketplace, pro stabilní verzi nechte **Pre-release** vypnuté a zvolte **Instalovat** (nebo **Aktualizovat** u stávající instalace).
<!-- ha-marketplace:exclude-end -->

### 2. Restart a konfigurace LightLayer

Po dokončení instalace nebo aktualizace **restartujte Home Assistant** a obnovte stránku v prohlížeči.

Pouze při první instalaci otevřete **Nastavení → Zařízení a služby → Přidat integraci → LightLayer**, nebo použijte odkaz [Nakonfigurovat LightLayer (po instalaci a restartu)](https://my.home-assistant.io/redirect/config_flow_start/?domain=lightlayer). Tento odkaz integraci nestahuje. Pokud LightLayer ještě není nainstalovaný, Home Assistant zobrazí chybu. Při aktualizaci ponechte stávající položku integrace.

### Aktualizace stávající instalace

> **Hlásí Marketplace, že je starší verze z větve `master` aktuální?** Pokud u nainstalované verze vidíte číslo jako `8231541`, zálohujte Home Assistant a [otevřete LightLayer v Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=raimoren&repository=ha-lightlayer&category=integration). Na stránce repozitáře zvolte **⋮ → Install another version**. Nechte **Pre-release** vypnuté a ověřte, že už je vybraná verze `v1.0.0` nebo novější stabilní vydání. Klikněte na **Update** a restartujte Home Assistant. Stávající položku integrace ponechte.

Pokud se u nejnovější verze stále zobrazuje krátký identifikátor commitu nebo narazíte na chybu 404, v nabídce repozitáře v Marketplace zvolte **Refresh information**. Podrobnosti najdete v [návodu k aktualizaci](UPGRADE.md).

**Novinky v 1.0.1.** Vyzkoušejte probouzení přímo na světle, [zhasnutí po akci HA](CONTROLS.cs.md#zhasnutí-po-akci-ha), lepší kontrolu stavu žárovek a nastavení profilu hned při rozsvícení. Před návratem na 1.0.0 postupujte podle [návodu k aktualizaci](UPGRADE.md).

### Ruční instalace

Stáhněte [lightlayer_v1.0.1_install.zip](https://github.com/raimoren/ha-lightlayer/releases/download/v1.0.1/lightlayer_v1.0.1_install.zip) a ověřte [kontrolní součet SHA-256](https://github.com/raimoren/ha-lightlayer/releases/download/v1.0.1/lightlayer_v1.0.1_install.zip.sha256). Archiv rozbalte a zkopírujte pouze složku `custom_components/lightlayer/` do složky `custom_components/` v konfiguraci HA. Po restartu pokračujte konfigurací podle kroku 2 výše. Pokud ještě používáte původní integraci `smart_light_controller`, řiďte se [návodem k migraci](UPGRADE.md).

Marketplace automaticky stahuje samostatný balíček `lightlayer.zip`. GitHub počítá stažení každého souboru včetně aktualizací a opakovaných pokusů. LightLayer žádné údaje o instalaci neodesílá.

Panel LightLayer otevřete jako správce v postranní nabídce. V [návodu k ovladačům](CONTROLS.cs.md) najdete příklad, jak dvojstiskem ovládat světlo a zároveň spustit automatizaci, jak přidat ovladač bez světla a jak nastavit priority.

## Jak ověřit probouzení

Čas budíku určuje konec rozsvěcení. Pokud máte budík na 7:00 a rozsvěcení trvá 30 minut, uložte nastavení před 6:30. Zmeškaný začátek se po restartu nedohání. Na kartě světla a v editoru najdete čas začátku, cílový čas a výsledek posledního pokusu v časovém pásmu Home Assistantu.

Ruční zhasnutí krátce před začátkem už neblokuje probouzení podle budíku, východu ani západu slunce. Ruční zásah během rozsvěcení ho dál přeruší. Pauza po ručním ovládání zůstává v platnosti pro pohyb, přítomnost a okamžité spuštění podle stavu nebo události.

V editoru probouzení otevřete **Vyzkoušet chování**. Desetisekundový náhled ukáže průběh jasu a případně teploty světla před úpravami pro jednotlivé žárovky. Skutečná světla ani čas budíku se nezmění.

### Test na skutečných světlech od 1.0.1

1. Jako správce uložte zapnuté chování **Probouzení**. Začněte jedním světlem. Všechny jeho žárovky musí být zhasnuté, dostupné a stmívatelné. Napájecí relé musí zůstat zapnuté.
2. Zvolte **Vyzkoušet na světlech…** a zkontrolujte seznam žárovek, rozsah jasu a případně teploty. Až po volbě **Spustit test na světlech** se žárovky během deseti sekund postupně rozsvítí.
3. Test lze přerušit přes **Zastavit test**. Ruční zásah má přednost. LightLayer znovu zhasne jen světla, u nichž pozná, že je stále ovládá test. Pokud se stav nepodaří potvrdit, světla zkontrolujte.

Test nemění příští budík ani výsledek posledního probouzení. Nevytváří událost stisku vypínače. Automatizace HA, které reagují přímo na stav žárovky, se ale mohou spustit.

## První světlo

- Začněte jedním nekritickým světlem. Tlačítko **Přidat světlo** otevře šest kroků průvodce: název a místnost, výstupy, volitelný vypínač, světelné schéma, chování a kontrolu před uložením. Úplný editor lze kdykoli otevřít bez ztráty rozepsaného nastavení.
- Uložte konfiguraci a otestujte ON/OFF, případně jas a chování při ztrátě dostupnosti. Zkontrolujte konfliktní automatizace.
- Pro kartu domácnosti použijte [návod ke kartě domácnosti](FEATURES.md). Správa z přehledu je popsána v [návodu k přehledu](OVERVIEW.md).

## Schopnosti žárovek a kontrola profilů

V úplném editoru rozbalte u žárovky **Schopnosti žárovky**. Volba **Automaticky** sleduje údaje z Home Assistantu. Stmívání, teplotu bílé a nativní přechody můžete nastavit jednotlivě. Zapínejte jen funkce, které žárovka skutečně podporuje. **Obnovit automatickou detekci** zachová vlastní korekce i nastavení přechodů. Změny potvrďte uložením světla.

U uloženého a povoleného světla otevřete jako správce **Chytré žárovky → Diagnostika → Průvodce kontrolou profilů**. Projděte plánované povely pro den, večer, noc a zhasnutí. Průvodce vychází ze stavu výstupů při spuštění a z prvního pojmenovaného období každé kategorie nebo z jejích výchozích hodnot. Nemění čas, nespouští automatizace ani neovládá hardware. Skutečnou reakci žárovky proto neověří. Výsledky si před zavřením zkopírujte, nikam se neodesílají.

## Podpora a bezpečnost

Při chybě uveďte verzi HA, verzi LightLayer, model zařízení, způsob zapojení a postup reprodukce. Nepřikládejte hesla, tokeny, soukromé MQTT adresy, kompletní zálohu ani nerevidované debug logy. LightLayer nepoužívejte pro kritické nebo nouzové osvětlení.

Další dokumentace (anglicky): [uživatelský návod](USER_GUIDE.md), [aktualizace](UPGRADE.md), [testování](TESTING.md), [překlady](TRANSLATIONS.md), [bezpečnost](../SECURITY.md).

## Dobrovolná podpora vývoje

[☕ Buy Me a Coffee](https://buymeacoffee.com/raimoren) — dobrovolně podpořte vývoj, testování, dokumentaci a údržbu. Příspěvek není podmínkou licence Apache 2.0 ani nezaručuje předběžný přístup či technickou podporu. Finanční příspěvky jsou přijímány prostřednictvím české s.r.o. správce projektu.

## Nahlášení chyby

[GitHub Issues](https://github.com/raimoren/ha-lightlayer/issues/new/choose) nabízí formuláře pro chyby a návrhy funkcí. Bezpečnostní zranitelnosti hlaste soukromě podle [SECURITY.md](../SECURITY.md).
