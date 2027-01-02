# Casa Network

[0.13.1 · Kaputelefon eseménynapló](notes/v0.13.1.md)

[0.13.0 · Állapotpontszám, fizikai térkép és mentés](notes/v0.13.0.md)

[0.12.0 · Eszközelőzmények, helyreállás és KAON mértékegység](notes/v0.12.0.md)

[0.11.2 · TP-Link kapcsolati állapot és újrapróbálás](notes/v0.11.2.md)

[0.11.1 · KAON hőmérséklet és eredeti mértékegység](notes/v0.11.1.md)

[0.11.0 · Időgép, havi PDF, NAS-port, térkép és új beállítási menü](notes/v0.11.0.md)

Magyar nyelvű hálózati áttekintő Home Assistanthoz. A sötét üvegkártyákon közvetlen Synology SRM-mérések és már létező Home Assistant-entitások is megjelenhetnek. Az oldalsávból az alapnézetek normál felhasználóként is megnyithatók. A Switch, Térkép és Diagnosztika nézet rendszergazdáknak érhető el.

[Diagnosztika és kapcsolatminőség – 0.10.0](notes/v0.10.0.md) · A helyi ellenőrzés, a külső ping és az összevont értesítés külön engedélyezhető.

[Térkép és eszközlista](notes/v0.8.0.md) · Szűrés kapcsolattípus szerint, helyi keresés és ugrás a mentett switchportra.


## Telepítés

A telepítéshez Home Assistant 2026.12.0 vagy újabb szükséges.

1. A HACS egyéni tárolóihoz add hozzá a https://github.com/cia1977/casa-network címet **Integráció** típusú tárolóként. Töltsd le a Casa Networköt.
2. Kézi telepítés esetén az első lépés helyett másold a csomagból a teljes `custom_components/casa_network` mappát a `/config/custom_components/` könyvtárba.
3. Indítsd újra a Home Assistantot. A **Beállítások → Eszközök és szolgáltatások → Integráció hozzáadása** menüben válaszd a **Casa Network** elemet.
4. A Casa Network **Beállítás** gombjával csoportonként válaszd ki és mentsd az adatforrásokat. Frissítsd a böngészőt, majd nyisd meg a Casa Network oldalsávot.


## KAON CG3006 · HTTPS /ubus

Új, választható, kísérleti mód a HTTPS-en JSON-RPC-t használó CG3006 modemekhez. A lekérdezések csak olvasnak. A **Kábelmodem → Telekom Wi-Fi** részen a rendszergazda külön megerősítéssel kapcsolhatja a két fő Wi-Fi-hálózatot. A művelet a Wi-Fi-kapcsolatokat átmenetileg megszakíthatja. A vendéghálózatokat és a Synology beállításait külön kell kezelni. A 443-as porton ellenőrzi a megadott tanúsítványt, majd ellenőrzi a modem készenlétét és KAON-munkamenetet kér. A WebSocket mód külön választható. A két mód között nincs automatikus váltás.

Frissítés és a Home Assistant újraindítása után válaszd a **Beállítások → Eszközök és szolgáltatások → Casa Network → Szolgáltatás hozzáadása → KAON CG3006 · HTTPS /ubus** lehetőséget. Add meg a modem helyi IPv4-címét, admin felhasználónevét, saját jelszavát és a helyi modemoldalon ellenőrzött SHA-256 tanúsítvány-ujjlenyomatot. Böngészős munkamenet-azonosító nem szükséges.

Az útvonal és az adatlekérdezés formátuma a gyári felületen megfigyelhető. A gyári felülethez hasonlóan a kaonsessionhelper.login híváshoz a Casa automatikusan előállítja a jelszó SHA-256 lenyomatát. A belépést és a DOCSIS-hívásokat helyi szimulátorral ellenőriztük. A szolgáltatói firmware eltérhet. A már működő bejegyzéseket a frissítés nem állítja át.

## Casa Modem · kilenc támogatott modell

A Casa Network most már a [poli27 magyar modemprojekt](https://github.com/poli27/Magyar-Telekom-hgw-ont/tree/6cd0a5442c1bfee0ac9b1c2073f0406a2c105f4b) kilenc eszközillesztőjét, beállítófelületét és modemnézetét tartalmazza. A **Casa Network → Kábelmodem** fülön az **Összefoglaló** és a **Részletek és csatornák** között válthatsz. A modem saját bejegyzése megmarad. Önálló modemtelepítéskor a Casa Modem oldalsáv továbbra is elérhető. Az elérhető vezérlők modellenként és firmware-enként változnak. Egyes vezérlők hálózati beállításokat módosíthatnak.

Frissítés után indítsd újra a Home Assistantot. A meglévő Synology-bejegyzést hagyd meg. Válaszd a **Beállítások → Eszközök és szolgáltatások → Casa Network → Szolgáltatás hozzáadása → Casa Modem · IP-cím kézi megadása** menüt. Az új modemkezelés külön bejegyzést használ. Ha a régi közvetlen CG3006-kapcsolat már működik, ugyanarra a modemre ne indíts két lekérdezést.

A magyar projekt szerzője Bálint Pál / poli27. A csomag tartalmazza az eredeti MIT-licenceket. A változatot szimulált adatokkal teszteltük, a szolgáltatói firmware-ekkel való működés helyszíni ellenőrzést igényel.


A támogatott eszközök a KAON CG3000, CG3006, PG2380G, PG2390G, Sagemcom F@st 3896, 5655v2 AC, 5670 MT, Technicolor FGA2233 és Vantiva FGA2235MAG. A funkciók közé tartoznak a DOCSIS vagy optikai adatok, a hálózati interfészek, a klienslista, a diagnosztikai export és az opcionális hibabejelentés-tervezet. A pontos választékot a modell és a modem elérhető adatai határozzák meg.

Első telepítéskor az áttekintéshez válaszd a **Casa Network · Áttekintés és Synology** menüpontot. A modemhez új bejegyzést adj hozzá. A kézi címmegadás után, ha a típus nem azonosítható, válaszd ki a készülék címkéjén szereplő modellt. A KAON jóváhagyását csak az eszköz helyi címének ellenőrzése után fogadd el. A modem jelszavát csak a saját Home Assistant felületeden add meg.

A régebbi áttekintéshez mentett CG3006-kapcsolat a korábbi klienssel működik tovább. Áttéréshez először készíts mentést, majd az áttekintés újrakonfigurálásakor válaszd a **CG3006-kapcsolat törlése** pontot, és add hozzá a modemet új bejegyzésként. Sikertelen, el nem mentett régi kapcsolat esetén nincs mit eltávolítani.

A részletes modellútmutatók és eredeti források a [magyar projektben](https://github.com/poli27/Magyar-Telekom-hgw-ont/tree/6cd0a5442c1bfee0ac9b1c2073f0406a2c105f4b/docs) érhetők el. A Casa-változatban az integráció azonosítója casa_network. [Szerzői információk](custom_components/casa_network/gateway/NOTICE.md) · [MIT](custom_components/casa_network/gateway/LICENSE) · [Gustavo Duarte MIT](custom_components/casa_network/gateway/LICENSE-GUSTAVO-DUARTE)

## Mit válasszak ki?

- **Router** – WAN-kapcsolat (bekapcsolt állapot jelent működő kapcsolatot), késleltetés, le- és feltöltés, kliensszám, CPU és memória. Synology SRM esetén a router integrációja által biztosított szenzorok közül válassz. A router helyi elérhetősége önmagában nem jelzi az internetkapcsolatot.
- **Kábelmodem** – DOCSIS állapot, vételi és adási szint, jel-zaj viszony, hibák, hőmérséklet és üzemidő. Csak a modem adatforrásában elérhető értékeket rendeld hozzá. Több csatorna esetén a kiválasztott szenzor értéke látszik.
- **Rendszer** – Synology DSM, négy lemez, kötet, Home Assistant System Monitor és biztonsági mentés. Első indításkor néhány gyakori magyar entitásnév alapján előre kitölti a létező forrásokat. Ellenőrizd a hozzárendeléseket.
- **Áttekintés** – a fő értékek és a kiválasztott források állapota. Az előzményekhez a Home Assistantnak naplóznia kell az adott entitást.

Minden mező opcionális. Az ismeretlen WAN-állapotot a rendszer külön kezeli a kapcsolatszakadástól. A hiányzó értékek száma csak a hozzárendelt forrásokra vonatkozik. A panel nem gyűjt böngészési vagy tévénézési előzményeket. A meglévő entitásokat használó üzemmódhoz nincs szükség újabb jelszóra.

## Ellenőrzés

Futtasd a tároló gyökeréből a `python3 tests/check.py` és a `node tests/panel.cjs` parancsot. A tesztek szimulált adatokkal futnak. A valódi eszközökkel végzett kipróbálás még hátravan.

## Synology SRM automatikus felismerése · 0.2.0

A [Synology SRM Router](https://github.com/eizedev/ha-synology-srm-router) beállítása után indítsd újra a Home Assistantot vagy töltsd újra a Casa Network integrációt. A panel induláskor a Home Assistant entitásjegyzékéből választ. Az automatikus értékek a panelen láthatók, a beállítások üres mezői kézi felülbírálásra szolgálnak. A Router és internet menüben az automatikus párosítás kikapcsolható.

A WAN-kártya az SRM IPv4-kapcsolatának állapotát mutatja. A fizikai portok állapota ettől független. A forgalmi értékek az SRM által közölt összesített sebességek. A NAT-jelzésből önmagában nem derül ki, elérhető-e a kezelőfelület az internetről. A válaszidőhöz külön adatforrás kell.

## Közvetlen kapcsolat · 0.3.0

A **Beállítások → Eszközök és szolgáltatások → Casa Network** bejegyzés hárompontos menüjében válaszd az **Újrakonfigurálás** lehetőséget. A korábbi Beállítás menüben továbbra is az entitások választhatók. Mentés után frissítsd az oldalsáv paneljét.

### Synology SRM

A **Közvetlen Synology-kapcsolat** külön HACS-adatforrás nélkül működik. Add meg a router privát IPv4-címét, HTTPS-portját, a tanúsítvány pontos DNS-nevét, az SRM felhasználónevét és jelszavát. A DNS-névhez csak nevet használj, séma és port nélkül. A lekérdezés helyi IP-re megy, a tanúsítványt a DNS-névvel ellenőrzi. Az alapértelmezett időköz 60 másodperc. Mentéskor az integráció próbát végez.

- Az SRM 1.3 helyi API-ján olvassa a WAN IPv4 állapotát, NAT-jelzést, a CPU- és memóriaterhelést, az összesített sebességet, kliensszámokat, az Ethernet-portokat és a külső SRM-adminisztráció beállítását. A ténylegesen elérhető adatok a firmware-től és jogosultságoktól függenek. A porton a névleges kapcsolati sebesség látható. A WAN-idősáv a mért idő lefedettségét külön jelzi.
- Az SRM-fióknak a szükséges lekérdezésekhez kell hozzáférnie. Kétlépcsős hitelesítés esetén tartsd meg a védelmet és a korábbi adatforrást. Az SRM-jelszó a Home Assistant helyi konfigurációjába kerül. Védd a mentéseket. A kliens nem küld jelszót a panelnek, és eszközbeállítást nem módosít.
- A klienslistából csak darabszámokat tart meg. A külön integráció egyedi eszközkövetői és az azokra épülő automatizálások nem helyettesíthetők ezekkel. Ne töröld a korábbi integrációt, amíg a méréseket és függőségeket nem ellenőrizted.
- A közvetlen mód a routermezőket saját érzékelőire váltja, az előzmények ettől az időponttól épülnek fel. A NAS és a Home Assistant korábbi forrásai megmaradnak. A **Vissza a Home Assistant érzékelőihez** menüpont eltávolítja a közvetlen kapcsolat adatait az aktuális konfigurációból.

### KAON

A **KAON típusfelismerés** menüben add meg a helyi modem IPv4-címét. A keresés csak ezen a címen, egy alkalommal olvassa a gyökéroldalt. Nincs hálózatpásztázás, átirányítás, bejelentkezés vagy beállításmódosítás. Alapból HTTPS, majd szükség esetén jelszómentes HTTP. Saját tanúsítványnál megadható a modem külön ellenőrzött SHA-256 ujjlenyomata, ilyenkor kizárólag HTTPS-t használ.

A találat tájékoztató jellegű. A CG3000 vagy CG3006 jelölést csak egyértelmű találat és megerősítés után menti. Ha nincs típusjelzés, a firmware száma alapján nem találgat. A típuskeresés önmagában nem indít mérést. Új modemhez a Casa Modem bejegyzést válaszd.

### Tesztelés

A Python- és panelteszteken kívül a `python3 tests/direct.py` parancs egy helyi, ideiglenes HTTPS-kiszolgálóval teszteli a klienst. Az aiohttp és az OpenSSL szükséges hozzá. A kommunikáció megtervezéséhez az [aiosynologysrm nyilvános API-leírásait és mintáit](https://github.com/eizedev/aiosynologysrm) és a [Telekom eszközök dokumentációját](https://github.com/poli27/Magyar-Telekom-hgw-ont) használtuk. A két projekt kódját a Casa Network nem telepíti.

### KAON kézi beállítás · 0.3.1

Az Újrakonfigurálás menüben válaszd a **KAON kézi beállítás** pontot, vagy folytasd itt, ha az automatikus keresés elérte a belépőoldalt, de nem talált egyértelmű típust. A KAON és a KAON QuantumWide megnevezés is használható ismeretlen modell esetén. CG3000 vagy CG3006 típust csak ellenőrzött adat alapján adj meg. A cím és megnevezés mentése nem lép be a modembe, és nem indít mérést. A tanúsítványhibát az automatikus kereső továbbra is külön jelzi.

### A CG3006 kommunikáció forrása

A 0.4.3-as verziótól a cg_transport.py a [Magyar Telekom HGW/ONT CG3006 kliens](https://github.com/poli27/Magyar-Telekom-hgw-ont/blob/6cd0a5442c1bfee0ac9b1c2073f0406a2c105f4b/custom_components/telekom_hgw_ont/models/kaon_cg3006/transport.py) átdolgozott változata. © 2026 Bálint Pál / poli27. Az MIT-licenc a fájl elején található. A Casa Network a felhasználó által megadott ujjlenyomatot minden TLS-kapcsolaton ellenőrzi. Az állapotlekérdezéshez nem szükséges másik integráció.

## Switch és hőmérséklet

A [0.7.0 beállítási útmutatója](notes/v0.7.0.md) tartalmazza a TL-SG1024DE helyi HTTP-kapcsolatának feltételeit és a CG3006 hőmérsékleti értesítés beállítását. A TP-Link protokoll ellenőrzéséhez használt nyilvános projektek a [ha-tplink-monitor](https://github.com/bairnhard/ha-tplink-monitor) és az [essstat](https://github.com/psmode/essstat). Egyik telepítésére sincs szükség.

A **Router** melletti **Switch** fülön kézzel párosíthatod a portokat az SRM vezetékes klienseivel. [IP-címek és párosítás](notes/v0.7.2.md)

Az [automatikus felderítés](notes/v0.7.3.md) az új kapcsolatok alapján tesz jóváhagyható javaslatokat.

A [forgalmi összevetés](notes/v0.7.4.md) a már aktív eszközökre is adhat javaslatot. Az SRM lekérdezéshez használt nyilvános referencia az [aerialls/synology-srm](https://github.com/aerialls/synology-srm) projekt.

[A Deco megjelenítése a térképen](notes/v0.8.1.md) · Egy Deco M4R és a kapcsolódó eszközkövetők.

[Közvetlen Deco-kapcsolat beállítása](notes/v0.8.2.md) · Egyetlen Deco, helyi HTTPS, percenként frissülő klienslista.

[Oldalsáv és felhasználói jogosultságok](notes/v0.8.3.md) · Négy megtekinthető fül normál felhasználóknak.

[Hálózati faábra és közös portpárosítások](notes/v0.8.4.md) · Egyperces switch- és Deco-lekérdezés, eszköznevek és Wi-Fi-váltások.

[Kompakt térkép](notes/v0.8.5.md) · Portrács, lenyitható klienscsoportok és rövidített eszközlista.

[Hikvision NVR és PoE-kamerák](notes/v0.8.7.md) · Opcionális helyi ISAPI-kapcsolat a Térkép fülön.

[Kamerák, kaputelefon és lemezfigyelés](notes/v0.8.8.md) · Beállítás és értesítések.

[Automatikus médiaeszköz-felismerés](notes/v0.8.9.md) · Google Cast, AirPlay és RAOP a hálózati térképen.

[Automatikus eszközazonosítás](notes/v0.8.10.md) · Switch, NVR, Deco, kaputelefon és a Home Assistant eszközei.

[Synology uplink és kaputelefon élőkép](notes/v0.8.11.md) · Portkijelzés és kamera kiválasztása.

[Portjelző fények és csomagforgalom](notes/v0.8.12.md) · Switch és Térkép.

[Kapcsolatfigyelés](notes/v0.8.13.md) · Választható értesítés hálózati kiesésről.

[Aktív portteszt és közös switchágak](notes/v0.8.14.md) · Kézi indítás, jóváhagyható párosítások és több eszköz egy porton.

[Aktív portteszt részletei](notes/v0.8.15.md) · Portonkénti csomagszámok és az elmaradt javaslatok okai.

[Portteszt közös háttérforgalom szűrésével](notes/v0.8.16.md) · Részleges találatok portszámmal.

[Több mérés és közös ágak](notes/v0.8.17.md) · Egyezési szintek, forgalmas portok, helyi előzmények és együttes mentés.

[Külön jóváhagyható porttippek](notes/v0.8.18.md) · Ismétlődő RX-minták, kaputelefonok, kizárásos tippek és portikonok.

[Közös ágak és folytatható portteszt](notes/v0.8.19.md) · Korábbi közvetlen egyezések, párosítás mérés közben és portonként csoportosított eszközök.

## [Portforgalom és értesítések – 0.9.0](notes/v0.9.0.md)

A TL-SG1024DE csomagszámlálói alapján készül a grafikon. A Mbit/s becslés. Az újraindítás külön engedélyezhető, a portok beállításait az integráció nem módosítja. A megvalósításhoz áttekintett közösségi projektek [Aohzan](https://github.com/Aohzan/hass-tplink-easysmartswitch), [vmakeev](https://github.com/vmakeev/hass_tplink_easy_smart) és [amosyuen](https://github.com/amosyuen/ha-tplink-deco).
