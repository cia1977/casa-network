# Casa Network

Magyar nyelvű hálózati áttekintő Home Assistanthoz. A sötét üvegkártyákon közvetlen Synology SRM-mérések és már létező Home Assistant-entitások is megjelenhetnek. A panel a rendszergazdák oldalsávjában érhető el.

## Telepítés

A telepítéshez Home Assistant 2026.12.0 vagy újabb szükséges.

1. A HACS egyéni tárolóihoz add hozzá a https://github.com/cia1977/casa-network címet **Integráció** típusú tárolóként. Töltsd le a Casa Networköt.
2. Kézi telepítés esetén az első lépés helyett másold a csomagból a teljes `custom_components/casa_network` mappát a `/config/custom_components/` könyvtárba.
3. Indítsd újra a Home Assistantot. A **Beállítások → Eszközök és szolgáltatások → Integráció hozzáadása** menüben válaszd a **Casa Network** elemet.
4. A Casa Network **Beállítás** gombjával csoportonként válaszd ki és mentsd az adatforrásokat. Frissítsd a böngészőt, majd nyisd meg a Casa Network oldalsávot.


## Közvetlen KAON CG3006 · 0.4.3

A CG3006 esetén nincs szükség más HACS-tárolóra, előzetes típuskeresésre vagy kézi modellmentésre. A kapcsolat opcionális. A korábbi Synology-kapcsolat beállításait megőrzi.

1. Frissítés után indítsd újra a Home Assistantot. Az integráció bejegyzésénél válaszd a **⋮ → Újrakonfigurálás → Közvetlen KAON CG3006-kapcsolat** menüt.
2. Add meg a modem helyi IPv4-címét és a megbízható forrásból ellenőrzött modemtanúsítvány SHA-256 ujjlenyomatát. A kettőspontok maradhatnak. Üres jelszóval a HTTPS és a WebSocket kapcsolatot tesztelheted belépés és mentés nélkül. A mérésekhez add meg helyben a modem admin jelszavát. A frissítés alapesetben 180 másodperc.
3. Mentés előtt próbaolvasás történik. A modem helyi HTTPS (443) és WSS (8000) szolgáltatásának ugyanazt a megadott tanúsítványt kell bemutatnia. Külső portnyitásra nincs szükség. A Home Assistant helyi konfigurációja tárolja a jelszót. A mentéseket védd. A panel csak az entitások azonosítóit és a megjelenítéshez szükséges beállításokat kapja.
4. Frissítsd a böngészőt és nyisd meg a **Kábelmodem** lapot. Az adatok a szinkronizált vételi és adási csatornákból készülnek. A minimum SNR, a vételi és adási szélsőértékek és a csatornatáblák mellett az elérhető javíthatatlan hibaszámlálók összege látható. Ez nem napi növekmény. A csatornazár csak azt jelzi, hogy mindkét irányban van legalább egy szinkronizált csatorna. A hőmérséklet és az üzemidő a firmware válaszától függ.
5. A **CG3006-kapcsolat törlése** menüponttal a mentett modemkapcsolatot külön eltávolíthatod, és visszakapod a korábbi entitásválasztásokat.

A kliens bejelentkezés után csak állapotot és azonosításhoz szükséges modelladatokat olvas. Nem módosít Wi-Fi-, DMZ- vagy más hálózati beállítást. Elutasított belépés után az adott klienspéldány leállítja a próbálkozásokat. Hiba esetén csak a hiba szövegét oszd meg, a jelszót és a nyers modemválaszt ne. A teszt helyi szimulátorral futott. A szolgáltatói firmware eltérései miatt az éles működés még nem igazolt.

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

A találat tájékoztató jellegű. A CG3000 vagy CG3006 jelölést csak egyértelmű találat és megerősítés után menti. Ha nincs típusjelzés, a firmware száma alapján nem találgat. A típuskeresés önmagában nem indít mérést. CG3006 esetén a közvetlen kapcsolatot válaszd.

### Tesztelés

A Python- és panelteszteken kívül a `python3 tests/direct.py` parancs egy helyi, ideiglenes HTTPS-kiszolgálóval teszteli a klienst. Az aiohttp és az OpenSSL szükséges hozzá. A kommunikáció megtervezéséhez az [aiosynologysrm nyilvános API-leírásait és mintáit](https://github.com/eizedev/aiosynologysrm) és a [Telekom eszközök dokumentációját](https://github.com/poli27/Magyar-Telekom-hgw-ont) használtuk. A két projekt kódját a Casa Network nem telepíti.

### KAON kézi beállítás · 0.3.1

Az Újrakonfigurálás menüben válaszd a **KAON kézi beállítás** pontot, vagy folytasd itt, ha az automatikus keresés elérte a belépőoldalt, de nem talált egyértelmű típust. A KAON és a KAON QuantumWide megnevezés is használható ismeretlen modell esetén. CG3000 vagy CG3006 típust csak ellenőrzött adat alapján adj meg. A cím és megnevezés mentése nem lép be a modembe, és nem indít mérést. A tanúsítványhibát az automatikus kereső továbbra is külön jelzi.

### A CG3006 kommunikáció forrása

A 0.4.3-as verziótól a cg_transport.py a [Magyar Telekom HGW/ONT CG3006 kliens](https://github.com/poli27/Magyar-Telekom-hgw-ont/blob/6cd0a5442c1bfee0ac9b1c2073f0406a2c105f4b/custom_components/telekom_hgw_ont/models/kaon_cg3006/transport.py) átdolgozott változata. © 2026 Bálint Pál / poli27. Az MIT-licenc a fájl elején található. A Casa Network a felhasználó által megadott ujjlenyomatot minden TLS-kapcsolaton ellenőrzi. Az állapotlekérdezéshez nem szükséges másik integráció.
