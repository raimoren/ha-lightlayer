# Ovladače, gesta a akce

[English](CONTROLS.md)

Dvojklikem na vypínač můžeš třeba ztlumit světlo v pracovně a zároveň spustit skript, který zatáhne žaluzie. Pokud má o žaluziích rozhodnout Home Assistant, může místo přímého volání skriptu reagovat na událost dvojkliku.

## Světlo a další akce na jeden dvojklik

1. V LightLayer otevři světlo a připoj vypínač. Přidej místní chování **Když**, vyber vstup a **Dvojklik (automaticky)**.
2. Jako první akci nastav rozsvícení a požadovaný jas.
3. Klikni na **+ Přidat akci**, vyber **Spustit skript** a zvol skript pro žaluzie. Případně vyber **Spustit automatizaci**.
4. V poli **Spouštění akcí** vyber **Současně** nebo **Postupně**. Ulož změny a vyzkoušej dvojklik.

Pro stejné gesto se vždy použije první vyhovující pravidlo. Pokud se mají provést dvě akce, dej obě do jednoho pravidla. Podmínky a prodleva mezi spuštěními platí pro celou skupinu. K hlavní akci můžeš přidat až osm dalších. Přímo světlo ovládá nejvýš jedna akce. K ní můžeš přidat i scénu. Zkontroluj, zda scéna nepřepíše právě nastavený jas.

- **Současně** spustí jednotlivé akce bez čekání na ostatní.
- **Postupně** počká na odeslání běžných povelů světlu a na návrat každého volání služby v HA. Fyzické dokončení přechodu může trvat déle. U probouzení, dlouhého stmívání a odloženého zhasnutí stačí zahájení efektu. Skript spuštěný přes `script.turn_on` může běžet i během další akce. Pokud potřebuješ čekat na dokončení skriptu, sestav posloupnost v HA.
- **Spustit automatizaci** používá `automation.trigger`. LightLayer nechává podmínky automatizace zapnuté, dokud nezaškrtneš **Přeskočit podmínky automatizace**. Vypnutou automatizaci přeskočí i tehdy. Přímé spuštění nepředává údaje z původního spouštěče.
- Chyba nebo nedostupná entita se zaznamená a další akce mohou pokračovat. Při vypnutí správy nebo opětovném načtení se čekající akce zruší. Skript, který už v HA běží, může pokračovat.

## Zhasnutí po akci HA

Od **1.0.1** můžeš třeba dvojklikem spustit večerní automatizaci a nechat na chodbě ještě 30 sekund svítit.

1. V místním pravidle **Když** vyber **Spustit automatizaci** a zvol večerní automatizaci.
2. Přes **+ Přidat akci** vyber **Vypnout po prodlevě**, nastav 30 sekund a zvol **Postupně**. Pro stmívání použij **Postupné zhasnutí**. Doba může být 5 až 3 600 sekund.
3. Ulož pravidlo a vyzkoušej ho na rozsvíceném světle. Odpočet začne, jakmile se vrátí volání služby HA. Při volbě **Současně** se služba a odpočet spustí společně.

Přímo ovládat světlo může v pravidle jen jedna akce. Když už je zhasnuto, časovač se přeskočí. Pokud během čekání světlo ovládneš ty nebo samotná automatizace, starší požadavek na zhasnutí může zaniknout. Při chybě jedné akce mohou další pokračovat.

Další krok může začít hned po spuštění časovače. Pokud má navázat až po zhasnutí, [zpřístupni stav chování](#stav-a-výsledek-efektu-v-ha). V HA vyber pro spouštěč **Event received** entitu událostí efektů daného světla a typ `completed`. V podmínce zkontroluj atribut `effect` s hodnotou `delayed_off` pro prodlevu nebo `slow_off` pro stmívání. Pokud potřebuješ potvrzení přímo od žárovky, ověř také její stav.

## Dvojklik jako událost v HA

U připojeného ovladače zapni **Zpřístupnit gesta v Home Assistantu** a ulož změny. V HA najdi odpovídající entitu `event.*` integrace LightLayer. Jeden fyzický ovladač připojený k více světlům publikuje gesto jednou. Událost vznikne i bez místního pravidla a také v případě, že nevyhoví jeho podmínky. Během učení, testování vstupu a ochranné prodlevy po startu se povely potlačují.

**Dvojklik (automaticky)** upřednostní naučený dvojklik ze zařízení. U kompatibilního vstupu může LightLayer poznat dvojklik i ze dvou samostatných stisků. Při softwarovém rozpoznání se s potvrzením jednoho stisku čeká do konce časového okna. Pokud stejný vypínač používáš u více světel, nastav u nich stejný způsob rozpoznání. Tasmota a speciální ovladače Matter s vyhrazenými funkcemi používají gesta zařízení.

V HA přidej do automatizace spouštěč [Event received](https://www.home-assistant.io/triggers/event.received/), zvol entitu a typ `double_press`. V ukázce nahraď oba identifikátory vlastními.

```yaml
alias: Zatáhnout žaluzie dvojklikem
triggers:
  - trigger: event.received
    target:
      entity_id: event.lightlayer_pracovna_1_gestures
    options:
      event_type:
        - double_press
actions:
  - action: cover.close_cover
    target:
      entity_id: cover.zaluzie_pracovna
```

Podle ovladače jsou k dispozici i `single_press`, `triple_press`, `long_press`, `release` a `rotate`. Atributy `method` a `count` slouží k diagnostice. Stav entity je čas poslední události. Při dvou dvojklikách za sebou se změní čas, ale hodnota `event_type` zůstane stejná. Samotná změna tohoto atributu proto nestačí.

**Předej stejnou práci do HA jen jednou.** Když automatizace poslouchá událost, vynech pro ni přímé volání v LightLayer. Gesto může dál ovládat světlo a přímo spustit jiný skript. U více připojených světel nastav přímé volání jen u jednoho. Nepoužívej výstup automatizace jako vstup téhož pravidla.

## Samostatný ovladač bez světla

Otevři **Samostatné ovladače → + Přidat ovladač**, zadej název a připoj alespoň jeden vstup. Pro pouhé předávání gest zapni jejich zpřístupnění a klikni na **Uložit ovladač**. Pravidlo není potřeba. Můžeš také přidat chování **Když** pro stisk a spustit automatizaci, skript nebo změnit režim domácnosti. Nevytváří se virtuální světlo. Pokud už je ovladač připojený ke světlu, nastav gesta přímo tam.

## Další akce místních pravidel

- **Spustit chování** vybere uložené a povolené **Probouzení** nebo **Dokud** u stejného světla. Pro **Dokud** musí právě platit podmínky. Vyšší priorita má přednost. Běžné ruční ovládání může efekt přerušit.
- **Ukončit chování** cílí na vybrané aktivní chování. Pro zrušení časovače zvol **Odložené nebo postupné zhasnutí**.
- **Nastavit režim domácnosti** změní režim příslušného řadiče. Pravidlo spuštěné změnou režimu jej nemůže samo změnit.
- **Jednorázově použít schéma** rozsvítí světlo podle aktuálních hodnot zvoleného schématu. Trvalé přiřazení schématu zůstane stejné.

Přímá volání a kombinace akcí jsou k dispozici v místních pravidlech. Ve sdíleném pravidle s více cíli by se stejné volání mohlo provést pro každé světlo zvlášť.

## Když se sejde několik požadavků

Ruční povel může přerušit probíhající efekt. U automatických chování rozhoduje vyšší číslo. Výchozí priority jsou 80 pro **Dokud**, 50 pro **Probouzení**, 40 pro časované zhasnutí a 20 pro pohyb nebo přítomnost. V editoru lze u chování zvolit 1 až 100. Při shodě rozhoduje pořadí uložených chování. Časované zhasnutí má pevnou prioritu a při shodě pokračuje. Průběžná úprava světla podle schématu počká, dokud efekt neskončí.

Čidlo pohybu tak ve výchozím nastavení nepřeruší buzení. Naplánované buzení přeskočené kvůli výstraze se samo později nespustí. Podmínka **Dokud** se po změně stavu vyhodnotí znovu. Ruční přerušení ji potlačí, dokud podmínka nepřestane platit. Při ručním ukončení efektu se neposílá dodatečný povel k rozsvícení. Po běžném skončení podmínky se použije nastavená obnova stavu.

## Stav a výsledek efektu v HA

V pokročilém nastavení světla lze volitelně zpřístupnit stav chování. Vznikne senzor se stavem `idle`, `wake_up`, `while`, `slow_off` nebo `delayed_off` a samostatná entita událostí. V atributech senzoru najdeš aktivní chování, ruční zásah, pozastavení reakce na pohyb, schéma, období, zbývající čas do zhasnutí a příští naplánovaný budík. Odpočet je orientační. Pro přesnější zobrazení použij čas `sleep_fade_ends_at`.

Pro automatizaci po dokončení buzení vyber událost `completed` u entity efektů a ověř atribut `effect` s hodnotou `wake_up`. Přerušení, přeskočení a selhání mají vlastní výsledky `cancelled`, `skipped` a `failed`. Dokončení znamená, že LightLayer dokončil odesílání povelů. Skutečný stav žárovky ověř z její entity. Pozastavené řízení znepřístupní údaje o efektu. Restart nepřehrává staré události.

## Větve osvětlení

Chceš jedním vypínačem v koupelně rozsvítit strop i zrcadlo? V LightLayeru vytvoř jedno světlo **Koupelna**. V části **Světlo → Větve osvětlení** rozděl zařízení podle toho, odkud dostávají proud.

| Větev | Typ zapojení | Co vybrat |
| --- | --- | --- |
| Strop | Chytré relé + běžné světlo | Stačí relé, které spíná stropní světlo. |
| Zrcadlo | Chytré relé + chytré světlo | Vyber napájecí relé i chytrou žárovku za ním. Pokud je relé vypnuté, LightLayer ho nejdřív zapne a pak pošle žárovce nastavení. |
| Volitelný LED pásek | Přímo připojené chytré světlo | Pokud má pásek trvalé napájení, vyber jen samotný pásek. |

Před přiřazením relé zkontroluj ID entity. Například `delayed_power_on_state` mění nastavení zařízení. Na podobné přepínače a rozdílné místnosti tě LightLayer upozorní v editoru, při kontrole konfigurace a v náhledu importu. Relé v rozvaděči může být záměrně v jiné místnosti. Při výměně relé můžeš zachovat název větve nebo zvolit **Použít název relé**. Upozornění samo zapojení nezmění.

Vypínač slouží jako vstup. Přidáním vypínače se jeho relé do větve samo nepřiřadí. Pokud jedno relé napájí více žárovek, dej je do stejné větve. U existujícího světla zkontroluj navržené větve. Když je u žárovky na výběr více relé, před uložením vyber to, které ji skutečně napájí.

Ve výchozím nastavení získáš v Home Assistantu jedno světlo Koupelna. Chceš někdy rozsvítit jen zrcadlo? Zapni u něj **Vlastní entita v HA**. Společné světlo bude dál ovládat obě větve.

## Role výstupů

V úplném editoru světla rozbalte u chytrých žárovek **Role výstupů**.
Jedné nebo více žárovkám přiřaďte hlavní, akcentní, ambientní, orientační
nebo vlastní roli. Role platí v rámci jednoho světla. Napájecí relé jas neřídí.

Pokud pro ambientní osvětlení nastavíte měřítko 50 % a posun −300 K,
z profilu s 80 % a 3000 K dostanete 40 % a 2700 K. Individuální měřítko
75 % u jedné žárovky nahradí měřítko role. Výsledkem je 60 % a stále
2700 K. Vymazáním individuální hodnoty obnovíte dědění. Žárovky bez role
si ponechají vlastní úpravy. Náhled ukáže jednotlivé části dne před uložením.
Nepodporované hodnoty se vynechají a teplota bílé respektuje limity zařízení.

## Fyzické výstupy a světelné profily

V editoru světla otevřete část **Světlo**. Kliknutím na ID entity otevřete její detail v Home Assistantu. Volby **Vyměnit tuto žárovku** a **Vyměnit toto relé** umožní před potvrzením porovnat nové zařízení s původním. Virtuální světlo i profil zůstanou zachované. Automatizace mimo LightLayer, které odkazují přímo na původní zařízení, zkontrolujte zvlášť.

Pokud chytré žárovky napájí relé, LightLayer ho při rozsvícení podle potřeby zapne. V části **Nastavení napájení** určíte, zda má relé zůstat zapnuté po zhasnutí. Přehled viditelnosti ukazuje výchozí nastavení i výjimky pro jednotlivé entity. Skryté výstupy může LightLayer dál ovládat.

U profilu najdete omezení jednotlivých žárovek. Ve skupině zůstávají dostupné volby, které využije alespoň jedna žárovka. U nepodporované volby se uložená hodnota zachová. Pokud stmívatelná žárovka neumí vlastní přechody, vyberte softwarové kroky a nastavte dobu přechodu.

## První nastavení, scény a časování stisku

Na úvodní stránce lze načíst zálohu JSON nebo spustit průvodce. Vyberte viditelnost entit a způsob aktualizace předvoleb vypínačů. Na další stránce vyberte uložené schéma nebo předvolbu místnosti. Volba **Vlastní** umožní upravit hodnoty předvolby, nastavit sluneční nebo časový plán, vybrat snímač osvětlení nebo vytvořit vlastní období pro různé dny. Před uložením prvního světla si můžete prohlédnout jas, teplotu bílé a přechody. Náhled neposílá povely.

**Uložit a pokračovat později** zachová schéma a volbu aktualizací vypínačů pro tento kontrolér. Obě možnosti přidání světla také uloží tento krok. Pokud přidání zrušíte nebo se uložení nezdaří, otevřete znovu průvodce. Úplná záloha zahrnuje uložený krok a jeho předvolby. Výběr zařízení v neuloženém světle je dočasný. Průvodce se dokončí uložením prvního světla nebo výslovným ukončením bez konfigurace.

Oblíbené scény místností najdete v sekci Scény.

Pokud je nastaven jen jednoduchý stisk, rozpoznaný dvojstisk nebo dlouhý stisk provede stejnou akci jednou. Vlastní přiřazení mají přednost. U tlačítek hlásících stisk i uvolnění vyberte aktivní hranu a práh dlouhého stisku (100–5000 ms). Dřívější uvolnění znamená krátký stisk. Nula zachová okamžitou odezvu. U zařízení hlásících pouze výsledné gesto rozhoduje o délce zařízení.

V aktivitě obnovte historii a rozbalte časování stisku. Časy začínají přijetím vstupu. Porovnejte rozpoznání gesta, čekání na relé a odeslání povelu s odpovědí HA. Doba přechodu je požadovaná hodnota. HA může ohlásit zapnutí před koncem přechodu nebo nepředat údaje pro spárování odpovědi.

## Kontrola konfigurace

LightLayer kontroluje odkazy, které Home Assistant zveřejňuje u zapnutých automatizací, skriptů a scén. Odkaz může být i ve spouštěči nebo podmínce. Skutečné ovládání světla ověřte ve stopě běhu automatizace. Dynamické cíle mohou chybět.

### Názvy a ID entit

Uložení světla i import zálohy mohou upravit zobrazovaný název. Stávající ID entity v HA zůstává stejné. Pokud chcete změnit ID, otevřete entity LightLayeru a v dialogu přejmenování zkontrolujte závislosti. Odkazy v YAML a na nástěnkách aktualizujte ručně. Nástěnky, které panel nedokázal načíst přes rozhraní HA, zkontrolujte zvlášť.

Přidání pohledu vyžaduje potvrzení správce. Vrátit lze jen poslední pohled vytvořený tímto ovladačem, pokud jste jej od té doby nezměnili.

## Scény a automatizace

V sekci **Scény** zvolte **Nová scéna**. Vyberte světla i z různých místností. Začít můžete s předvolbou, ručně nebo zachycením aktuálních hodnot z HA. Zachycení přepíše rozpracované hodnoty vybraných světel. U více žárovek mají individuální nastavení přednost. Volba „Ponechat beze změny“ žárovku vynechá. Barvy a efekty závisejí na tom, co zařízení hlásí do HA. Náhled neodesílá povely. Starší předvolby místností můžete použít jako základ nové scény pro vybranou místnost.

Příklad pro projektor

1. Pojmenujte scénu Cinema. Vyberte světla, nastavte jas a barvy a zkontrolujte náhled.
2. Vyberte **Ponechat aktivní** a **Obnovit předchozí stav**. V sekci **Automatizace scény** zadejte například `switch.projektor` a aktivní stav `on`. U přehrávače lze použít třeba `playing`.
3. Volitelně zvolte automatizace pro spuštění a ukončení. Musí být zapnuté a splnit vlastní podmínky.
4. Uložte scénu. Přechod do zadaného stavu ji spustí. Přechod do jiného známého stavu ji ukončí. Nedostupnost zařízení se ignoruje. Samotné uložení ani načtení scény nepřepne světla.

Rozsah může zahrnovat vybraná světla, místnost HA nebo celou instanci LightLayeru. Seznam světel se určí při spuštění. V **Pořadí scén** přetáhněte Cinema nad Klid nebo použijte šipky. Cinema převezme obývák a Klid zůstane ve zbytku bytu. V opačném pořadí Cinema počká, dokud Klid neskončí, a ověří stav projektoru. Náhled ukazuje souběh všech scén bez dočasných výjimek. ✓ označuje ovládaná světla a šipka ukazuje, kdo má přednost. Uložení přepočítá i běžící scény. Nové scény začínají dole. Automatizace při spuštění se provede až ve chvíli, kdy scéna ovládá alespoň jedno světlo.

Při ručním spuštění z panelu upozorní dialog na konflikty. Po zrušení se pokus neopakuje. Můžete použít jen volná světla nebo dát scéně dočasnou přednost až do jejího ukončení. Uložené priority se nezmění. Jednorázová scéna s dočasnou předností zůstane aktivní do ukončení. Akce HA a fyzické vypínače dialog nezobrazují.

Režim **Použít jednou** po odeslání povelů skončí bez obnovy. Režim **Do dalšího povelu** ukončí další akce na cílovém světle. Dočasná a trvalá scéna blokují běžné změny podle pohybu a profilu. Ruční povel má přednost a dotčené světlo se neobnovuje přes něj. Při ukončení lze obnovit známý předchozí stav, použít aktuální profil, zhasnout nebo ponechat hodnoty. Aktivní stav a snímky se při restartu zahodí.

V HA použijte `scene.turn_on` nebo `select.select_option` s entitou **LightLayer Scene**. Atribut `options` nabízí uložené názvy a `—` pro ukončení všech scén. Jednotlivé scény ukončíte v panelu. Výběr ukazuje aktivní scénu s nejvyšší prioritou. Souběh popisují atributy `active_scenes`, `waiting_scene_ids`, `override_scene_ids` a `scene_by_light`. Starší předvolby bez konkrétních cílů zůstávají v panelu. Pro automatizace sledujte událost `lightlayer_scene_changed` s údaji `entry_id`, `scene_id`, `name`, `phase` (`started` nebo `ended`) a `reason`. Událost popisuje změnu scény, fyzické rozsvícení tím není potvrzené.

## Pořadí v Přehledu

Přetáhněte tečkovaný úchyt vedle názvu sekce nebo světla. Na úchytu fungují i šipky na klávesnici. Klepnutím otevřete nabídku přesunu a obnovení výchozího pořadí. Každá sekce má vlastní pořadí světel. Prohlížeč si pamatuje pořadí zvlášť pro každé seskupení, uživatele a instanci. Změna neovlivní zapojení ani pořadí spínání žárovek.

## Schopnosti zařízení a odezva

V **Nastavení → Knihovna zařízení** najdete podporované modely světel, vypínačů a relé. U žárovek se v místních pozorováních zobrazí uložené výsledky testů odpovídajícího hardwaru a firmwaru. Chování ostatních žárovek tím nezměníte. Vyberte **Moje mapování** pro místní předvolby nebo **Vestavěná mapování** pro dodávané profily. Jeden model může mít obojí. Kliknutím na název zobrazíte podrobnosti. Mezi relé se zobrazí jen modely s mapováním režimu relé. Pro učení a kontrolu otevřete **Spravovat předvolby vypínačů**.

V editoru i průvodci otevře **Vybrat z Home Assistantu** výběr pro konkrétní pole. Přidání výstupu změní rozpracovanou konfiguraci. Vypínač můžete před propojením prozkoumat. V sekci výstupů můžete v **Knihovně světel** porovnat vybranou žárovku s katalogem.

Ve světle nebo ve schématu rozbalte **Použití profilu podle žárovek**. Náhled stmívání a teploty bílé se zobrazí také při najetí myší. Ruční nastavení schopností má přednost.

V nastavení konkrétního světla otevřete **Vypínač → Časový průběh stisku**, stiskněte vypínač a obnovte výpis. Porovnejte čas odeslání povelu s prvním hlášením o rozsvícení. Měření začíná přijetím události v LightLayeru. HA nezměří první viditelné světlo.

## Úprava připojených zařízení

U vypínače nebo žárovky zvolte **Upravit**. Volba **Použít v návrhu** ponechá změny v návrhu světla. Tlačítko **Zrušit** nebo klávesa Escape vrátí nastavení do stavu při otevření dialogu. Nakonec světlo uložte.

### Rozvrh podle osvětlenosti

U schématu se třemi obdobími zvolte **Senzor osvětlenosti**. Výchozí hranice jsou pod 20 lx pro noc a nad 200 lx pro den. Mezi nimi platí večer. Při hysterezi 5 lx trvá noc až do 25 lx a vrátí se pod 15 lx. Rezerva musí být menší než dolní práh i polovina rozdílu mezi prahy. Při výpadku čidla platí časy v rozvrhu. LightLayer čte aktuální hodnotu při startu a výběru období. Průběžné změny kontroluje každou minutu.

### Prahy z entit

U číselného spouštěče, doplňující číselné podmínky, limitu osvětlení při pohybu i obou hranic osvětlenosti ve schématu lze vybrat **Pevné číslo** nebo **Hodnota entity**. Zvolte `input_number`, `number` nebo `sensor` ve stejných jednotkách. Pravidlo spouští pouze změna sledované hodnoty. Obě měření se porovnají se stejným aktuálním prahem. Sdílené podmínky používají pro všechny cíle hodnoty ze stejného okamžiku.

Pokud práh chybí nebo není číselný, spouštěč ani podmínka se nesplní a pohyb světlo nerozsvítí. Při nedostupných, přehozených nebo příliš blízkých hranicích vzhledem k hysterezi přejde schéma na časový rozvrh.

### Úplná obnova a výběrový import

Soubor vyberte v zálohách konfigurace nebo v průvodci. Výběrový import zachová ostatní světla a podporuje starší soubory v4. **Úplná obnova** použije celý obsah nové zálohy včetně scén, stavu průvodce, režimu domácnosti a viditelnosti. Nejprve zálohujte současné nastavení. Před potvrzením zkontrolujte odebíraná světla a přiřaďte chybějící entity a místnosti.

Úplná záloha obsahuje předvolby průvodce a vypínačů, ignorované duplicity a volby převodníků. Knihovna je společná pro všechny kontroléry. Konflikt zablokuje úplnou obnovu, výběrový import zůstane dostupný. Starší zálohy zachovají chybějící volby beze změny. Rozložení přehledu se obnoví pro aktuálního uživatele a prohlížeč. Zařízení HA, externí automatizace, historie testů, časovače ani běžící scény se neobnovují. Pro data celé instalace si ponechte zálohu Home Assistantu.

### Proč tento stav?

Na kartě světla v přehledu otevřete **Proč tento stav? · Propojení**. Porovnejte požadovaný stav s hlášením výstupů. Poslední povel a poslední zamítnutý pokus se zobrazují zvlášť. Dřívější překážka už nemusí platit. Odkaz otevře příslušné pravidlo, scénu nebo senzor. Odpočty jsou orientační. Pozastavené schéma nebo řízení podle přítomnosti obnovíte přímo na kartě.

### Diagnostika světla

Správce může na kartě v přehledu otevřít **Diagnostiku světla** nebo v **Nastavení → Diagnostika** vybrat uložené světlo. Časování stisku, odezva výstupů, poslední události a kontrola konfigurace jsou pouze pro čtení. Nové události načtete obnovením. Testy jsou v samostatné části. Pro učení vstupu otevřete nastavení vypínače a vyberte zařízení. Před testem uložte rozpracované změny.

V uloženém světle otevřete **Diagnostika → Diagnostika světla**. Rozsviťte vypínačem, zhasněte a počkejte na ustálení. Vyberte napájenou stmívatelnou žárovku a případně čidlo osvětlenosti poblíž. Zkontrolujte náhled. Opakované rozsvícení může spustit automatizace HA.

Čas posledního stisku běží od přijetí vstupu. Každý samostatný test začíná zhasnutý a měří čas od povelu. Porovnejte přímý povel HA, jas 25 %, podporovanou teplotu bílé, okamžité schéma a případný nativní přechod do deseti sekund. Softwarový nebo vícekrokový přechod posuzujte podle skutečného stisku. HA ON udává horní mez po dokončení služby a ohlášení zapnutí. Lux označuje první pozorovaný nárůst alespoň o 1 lx a 5 % po potvrzení. Výsledek ovlivní pomalé čidlo i další zdroje světla. Pokud zasáhne jiný povel, průvodce ho při obnově nepřepíše.

### Výběr více položek

U scén, filtrů propojení, přiřazení profilů, společných chování, dnů v týdnu a dashboardů otevřete pole a začněte psát. Položky vybírejte kliknutím nebo šipkami a klávesou Enter. Nabídka zůstane otevřená. Vybranou položku odeberete křížkem nebo klávesou Backspace v prázdném vyhledávání. Nabídku zavřete klávesou Escape nebo kliknutím mimo ni. Vybrat vše přidá položky odpovídající hledání. Samostatná volba všech světel zahrnuje i ta, která přidáte později.

### Rozsah scény

V rozbalovací nabídce můžete kombinovat místnosti i jednotlivá světla. Při spuštění se ověří aktuální přiřazení do místností. Nová světla dostanou výchozí nastavení scény. Samostatně vybrané světlo zůstane součástí scény i po přesunu jinam. Každé světlo se započítá jen jednou. Výběr můžete nahradit celým řadičem nebo odebrat položku pomocí ×. Při souběhu překrývajících se scén rozhoduje jejich pořadí.

### Kopie světla a předvolby

V nabídce **Přidat světlo → Vycházet z** zvolte **Kopírovat existující světlo** pro jednorázovou kopii. Zadejte nový název, vyberte místnost a přiřaďte výstupy a čidla. Vypínače připojte znovu a před uložením zkontrolujte pravidla pro vstupy. Kopie si zachová vazbu na sdílený světelný profil. Změny tohoto profilu tak ovlivní obě světla.

Pro společné úpravy otevřete uložené světlo a vyberte **Entita → Předvolby světel → Uložit jako předvolbu**. Při přidání dalšího světla vyberte tuto předvolbu. Po výběru zařízení můžete přejít rovnou na kontrolu. Pokud chcete změny přenést i na další světla, nejdřív je uložte a pak zvolte **Aktualizovat předvolbu podle uloženého světla**. Zkontrolujte seznam dotčených světel a nastavení. Hodnoty odlišné od původní předvolby se zachovají. Časování pohybu se aktualizuje u světel s přiřazeným čidlem. Fyzické vypínače, přiřazení zařízení a konkrétní akce zůstanou místní.

**Obnovit podle předvolby** nahradí individuální nastavení. Při odpojení předvolby zůstanou aktuální hodnoty zachované. Obě změny potvrďte uložením světla. Úplná záloha uchovává předvolby i vazby. Při výběrovém importu se vazba zruší, pokud v cíli chybí shodná předvolba.

## Vyhledání napájecího relé

Při automatickém výběru zapojení nebo kombinaci chytrého relé a chytrých žárovek vyberte žárovky a připojte vypínač. Do té doby můžete v průvodci nechat relé prázdné. Pokud LightLayer najde odpovídající výstup na stejném zařízení a kanálu, ověřte, že napájí **všechny vybrané žárovky**. V režimu detached doporučujeme ponechat napájení zapnuté, aby byly žárovky stále dostupné. Tlačítkem **Použít toto relé** upravíte návrh. Nabídku můžete také odmítnout. Před uložením lze relé změnit nebo odebrat ve výstupech. Při nejasné shodě vyberte relé ručně.

## Úpravy v grafu

Ve vlastním nastavení světla, v průvodci i ve sdíleném schématu mají jas a teplota bílého světla společné časy. Posun bodu do strany změní čas v obou grafech. Posun nahoru nebo dolů upraví jen vybranou hodnotu. Jas má rozsah 1–100 %. Vypnutí zůstává samostatnou akcí.

Klepnutím na bod otevřete přesné hodnoty. Klepněte na volné místo nebo na **+ Přidat bod**, zadejte čas a potvrďte. Přidání prvního bodu k pevnému plánu převede tři období na pojmenovaná období. Nový bod platí každý den. Dny můžete omezit v návrháři plánu. Seznam pod grafem se řadí podle času. Po přesunu bodu na jinou stránku se otevře jeho nová stránka. LightLayer dovoluje až 1 440 období na schéma.

Výplň pod křivkou ukazuje jas a přibližný odstín bílé. Po zaškrtnutí **Řídit i barvy** se objeví barevný pás. Klikněte na bod a vyberte barvu. Zrušením volby **Barva bodu** vrátíte bod k nastavení bílé. Vypnutí celého pásu ponechá uložené barvy. Barevné žárovky použijí zvolenou barvu místo teploty bílé. Ostatní použijí podporovaná nastavení. Plynulý režim míchá barvy sousedních barevných bodů. Mezi bílou a barvou přepne v čase bodu.

Od verze 1.1.1 můžete u každého bodu vybrat pevný čas, východ nebo západ slunce. Posun +1:10 znamená hodinu a deset minut po události, −0:30 půl hodiny před ní. Posun může být až tři hodiny na obě strany. Přetažením slunečního bodu změníte posun. Graf používá polohu, datum a časové pásmo HA i bez entity sun.sun. Záložní čas se použije, když událost nelze spočítat.

Časový základ můžete změnit i u existujícího schématu. Převod na pevný čas uloží časy z náhledu po potvrzení schématu. Při přepnutí zpět před uložením se obnoví původní vazby. U schématu podle osvětlení graf ukazuje záložní časy. Pojmenovaná období mají přednost před snímačem. Přechody mají vlastní společnou stupnici v sekundách. Přetažením upravíte délku rozsvícení a zhasnutí. Změny se projeví až po uložení schématu nebo světla.

## Ovládání jednotlivých scén z Home Assistantu

V automatizaci vyberte jako cíl akce entitu konkrétní scény LightLayer. Akce **lightlayer.activate_scene** scénu spustí, **lightlayer.deactivate_scene** ji ukončí a **lightlayer.toggle_scene** ji přepne. Pro ukončení Kina bez přerušení Čtení použijte skutečné ID entity Kina ze své instalace.

```yaml
action: lightlayer.deactivate_scene
target:
  entity_id: scene.lightlayer_kino
```

V nastavení automatizace scény můžete vytvořit i vypínač. Tato volba se zobrazí u všech režimů kromě jednorázového použití. Vypínač je zapnutý, pokud scéna ovládá alespoň jedno světlo. Atribut **scene_status** rozlišuje aktivní scénu (**active**), čekající požadavek (**waiting**) a neaktivní scénu (**idle**). Vypnutí nebo přepnutí čekající scény zruší její požadavek. Opakované zapnutí neprodlouží časovač. Platí nastavené priority a způsob ukončení scény.

Při úplné obnově zálohy vyberte náhradní místnosti i pro scény a oblíbené položky. Pokud by sloučení místností změnilo rozsah scény, vyberte pro každou jinou místnost. Chybějící místnost můžete nejdřív vytvořit v HA a znovu otevřít náhled.

## Obnova scén

Ručně ukončená scéna se při výpadku projektoru znovu nespustí, dokud projektor neoznámí jiný stav a potom znovu aktivní stav. Obnovení dříve aktivní automatické scény po restartu je volitelné pro trvale držené scény. Při obnovení se neopakuje spouštěcí automatizace.

### Délka dne a roční období

V návrháři období můžete pro každý bod vybrat **Délka dne (%)**. Východ odpovídá 0 %, polovina dne 50 % a západ 100 %. Vodorovným přetažením měníte procento. Vnitřní body se zaokrouhlují na minutu. Zvolte datum náhledu a zkontrolujte krátký den. Upozornění porovnává pořadí se dnem od 04:00 do 20:00. Při shodném okamžiku rozhoduje poslední zadaný bod. Původní časy a posuny zůstanou zachované.

**Sezónní hodnoty** sdílejí jednu osu. Zvolte ručně zimu nebo léto, případně plynulý přechod podle délky dne (do 8 hodin zima, od 16 hodin léto). V dialogu bodu upravíte obě sezóny. Prázdná pole přebírají základní hodnotu. Pokud chybí údaje o slunci, platí záložní čas a automatický režim použije základní hodnoty. Tato volba neměří osvětlenost v luxech.

### Cílová osvětlenost

Vyberte **Aktualizovat během svícení** a rozbalte **Cílová osvětlenost**. Zvolte senzor, který měří i světlo řízené žárovky. Při zapnutí se použije schéma. Každou minutu může regulace upravit jas rozsvícených výstupů. Ignoruje stará měření a údaje z prvních deseti sekund po úpravě. Změnu směru musí potvrdit další měření. Ruční nastavení a aktivní scény mají přednost. Odebráním senzoru regulaci vypnete. Pro kalibraci změřte za stejného okolního světla rozdíl v luxech mezi plným jasem a zhasnutým světlem. Nula kalibraci vypne.

### Předvolby a scény z Home Assistantu

V nové scéně zvolte rozsah a předvolbu. Projděte souhrn výstupů a upravte jednotlivé žárovky. Zachycení jednoho světla ponechá ostatní hodnoty návrhu beze změny. V části **Scény v Home Assistantu** můžete označit oblíbené položky v tomto prohlížeči a spouštět celé scény včetně scén Hue dostupných přes HA. Přímé spuštění obchází priority LightLayeru a může ovlivnit i další zařízení. Upravitelná kopie je nezávislá a načítá pouze dostupné podporované hodnoty spravovaných fyzických výstupů. Pokud jsou údaje skryté, samostatně spusťte původní scénu a poté zachyťte vybraná světla. Kopie ani náhled scénu nespouštějí.

### Úpravy podle dnů v týdnu

Každý den patří právě jednomu rozvrhu. Zvolte **Přidat rozvrh**, vyberte zdroj a označte víkend, pracovní dny nebo jednotlivé dny. Kopie zachová pravidla podle slunce, barvy i sezónní hodnoty. Body aktivního rozvrhu upravíte přetažením nebo v části **Body rozvrhu** pod grafem.

V nabídce **⋯** můžete rozvrh přejmenovat, duplikovat nebo přesunout dny. Pro odebrané dny vyberte cílový rozvrh. Volba **Sloučit a odstranit** nahradí aktivní rozvrh cílovým. Změny uložte ve schématu nebo světle.

Nad grafem vyberte **Skokové** pro zachování hodnot do dalšího bodu nebo **Plynulé** pro postupnou změnu jasu, teploty bílé a podporovaných barev. Volba funguje i pro tři základní období a platí pro všechny dny. Chcete-li průběžně upravovat i rozsvícená světla, zapněte **Aktualizovat během svícení**. Při řízení podle luxů určují změny prahy senzoru.

Zapněte **Porovnat rozvrhy**. Legenda ukazuje den náhledu každého rozvrhu. Přetahovat lze jen body plné čáry. Po najetí myší uvidíte hodnoty ve stejném čase. Interpolace, sezónní režim, řízení barev a přechody jsou společné pro celý týden. Prahy senzorů zůstávají společné až do přepnutí na pojmenovaná období.

## Přítomnost ve vývoji 1.2.0

Po uplynutí pauzy se nově ověří nepřítomnost a začne běžné odpočítávání do zhasnutí. Dřívější chování vrátíte volbou **Počkat na další změnu čidla**. Neznámý stav neznamená nepřítomnost. Po výpadku čidla se čeká dvě sekundy na stabilní údaj. Při chybějícím měření osvětlení lze měření ignorovat, nerozsvěcet, použít poslední platnou hodnotu s omezením stáří nebo povolit rozsvícení jen večer a v noci.

## Pozastavení automatického osvětlení z Home Assistantu

V akci `lightlayer.pause_automation` vyberte jedno nebo více spravovaných světel LightLayeru. Například `scope: occupancy` a `duration: 900` pozastaví reakce na přítomnost na 15 minut. Volba `scheme` pozastaví průběžné úpravy rozsvícených žárovek. Výchozí `both` pozastaví obojí. Dobu zadejte v celých sekundách (0–86400). Nula nebo vynechaná hodnota znamená do obnovení. Restart nebo opětovné načtení integrace pauzy zruší. Pro každý rozsah platí nejdelší zbývající pauza.

Akce `lightlayer.resume_automation` se stejným cílem a rozsahem danou pauzu ukončí. Opakování nic nezmění. Ruční nastavení zůstane v platnosti. Přítomnost se řídí nastavenou kontrolou prázdné místnosti. Dřívější příchod se nepřehraje. Průběžné schéma upraví jen rozsvícené žárovky. Akce `lightlayer.resume_scheme` zruší ruční výjimky schématu, ale s úpravou počká na konec pauzy. Přímé zapnutí dál použije aktuální profil. Scény, pravidla, buzení a časované vypnutí běží dál. Zbývající čas uvidíte ve vysvětlení světla v přehledu nebo v atributu `automation_pauses` v sekundách (−1 znamená bez časového omezení).

### Porovnání odezvy světel

V diagnostice otevřete **Porovnání odezvy světel**. Přehled nic neovládá. Z posledních 500 událostí páruje stisky s prvním odpovídajícím hlášením HA pro každou žárovku. Rozlišuje gesto, zapnutí a vypnutí, obnovu napájení a délku přechodu. Řádek ukazuje počet měření a medián. Po rozbalení uvidíte posledních pět měření, opakované pokusy a jednotlivé kroky nejpomalejší odezvy vedle jejich mediánů. Rozestupy a přechody uvádějí požadované trvání. HA může hlásit zapnutí dřív, než žárovka svítí. Skutečné rozsvícení ověřte v průvodci se senzorem osvětlenosti.

### Kombinace senzorů přítomnosti

V části **Pohyb a přítomnost** vyberte až 32 binárních senzorů. U více senzorů vyberte libovolný, všechny nebo minimální počet. Pokud vyžadujete dva ze tří, dva aktivní senzory stačí i při výpadku třetího. Při jednom aktivním, jednom neaktivním a jednom chybějícím nelze rozhodnout. LightLayer v takovém případě zruší odpočet a počká na stabilní údaj. Po potvrzení prázdné místnosti začne celá prodleva znovu. Návrat ji zruší. Ruční zásahy, pauzy a limit nepřetržité přítomnosti platí dál. Ve vysvětlení světla v přehledu najdete aktivní senzory, požadovaný počet a chybějící údaje.

### Vyhledání světel

V novém konceptu zvolte **Přidat světlo → Vyhledat světla**. Vyberte volné světlo z HA a zkontrolujte hlášené schopnosti. Název a místnost můžete opravit. Další žárovky, události tlačítek a senzory přítomnosti ve stejné místnosti zaškrtněte jednotlivě. Pokud se v místnosti používá jediné sdílené schéma, průvodce ho nabídne. Návrhy se přenesou do konceptu. V dalších krocích můžete upravit i počet požadovaných senzorů. Vypínače bez entit událostí přidejte z knihovny nebo pomocí učení. Vyhledání nemění nastavení zařízení. Napájecí relé vyžaduje samostatné potvrzení zapojení. Nakonec světlo uložte.

### Výchozí nastavení místnosti

V nabídce **Světla → Výchozí nastavení místnosti** vyberte místnost z Home Assistantu. Můžete zvolit předvolbu, schéma a hodnoty pro pohyb. Prázdná pole ponechají běžné nastavení. Schéma a hodnoty pohybu zadané pro místnost mají přednost před předvolbou. Nastavení pohybu se použije při přidání chování pro přítomnost. Senzory se samy nepřipojí.

Nový koncept použije zvolenou nebo společnou místnost výstupů. Kopie světla a výslovně vybraná předvolba mají přednost. Uložená světla si nastavení ponechají. Po přesunu otevřete editor světla a zkontrolujte místnosti výstupů, pravidla, scény a vazby zařízení. Případně vyberte místnost výstupu. Tlačítkem **Použít hodnoty místnosti** můžete přepsat odpovídající nastavení. Změny zkontrolujte a uložte. Fyzická zařízení zůstanou přiřazená jako dřív.

### Úprava předvolby světla

V nabídce **Světla → Předvolby světel** vyberte **Nová předvolba** nebo některou z uložených předvoleb. Začít můžete i bez jediného světla. Propojené schéma řídí své vlastní hodnoty. Podrobný rozvrh upravíte v editoru schématu. Nastavení pohybu se použije u světel s nastaveným chováním pro přítomnost. Každé světlo si ponechá vlastní vazby na zařízení.

Před uložením zkontrolujte náhled změn. U každého propojeného světla se změní hodnoty, které stále odpovídají původní předvolbě. Odlišné hodnoty zůstanou zachované. Pokud mezitím někdo upraví konfiguraci, načtěte ji znovu a zkontrolujte nový náhled.

Chcete-li obnovit jednu hodnotu, otevřete propojené světlo a rozbalte **Původ hodnot**. U daného pole vyberte **Vrátit hodnotu předvolby** a světlo uložte.

## Zdroj vstupu vypínače

Otevři světlo, rozbal sekci vypínačů a u propojeného ovladače zvol **Upravit**. **Zdroj vstupu** platí pro všechna gesta jednoho tlačítka. Změnu přenes do návrhu a ulož světlo. Zrušením úprav vrátíš původní vazby.

- Automatická volba upřednostní **Zigbee2MQTT Action**, pokud zná téma zařízení a všechna propojená gesta. Jinak zachová současný zdroj. Pod výběrem uvidíš, který zdroj návrh používá.
- **Zigbee2MQTT Action** čte akci přímo ze zprávy zařízení. **Home Assistant MQTT Device** používá spouštěče dostupné v Home Assistantu. Volba je nedostupná, pokud by chybělo některé gesto nebo by vznikla duplicitní vazba.

Stávající vypínače si ponechají uložený zdroj, dokud ho nezměníš. Automatická volba se vyhodnotí při propojení nebo výběru zdroje. LightLayer neposlouchá obě cesty zároveň a při vynechaném stisku mezi nimi nepřepíná. Při ukládání zkontroluj případná upozornění na vazby ve sdíleném chování.
